"""Four-year cycle theory against the yield cycle: halving timing, year-of-cycle returns, yield-curve phases. Writes data/cycle.json."""
import json, sys, numpy as np, pandas as pd
from itertools import product
from lab import *
RNG = np.random.default_rng(4)
PH = ["Bull steepening", "Bear steepening", "Bull flattening", "Bear flattening"]
HALV = ["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20"]
f = lambda x, n=4: None if x is None or not np.isfinite(x) else round(float(x), n)
fred = lambda k: pd.read_csv(RAW/f"fred_{k}.csv", index_col=0, parse_dates=True).iloc[:, 0].pipe(pd.to_numeric, errors="coerce").dropna()

def phases(idx, w=90):
    """Curve steeper or flatter, and yields lower (bull) or higher (bear), than w days earlier. Uses the previous day's yields."""
    y2, y10 = (fred(k).reindex(pd.date_range("2009-01-01", idx[-1])).ffill().shift(1) for k in ("DGS2", "DGS10"))
    ds, dl = (y10-y2).diff(w), ((y10+y2)/2).diff(w)
    k = pd.Series(np.where(ds >= 0, np.where(dl < 0, 0, 1), np.where(dl < 0, 2, 3)), y2.index).where(ds.notna())
    return k.reindex(idx), (y10-y2).reindex(idx), y2.reindex(idx), y10.reindex(idx)

def runs(k): return int((k.ne(k.shift()) & k.notna()).sum())

if __name__ == "__main__":
    rep = json.loads((RAW.parent/"report.json").read_text(encoding="utf8")); px = panel().px.dropna(); k, sl, y2, y10 = phases(px.index); ff = fred("DFEDTARU").reindex(px.index).ffill(); O = {}
    # 1 timing of each cycle
    C = list(rep["cycle"].values()); H = [pd.Timestamp(h) for h in HALV]; rows = []
    for i, c in enumerate(C):
        pk, lo = pd.Timestamp(c["peak"]), pd.Timestamp(c["low"])
        rows.append(dict(halving=HALV[i], peak=c["peak"], low=c["low"], h2p=(pk-H[i]).days, p2l=c["days"], p2p=None if i == 0 else (pk-pd.Timestamp(C[i-1]["peak"])).days, l2p=None if i == 0 else (pk-pd.Timestamp(C[i-1]["low"])).days, gain=None if i == 0 else f(c["px"]/C[i-1]["lowpx"], 1), dd=c["dd"]))
    O["cycles"] = rows
    # 2 the yield curve at each turn
    O["turns"] = [dict(what=w, d=d, slope=f(sl[d], 2), y2=f(y2[d], 2), dy2=f(y2[d]-y2[pd.Timestamp(d)-pd.Timedelta(days=365)], 2), ph=PH[int(k[d])]) for c in C for w, d in (("Peak", c["peak"]), ("Low", c["low"]))] + [dict(what="Now", d=str(px.index[-1].date()), slope=f(sl.iloc[-1], 2), y2=f(y2.iloc[-1], 2), dy2=f(y2.iloc[-1]-y2.iloc[-366], 2), ph=PH[int(k.iloc[-1])])]
    # 3 calendar years, and how often luck would sort them this well
    ye = px.groupby(px.index.year).last(); yr = (ye/ye.shift(1)-1).loc[2012:]; O["years"] = [[int(y), f(v, 3), (int(y)-2012) % 4] for y, v in yr.items()]
    full = yr.loc[2012:]; lab = (full.index.values-2012) % 4; rk = full.rank().values
    def stat(l): return min(rk[l == j].mean() for j in range(4))
    obs = stat(lab); O["year_p"] = f(np.mean([stat(RNG.permutation(lab)) <= obs+1e-9 for _ in range(20000)]), 4)
    # 4 forward returns by yield-curve phase, with a circular-shift test that keeps both histories intact
    m = px.index >= "2012-01-01"; kk = k[m]; lp = np.log(px); T = []
    for h in (30, 90, 180): 
        y = (lp.shift(-h)-lp)[m]; ok = (y.notna() & kk.notna()).values; Y, G = y.values[ok], kk.values[ok].astype(int); n = len(Y)
        base = np.median(Y); med = np.array([np.median(Y[G == j]) for j in range(4)])
        sh = RNG.integers(200, n-200, 3000); sim = np.array([[np.median(Y[g == j]) for j in range(4)] for g in (np.roll(G, s) for s in sh)])
        T.append(dict(h=h, base=f(np.exp(base)-1), rows=[dict(med=f(np.exp(med[j])-1), win=f((Y[G == j] > 0).mean(), 3), p=f(np.mean(np.abs(sim[:, j]-base) >= abs(med[j]-base)), 3)) for j in range(4)]))
    O["phase"] = dict(names=PH, days=[int((kk == j).sum()) for j in range(4)], runs=[runs(kk.where(kk == j)) for j in range(4)], fwd=T, now=PH[int(k.iloc[-1])], since=str(k.index[(k != k.iloc[-1]).values.nonzero()[0][-1]+1].date()))
    # robustness: other look-back windows, and halves of the sample, 90-day returns
    y = lp.shift(-90)-lp; O["robust"] = [dict(w=w, med=[f(np.exp(y[m & (q == j).values].median())-1, 3) for j in range(4)]) for w in (60, 90, 120, 180) for q in [phases(px.index, w)[0]]]
    O["halves"] = [[a+"–"+b, [f(np.exp(y.loc[a:b][(k == j).loc[a:b]].median())-1, 3) for j in range(4)]] for a, b in (("2012", "2018"), ("2019", "2026"))]
    # 5 four-year stage x curve direction
    dates = [pd.Timestamp(c["low"]) for c in C]; st = pd.Series(np.nan, px.index)
    O["series"] = dict(px=[[str(d.date()), f(v, 1)] for d, v in px.loc["2012":].iloc[::-10][::-1].items()], slope=[[str(d.date()), f(v, 2)] for d, v in sl.loc["2012":].iloc[::-10][::-1].items()], y2=[[str(d.date()), f(v, 2)] for d, v in y2.loc["2012":].iloc[::-10][::-1].items()])
    # curve troughs (most inverted/flattest point) near each low
    O["trough"] = [dict(low=str(d.date()), t=str(sl.loc[d-pd.Timedelta(days=400):d+pd.Timedelta(days=500)].idxmin().date()), v=f(sl.loc[d-pd.Timedelta(days=400):d+pd.Timedelta(days=500)].min(), 2)) for d in dates]
    (RAW.parent/"cycle.json").write_text(json.dumps(O, separators=(",", ":")))
    if "-v" in sys.argv:
        for a in ("cycles", "turns", "years", "year_p", "phase", "robust", "halves", "trough"): print(a, json.dumps(O[a], indent=None))
