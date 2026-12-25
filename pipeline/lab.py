"""Signal lab: which inputs have actually predicted BTC? Everything here is walk-forward (only past data used)."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; RAW = ROOT/"data"/"raw"
J = lambda f: json.loads((RAW/f).read_text(encoding="utf8"))

def fred(s):
    d = pd.read_csv(RAW/f"fred_{s}.csv"); d.columns = ["d", "v"]
    return pd.Series(pd.to_numeric(d.v, errors="coerce").values, pd.to_datetime(d.d)).dropna()
def yahoo(k):
    r = J(f"y_{k}.json")["chart"]["result"][0]
    s = pd.Series(r["indicators"]["quote"][0]["close"], pd.to_datetime(r["timestamp"], unit="s").normalize()).dropna()
    return s[~s.index.duplicated(keep="last")]
def bgeo(f, k):
    d = J(f"bg_{f}.json"); s = pd.Series([float(x[k]) if x.get(k) is not None else np.nan for x in d], pd.to_datetime([x["d"] for x in d])).dropna()
    return s[~s.index.duplicated(keep="last")].sort_index()

def panel():
    cm = pd.DataFrame(J("cm_btc.json")); cm.index = pd.to_datetime(cm.time).dt.tz_localize(None).dt.normalize()
    cm = cm[[c for c in cm if "status" not in c and c not in ("asset", "time")]].apply(pd.to_numeric, errors="coerce")
    p = pd.DataFrame(index=cm.index); p["px"] = cm.PriceUSD; p["mvrv"] = cm.CapMVRVCur
    p["realized"] = p.px/p.mvrv; p["adr"] = cm.AdrActCnt; p["hash"] = cm.HashRate; p["exch"] = cm.SplyExNtv
    p["netflow"] = cm.FlowInExNtv-cm.FlowOutExNtv; p["iss"] = cm.IssTotUSD
    # publication lags so the back-test never sees a number before it was public
    al = lambda s, lag: s.shift(lag, freq="D").reindex(p.index.union(s.index)).sort_index().ffill().reindex(p.index)
    for k, s, lag in [("s2", "T10Y2Y", 1), ("s3m", "T10Y3M", 1), ("y10", "DGS10", 1), ("y2", "DGS2", 1), ("real", "DFII10", 1), ("be", "T10YIE", 1),
                      ("walcl", "WALCL", 2), ("rrp", "RRPONTSYD", 1), ("tga", "WTREGEN", 2), ("nfci", "NFCI", 6), ("m2", "M2SL", 55), ("usd", "DTWEXBGS", 4), ("ff", "DFEDTARU", 0)]:
        x = fred(s); x.index = x.index.normalize(); p[k] = al(x, lag) if lag else x.reindex(p.index.union(x.index)).sort_index().ffill().reindex(p.index)
    p["netliq"] = p.walcl/1e3-p.rrp.fillna(0)-p.tga/1e3
    f = J("fng.json")["data"]; s = pd.Series([int(x["value"]) for x in f], pd.to_datetime([int(x["timestamp"]) for x in f], unit="s").normalize()).sort_index()
    p["fng"] = s[~s.index.duplicated(keep="last")].reindex(p.index)
    st = J("llama_stable.json"); s = pd.Series([x["totalCirculatingUSD"]["peggedUSD"] for x in st], pd.to_datetime([int(x["date"]) for x in st], unit="s").normalize())
    p["stable"] = s[~s.index.duplicated(keep="last")].reindex(p.index)
    return p

def features(p):
    l = np.log(p.px); X = pd.DataFrame(index=p.index)
    X["valuation (MVRV)"] = np.log(p.mvrv); X["mom 30d"] = l.diff(30); X["mom 7d"] = l.diff(7); X["vs 200d avg"] = l-np.log(p.px.rolling(200).mean())
    X["active addresses"] = np.log(p.adr.rolling(30).mean()/p.adr.rolling(365).mean()); X["exchange netflow 30d"] = -p.netflow.rolling(30).sum()/p.exch
    X["hash ribbon"] = np.log(p["hash"].rolling(30).mean()/p["hash"].rolling(60).mean())
    X["10y-2y slope"] = p.s2; X["slope chg 90d"] = p.s2.diff(90); X["real yield chg 90d"] = p.real.diff(90); X["dollar chg 90d"] = np.log(p.usd).diff(90)
    X["net liquidity chg 90d"] = np.log(p.netliq).diff(90); X["fin. conditions"] = p.nfci
    X["stablecoin growth 30d"] = np.log(p.stable).diff(30).where(p.stable > 1e9); X["fear & greed"] = p.fng
    return X

def ic_table(p, X, start="2014-01-01"):
    out = []
    for h in (7, 30, 90, 180):
        y = np.log(p.px).shift(-h)-np.log(p.px)
        for c in X:
            d = pd.concat([X[c], y], axis=1).dropna().loc[start:]
            r = d.rank().corr().iloc[0, 1]; n = len(d)/h  # effective independent samples
            half = [g.rank().corr().iloc[0, 1] for g in (d.iloc[:len(d)//2], d.iloc[len(d)//2:])]
            out.append(dict(f=c, h=h, ic=r, t=r*np.sqrt(max(n-2, 1)/(1-r*r)), n=n, a=half[0], b=half[1]))
    return pd.DataFrame(out)

def walk(p, X, h, cols, start="2017-01-01", lam=20., cap=1.0, step=7):
    """Expanding-window ridge, refit weekly. Train targets end h days before the forecast date."""
    y = (np.log(p.px).shift(-h)-np.log(p.px)); Z = X[cols]; ok = Z.notna().all(axis=1); res = []
    idx = p.index[ok & (p.index >= start)][::step]
    for t in idx:
        tr = ok & (p.index <= t-pd.Timedelta(days=h)) & y.notna() & (p.index >= "2012-01-01"); A = Z[tr].iloc[::3]; b = y[tr].iloc[::3]
        if len(A) < 200: continue
        m, s = A.mean(), A.std(); Q = ((A-m)/s).clip(-3, 3).values; mu = b.mean()
        w = np.linalg.solve(Q.T@Q/len(Q)*len(Q)/h*3+lam*np.eye(Q.shape[1]), Q.T@(b.values-mu)/h*3)
        z = ((Z.loc[t]-m)/s).clip(-3, 3).values; res.append((t, float(z@w+mu), float(mu), y.get(t, np.nan)))
    return pd.DataFrame(res, columns=["t", "pred", "mean", "y"]).set_index("t")

def score(r, h):
    d = r.dropna(); e0 = (d.y**2).sum(); em = ((d.y-d["mean"])**2).sum(); e = ((d.y-d.pred)**2).sum()
    return dict(h=h, n=len(d), indep=round(len(d)*7/h), r2_vs_rw=1-e/e0, r2_vs_mean=1-e/em, hit=float((np.sign(d.pred) == np.sign(d.y)).mean()), base=float((d.y > 0).mean()), corr=d[["pred", "y"]].corr().iloc[0, 1])

SETS = {"momentum": ["mom 30d", "vs 200d avg"], "valuation": ["valuation (MVRV)"], "on-chain": ["valuation (MVRV)", "active addresses", "exchange netflow 30d", "hash ribbon"],
        "macro": ["10y-2y slope", "slope chg 90d", "real yield chg 90d", "dollar chg 90d", "fin. conditions"],
        "combined": ["valuation (MVRV)", "vs 200d avg", "active addresses", "10y-2y slope", "slope chg 90d", "real yield chg 90d", "dollar chg 90d"]}
if __name__ == "__main__":
    p = panel(); X = features(p); pd.set_option("display.width", 220)
    print(p.iloc[-3:].T.to_string()); t = ic_table(p, X)
    print(t.pivot(index="f", columns="h", values="ic").round(2)); print(t.pivot(index="f", columns="h", values="t").round(1))
    print(t[t.h == 90][["f", "a", "b"]].round(2).to_string())
    for n, c in SETS.items():
        for h in (7, 30, 90, 180):
            r = walk(p, X, h, c); s = score(r, h); print(n, {k: round(float(v), 3) for k, v in s.items()}, "NOW", round(r.pred.iloc[-1], 3))
    # episodes and conditional stats
    c = p.px; f = {h: c.shift(-h)/c-1 for h in (7, 30, 90, 180, 365)}
    def cond(name, m):
        m = m.fillna(False); ep = (m & ~m.shift(1, fill_value=False).rolling(90, min_periods=1).max().astype(bool)); print(name, "days", m.sum(), "episodes", [str(d.date()) for d in p.index[ep]])
        for h, y in f.items(): v = y[m].dropna(); print("  ", h, "med %.1f%% win %.0f%% p10 %.0f p90 %.0f n%d" % (v.median()*100, (v > 0).mean()*100, v.quantile(.1)*100, v.quantile(.9)*100, len(v)), "all med %.1f win %.0f" % (y.loc["2012":].median()*100, (y.loc["2012":].dropna() > 0).mean()*100))
    cond("MVRV 0.9-1.05", p.mvrv.between(.9, 1.05) & (p.index > "2011-06")); cond("FNG<=20", p.fng <= 20); cond("reclaim: MVRV crosses 1 up", (p.mvrv > 1) & (p.mvrv.shift(1).rolling(14).max() < 1))
    hik = p.ff.diff(180) > 0; cond("hiking & below 200d", hik & (X["vs 200d avg"] < -.1)); cond("curve 0..0.5 and flattening 90d", p.s2.between(0, .5) & (p.s2.diff(90) < -.1))
    print("slope now", p.s2.iloc[-1], p.s2.diff(90).iloc[-1], p.s2.diff(365).iloc[-1]); print(bgeo("etf-flow-btc", "etfFlow").tail(12)); print(bgeo("etf-flow-btc", "etfFlow").tail(21).sum())
