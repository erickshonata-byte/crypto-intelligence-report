"""Turn raw feeds into data/report.json: regime scores, forecast, cycle, trade maths."""
import json, re, html, numpy as np, pandas as pd, warnings
from concurrent.futures import ProcessPoolExecutor
from lab import *
from options import surface
from screen import screen, basket
warnings.filterwarnings("ignore")
RNG = np.random.default_rng(20261225)
def f(x, n=4): return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), n)
def ser(s, n=4, step=1): s = s.dropna().iloc[::-step][::-1]; return [[str(d.date()), f(v, n)] for d, v in s.items()]

def _w(a):
    n, h = a; p = panel(); X = features(p); r = walk(p, X, h, SETS[n]); return n, h, score(r, h), float(r.pred.iloc[-1])

def etf_table():
    t = (RAW/"etf_btc.html").read_text(encoding="utf8"); t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S); t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    out = {}
    for m in re.finditer(r"(?:Mon|Tue|Wed|Thu|Fri), (\w{3} \d{1,2}) (?:\* )?([+\u2212-])\$([\d.]+)([MB]) [+\u2212-]\$[\d.]+[MB] \$[\d,]+", t):
        d = pd.to_datetime(m[1]+" 2026", format="%b %d %Y"); out[d] = (1 if m[2] == "+" else -1)*float(m[3])*(1000 if m[4] == "B" else 1)
    return pd.Series(out).sort_index()

def vol_forecast(r):
    """EWMA vol, annualised %."""
    return np.sqrt((r**2).ewm(halflife=12).mean()*365)

def simulate(S, sig0, sigL, z, days, n=40000, drift=None, k=.03, steps=1):
    """Bootstrap of standardised real BTC returns; vol decays from sig0 to sigL. drift = cumulative median log drift path."""
    T = days*steps; q = RNG.choice(z, (n, T)); t = np.arange(T)/steps; sig = sigL+(sig0-sigL)*np.exp(-k*t)
    x = np.cumsum(q*sig/np.sqrt(365*steps), axis=1); x -= np.median(x, axis=0)
    if drift is not None: x += drift
    return S*np.exp(x)

DOTS = (3, 7, 14, 30, 60, 90, 180, 365)
def calibrate(px):
    """Walk-forward since 2018. Does the 80% band hold the truth 80% of the time, and how close did the middle of the band land?"""
    r = np.log(px).diff().dropna(); v = vol_forecast(r)/np.sqrt(365); z = (r/v.shift(1)).dropna(); L = v.expanding(200).median(); out = []
    for h in DOTS:
        hit, hit50, miss = 0, 0, []
        for t in r.loc["2018":].index[:-h:max(7, h//4)]:
            zz = z.loc[:t].tail(1500).values; T = np.arange(h); s = L[t]+(v[t]-L[t])*np.exp(-.03*T); x = (RNG.choice(zz, (1500, h))*s).sum(1); x -= np.median(x)
            y = np.log(px[t+pd.Timedelta(days=h)]/px[t]); a, b, c, d = np.quantile(x, [.1, .25, .75, .9]); hit += a <= y <= d; hit50 += b <= y <= c; miss.append(abs(np.exp(y)-1))
        n = len(miss); m = np.array(miss); out.append(dict(h=h, cover80=hit/n, cover50=hit50/n, n=n, indep=int((px.index[-1]-pd.Timestamp("2018-01-01")).days//h), w5=float((m <= .05).mean()), w10=float((m <= .10).mean()), miss=float(np.median(m))))
    return out

def main():
    now = pd.Timestamp.now("UTC").tz_localize(None); R = {"generated": now.isoformat()[:16]+" UTC"}
    p = panel(); S = float(next(x for x in J("fticker.json") if x["symbol"] == "BTCUSDT")["lastPrice"]); cg = J("cg_markets.json"); S = float(cg[0]["current_price"]); R["spot"] = S
    # the walk-forward test is the slow step, so reuse it when the last daily close has not changed
    cf_ = ROOT/"data"/"cache_skill.json"; key = str(p.px.dropna().index[-1].date()); old = json.loads(cf_.read_text()) if cf_.exists() else {}
    if old.get("key") == key and "w10" in (old.get("CAL") or [{}])[0]: W, CAL = old["W"], old["CAL"]
    else:
        with ProcessPoolExecutor(8) as ex: W = list(ex.map(_w, [(n, h) for n in SETS for h in (180, 90, 30, 7)]))
        CAL = calibrate(p.px.dropna()); cf_.write_text(json.dumps(dict(key=key, W=W, CAL=CAL), default=float))
    R["skill"] = [dict(model=n, now=f(z), **{k: f(v) for k, v in s.items()}) for n, h, s, z in W]
    X = features(p); t = ic_table(p, X); R["ic"] = [dict(f=r.f, h=int(r.h), ic=f(r.ic, 3), t=f(r.t, 2)) for r in t.itertuples()]
    px = p.px.dropna(); px.loc[px.index[-1]+pd.Timedelta(days=1)] = S; r = np.log(px).diff().dropna()
    # ---------- vol + forecast
    k4 = pd.DataFrame(J("btc_4h.json")).iloc[:, :8].astype(float); c4 = np.log(k4[4]).diff().dropna(); v4 = c4.ewm(halflife=60).std(); z4 = (c4/v4.shift(1)).dropna().tail(900); z4 = ((z4-z4.mean())/z4.std()).values
    rv = {d: float(r.tail(d).std()*np.sqrt(365)*100) for d in (7, 14, 30, 90)}; ew = float(vol_forecast(r).iloc[-1]*100); sf = surface(now); near = min(sf, key=lambda x: abs(x["days"]-7)); mon = min(sf, key=lambda x: abs(x["days"]-30))
    v7 = .5*near["atm"]+.5*float(c4.tail(84).std()*np.sqrt(365*6)*100); vL = .5*float(vol_forecast(r).loc["2023":].median()*100)+.5*mon["atm"]
    v = vol_forecast(r)/np.sqrt(365); z = (r/v.shift(1)).dropna().loc["2015":]; z = ((z-z.mean())/z.std()).values
    mac = {h: next(w[3] for w in W if w[0] == "macro" and w[1] == h) for h in (30, 90)}
    d30, d90 = .5*mac[30], .5*mac[90]  # shrink by half: skill is small and the best of five models was picked
    days = np.arange(1, 366); drift = np.interp(days, [0, 7, 30, 90, 180, 365], [0, 0, d30, d90, d90/2, .08])
    wk = simulate(S, v7/100, vL/100, z4, 8, steps=6); yr = simulate(S, v7/100, vL/100, z, 365, drift=drift, n=30000)
    qs = [.05, .1, .25, .5, .75, .9, .95]; fan = lambda a: np.quantile(a, qs, axis=0).T
    R["week"] = dict(q=[[round(x) for x in q] for q in fan(wk)[5:42:6]], start=str(now.date()), up=float((wk[:, 41] > S).mean()), above={str(l): float((wk[:, 41] > l).mean()) for l in range(42000, 60001, 2000)}, above5={str(l): float((wk[:, 31] > l).mean()) for l in range(42000, 60001, 2000)}, touch={str(l): float(((wk[:, :42].max(1) >= l) if l > S else (wk[:, :42].min(1) <= l)).mean()) for l in (41000, 42500, 44000, 45000, 46000, 47000, 48000, 49000, 51100, 51600, 52000, 53000, 54000, 56000, 58000, 60000)})
    cx = min((o for o in sf if o["days"] <= 8 and o["oi"] > 100), key=lambda x: abs(x["days"]-7)); ci = int(np.clip(round(cx["days"]*6)-1, 0, wk.shape[1]-1))  # compare all three views on one date
    R["week"]["cmp"] = dict(exp=str(cx["exp"])[:10], above={str(l): float((wk[:, ci] > l).mean()) for l in range(42000, 60001, 2000)})
    fy = fan(yr); R["year"] = dict(q=[[int(d)]+[round(x) for x in fy[d-1]] for d in list(range(1, 30, 2))+list(range(30, 366, 5))+[365]])
    H = {}
    for d in (7, 30, 90, 180, 365):
        a = wk[:, 41] if d == 7 else yr[:, d-1]; path = wk[:, :42] if d == 7 else yr[:, :d]
        H[d] = dict(q=[round(x) for x in np.quantile(a, qs)], up=f((a > S).mean()), low=f((path.min(1) < 41000).mean()), hi60=f((path.max(1) > 60000).mean()), hi80=f((path.max(1) > 80000).mean()), ath=f((path.max(1) > 126000).mean()), bk36=f((path.min(1) < 36700).mean()))
    # dated dots: the middle price on each date, its range, and how close past forecasts of that length came
    CD = {c["h"]: c for c in CAL}; day0 = now.normalize()
    R["dots"] = [dict(h=d, date=str((day0+pd.Timedelta(days=d)).date()), q=[round(x) for x in np.quantile(wk[:, d*6-1] if d <= 7 else yr[:, d-1], qs)], w10=f(CD[d]["w10"], 3), w5=f(CD[d]["w5"], 3), miss=f(CD[d]["miss"], 3), c80=f(CD[d]["cover80"], 3), n=CD[d]["n"], indep=CD[d]["indep"]) for d in DOTS]
    lo_, hi_ = np.minimum.accumulate(yr, 1), np.maximum.accumulate(yr, 1); R["reach"] = []
    for lv in (36700, 41000, 60000, 70000):
        pr = ((lo_ <= lv) if lv < S else (hi_ >= lv)).mean(0); at = np.where(pr >= .5)[0]
        R["reach"].append(dict(level=lv, p=[[d, f(pr[d-1], 3)] for d in [1]+list(range(5, 366, 5))], half=str((day0+pd.Timedelta(days=int(at[0])+1)).date()) if len(at) else None, halfd=int(at[0])+1 if len(at) else None, y=f(pr[-1], 3)))
    R["horizon"] = H; R["drift"] = dict(d30=f(d30), d90=f(d90), y=.08, m30=f(mac[30]), m90=f(mac[90])); R["cal"] = CAL
    e30 = yr[:, 364]; R["buckets"] = [dict(a=a, b=b, p=f(((e30 >= a) & (e30 < b)).mean())) for a, b in ((0, 36000), (36000, 50000), (50000, 80000), (80000, 126000), (126000, 1e9))]
    R["vol"] = dict(rv={k: f(v, 1) for k, v in rv.items()}, ewma=f(ew, 1), used=f(v7, 1), long=f(vL, 1), dvol=f(J("dvol.json")["result"]["data"][-1][4], 1)); R["dvol"] = [[str(pd.Timestamp(x[0], unit="ms").date()), x[4]] for x in J("dvol.json")["result"]["data"]][-400:]
    R["options"] = [{k: (v if not isinstance(v, (float, np.floating)) else f(v, 4)) for k, v in o.items() if k not in ("p", "strikes")} | {"p": {str(k): f(v, 3) for k, v in o["p"].items()}} for o in sf if o["oi"] > 100]
    big = max(sf, key=lambda o: o["oi"]*(o["days"] < 45)); R["strikes"] = dict(exp=big["exp"], rows=[x for x in big["strikes"] if 25000 <= x["K"] <= 90000])
    pm = [m for e in J("polymarket.json")["events"] if re.match(r"Bitcoin above ___ on", e["title"]) for m in [dict(date=e["endDate"][:10], p={x["groupItemTitle"].replace(",", ""): float(json.loads(x["outcomePrices"])[0]) for x in e["markets"]})]]; R["poly"] = sorted(pm, key=lambda x: x["date"])
    fed = {e["title"]: [[m.get("groupItemTitle") or "Yes", float(json.loads(m["outcomePrices"])[0])] for m in e["markets"] if not m.get("closed")] for e in J("polymarket_fed.json")["events"] if e["title"] in ("Fed Decision in January?", "Fed Decision in March?", "How many Fed rate hikes in 2027?")}; R["fed"] = fed
    # ---------- cycle
    peaks = {"2013": "2013-11-30", "2017": "2017-12-17", "2021": "2021-11-08", "2025": None}; cyc = {}
    pk = px.loc["2025":].idxmax(); peaks["2025"] = str(pk.date())
    for k, d in peaks.items():
        d = pd.Timestamp(d); d = px.loc[d-pd.Timedelta(days=20):d+pd.Timedelta(days=20)].idxmax(); w = px.loc[d:d+pd.Timedelta(days=1000)]; lo = px.loc[d:d+pd.Timedelta(days=700)]; lo = lo.idxmin()
        cyc[k] = dict(peak=str(d.date()), px=f(px[d], 0), low=str(lo.date()), lowpx=f(px[lo], 0), dd=f(px[lo]/px[d]-1), days=int((lo-d).days), path=[[int((i-d).days), f(v/px[d]-1, 4)] for i, v in w.iloc[::5].items()], hit60=next((int((i-d).days) for i, v in w.items() if v/px[d]-1 <= -.6), None))
    R["cycle"] = cyc; R["cycle_now"] = dict(day=int((px.index[-1]-pk).days), dd=f(S/px[pk]-1), low=f(px.loc["2026-12"].min(), 0))
    # ---------- history tests
    c = p.px; fw = {h: c.shift(-h)/c-1 for h in (7, 30, 90, 180, 365)}; mv = p.mvrv
    hma = np.log(c)-np.log(c.rolling(200).mean()); bk = (c > c.shift(1).rolling(20).max())
    C = {"Any day since 2012": c.index >= "2012-01-01", "Price near realized price (MVRV 0.90–1.05)": mv.between(.9, 1.05) & (c.index > "2011-06"), "Extreme fear (index ≤ 20)": p.fng <= 20,
         "Curve 0–0.5% and flattening over 90d": p.s2.between(0, .5) & (p.s2.diff(90) < -.1) & (c.index >= "2012-01-01"), "Curve steepening over 90d (≥ +0.25)": (p.s2.diff(90) > .25) & (c.index >= "2012-01-01"), "Fed hiking and price 10%+ below 200d": (p.ff.diff(180) > 0) & (hma < -.1) & (c.index >= "2012-01-01"),
         "Within 3% of the 20-day high, below 200d": (c/c.shift(1).rolling(20).max()).between(.97, 1) & (hma < 0) & (c.index >= "2014-01-01"), "20-day breakout while below 200d": bk & ~bk.shift(1, fill_value=False) & (hma < 0) & (c.index >= "2014-01-01")}
    H2 = []
    for n, m in C.items():
        m = pd.Series(m, c.index).fillna(False); past = m & (c.index < now-pd.Timedelta(days=8)); ep = int((past & ~past.shift(1, fill_value=False).rolling(90, min_periods=1).max().astype(bool)).sum()); row = dict(name=n, episodes=ep, days=int(past.sum()), h={})
        for h, y in fw.items(): q = y[m].dropna(); row["h"][h] = dict(med=f(q.median()), win=f((q > 0).mean()), lo=f(q.quantile(.1)), hi=f(q.quantile(.9)), n=len(q))
        H2.append(row)
    R["history"] = H2
    # ---------- macro + series
    fr = {k: fred(k) for k in "T10Y2Y T10Y3M DGS10 DGS2 DGS3MO DGS30 DFII10 T10YIE BAMLH0A0HYM2 CPIAUCSL PCEPILFE UNRATE PAYEMS ICSA DFEDTARU NFCI WALCL WTREGEN RRPONTSYD WRESBAL M2SL USREC".split()}
    mk = {k: yahoo(k) for k in "dxy gold spx ndx vix mstr coin oil".split()}
    def chg(s, d): s = s.dropna(); return f(s.iloc[-1]-s.loc[:s.index[-1]-pd.Timedelta(days=d)].iloc[-1], 3)
    yoy = lambda s: s.pct_change(12)*100
    R["macro"] = dict(rows=[dict(k=n, v=f(s.iloc[-1], 2), d=str(s.index[-1].date()), c30=chg(s, 30), c90=chg(s, 90), c365=chg(s, 365)) for n, s in [("Fed funds upper bound", fr["DFEDTARU"]), ("10-year yield", fr["DGS10"]), ("2-year yield", fr["DGS2"]), ("30-year yield", fr["DGS30"]), ("10-year real yield", fr["DFII10"]), ("10y–2y slope", fr["T10Y2Y"]), ("10y–3m slope", fr["T10Y3M"]), ("High-yield spread", fr["BAMLH0A0HYM2"]), ("CPI, year on year", yoy(fr["CPIAUCSL"]).dropna()), ("Core PCE, year on year", yoy(fr["PCEPILFE"]).dropna()), ("Unemployment rate", fr["UNRATE"]), ("Financial conditions (NFCI)", fr["NFCI"])]],
        curve=dict(tenors=["3M", "2Y", "10Y", "30Y"], now=[f(fr[k].iloc[-1], 2) for k in ("DGS3MO", "DGS2", "DGS10", "DGS30")], ago=[f(fr[k].loc[:fr[k].index[-1]-pd.Timedelta(days=365)].iloc[-1], 2) for k in ("DGS3MO", "DGS2", "DGS10", "DGS30")]),
        netliq=f(p.netliq.iloc[-1], 0), netliq90=f(p.netliq.iloc[-1]-p.netliq.iloc[-91], 0), reserves=f(fr["WRESBAL"].iloc[-1]/1e3, 0))
    R["mk"] = {k: dict(v=f(s.iloc[-1], 2), d7=f(s.iloc[-1]/s.loc[:s.index[-1]-pd.Timedelta(days=7)].iloc[-1]-1), d30=f(s.iloc[-1]/s.loc[:s.index[-1]-pd.Timedelta(days=30)].iloc[-1]-1), d365=f(s.iloc[-1]/s.loc[:s.index[-1]-pd.Timedelta(days=365)].iloc[-1]-1)) for k, s in mk.items()}
    btc = c.dropna(); cor = {}
    for k in ("ndx", "spx", "gold", "dxy"): a = pd.concat([np.log(btc).reindex(mk[k].index).diff(), np.log(mk[k]).diff()], axis=1).dropna().tail(60); cor[k] = f(a.corr().iloc[0, 1], 2)
    R["corr60"] = cor
    R["series"] = dict(px=ser(c.loc["2012":], 0, 7), realized=ser(p.realized.loc["2012":], 0, 7), mvrv=ser(mv.loc["2012":], 3, 7), s2=ser(fr["T10Y2Y"].loc["2012":], 2, 5), ff=ser(p.ff.loc["2012":], 2, 7), real=ser(fr["DFII10"].loc["2020":], 2, 5), dxy=ser(mk["dxy"].loc["2020":], 2, 5),
        recent=[[str(pd.Timestamp(int(x[0]), unit="ms"))[:16], float(x[1]), float(x[2]), float(x[3]), float(x[4])] for x in J("btc_4h.json")[-270:]], fng=ser(p.fng.loc["2024":], 0, 2), stable=ser(p.stable.loc["2024":]/1e9, 1, 3))
    b = {k: bgeo(a, k) for a, k in [("sopr", "sopr"), ("sth-sopr", "sthSopr"), ("sth-mvrv", "sthMvrv"), ("sth-realized-price", "sthRealizedPrice"), ("lth-realized-price", "lthRealizedPrice"), ("nupl", "nupl"), ("puell-multiple", "puellMultiple"), ("reserve-risk", "reserveRisk"), ("supply-profit", "supplyProfitBtc")]}
    b["supplyProfitBtc"] = b["supplyProfitBtc"]/p.reindex(b["supplyProfitBtc"].index).index.map(lambda d: 20129535 if d > pd.Timestamp("2026-11-01") else 20e6)
    pc = lambda s, v=None: f((s.loc["2013":] < (s.iloc[-1] if v is None else v)).mean(), 3)
    puell = p.iss/p.iss.rolling(365).mean(); R["onchain"] = {k: dict(v=f(s.iloc[-1], 4), d=str(s.index[-1].date()), pct=pc(s), c30=chg(s, 30)) for k, s in b.items()} | {"mvrv": dict(v=f(S/p.realized.dropna().iloc[-1], 3), d=str(now.date()), pct=pc(mv.dropna()), c30=chg(mv, 30)), "realized": dict(v=f(p.realized.dropna().iloc[-1], 0)), "puell2": dict(v=f(puell.dropna().iloc[-1], 3), pct=pc(puell.dropna()), d=str(puell.dropna().index[-1].date())),
        "exch": dict(v=f(p.exch.dropna().iloc[-1], 0), c30=chg(p.exch, 30), c7=chg(p.exch, 7), c365=chg(p.exch, 365)), "adr": dict(v=f(p.adr.tail(7).mean(), 0), y=f(p.adr.tail(30).mean()/p.adr.tail(395).head(30).mean()-1)), "hash": dict(v=f(p["hash"].tail(7).mean()/1e6, 0), c30=f(p["hash"].tail(7).mean()/p["hash"].iloc[-37:-30].mean()-1)), "netflow7": f(p.netflow.tail(7).sum(), 0), "netflow30": f(p.netflow.tail(30).sum(), 0)}
    R["series"]["sthrp"] = ser(b["sthRealizedPrice"].loc["2024":], 0, 5); R["series"]["exch"] = ser(p.exch.loc["2024":]/1e6, 3, 5); R["diff"] = J("mempool_diff.json"); R["fees"] = J("mempool_fees.json")
    e = etf_table(); R["etf"] = dict(rows=[[str(d.date()), f(v, 1)] for d, v in e.items()], d30=f(e.tail(30).sum(), 0), d5=f(e.tail(5).sum(), 1), last=f(e.iloc[-1], 1)); st = p.stable.dropna(); R["stable"] = dict(v=f(st.iloc[-1]/1e9, 1), c7=f((st.iloc[-1]-st.iloc[-8])/1e9, 2), c30=f((st.iloc[-1]-st.iloc[-31])/1e9, 2))
    g = J("cg_global.json")["data"]; R["global"] = dict(mcap=g["total_market_cap"]["usd"], dom=g["market_cap_percentage"]["btc"], eth=g["market_cap_percentage"]["eth"]); fg = J("fng.json")["data"]; R["fng"] = dict(v=int(fg[0]["value"]), w=int(fg[7]["value"]), m=int(fg[30]["value"]), run=next(i for i, x in enumerate(fg) if int(x["value"]) > 25))
    fu = pd.DataFrame(J("btc_funding.json")); fu["fundingRate"] = fu.fundingRate.astype(float); R["funding"] = dict(now=f(fu.fundingRate.iloc[-1], 6), a7=f(fu.fundingRate.tail(21).mean()*3*365), a30=f(fu.fundingRate.tail(90).mean()*3*365))
    oi = J("oi_BTCUSDT.json"); ls = J("ls_BTCUSDT.json"); R["oi"] = dict(v=f(float(oi[-1]["sumOpenInterest"]), 0), usd=f(float(oi[-1]["sumOpenInterestValue"]), 0), c7=f(float(oi[-1]["sumOpenInterest"])/float(oi[-8]["sumOpenInterest"])-1), c23=f(float(oi[-1]["sumOpenInterest"])/float(oi[-24]["sumOpenInterest"])-1), rows=[[str(pd.Timestamp(x["timestamp"], unit="ms").date()), round(float(x["sumOpenInterest"]))] for x in oi], ls=float(ls[-1]["longShortRatio"]), ls7=float(ls[-8]["longShortRatio"]))
    ft = [x for x in J("deribit_fut.json")["result"] if re.search(r"-\d+\w{3}\d+$", x["instrument_name"])]; T = lambda n: (pd.to_datetime(n.split("-")[1], format="%d%b%y")+pd.Timedelta(hours=8)-now).total_seconds()/86400; bs = sorted([dict(k=x["instrument_name"], d=T(x["instrument_name"]), b=(x["mark_price"]/x["estimated_delivery_price"]-1)*365/T(x["instrument_name"])) for x in ft if T(x["instrument_name"]) > 25], key=lambda x: x["d"]); R["basis"] = [dict(k=x["k"], d=round(x["d"]), b=f(x["b"])) for x in bs]
    cf = J("cftc.json"); R["cot"] = [[x["report_date_as_yyyy_mm_dd"][:10], int(x["lev_money_positions_long"])-int(x["lev_money_positions_short"]), int(x["asset_mgr_positions_long"])-int(x["asset_mgr_positions_short"])] for x in cf][::-1][-60:]
    # ---------- alts
    rows, ic = screen(); R["screen"] = [x for x in rows if (x["mcap"] or 0) > 9e8 and x["vol7"] > 4e7 and x["sym"] not in ("BTW",)]; R["xs_ic"] = ic; R["movers"] = [dict(sym=x["sym"], r7=f(x["r7"]), r30=f(x["r30"]), atr=f(x["atr"]), mcap=x["mcap"]) for x in sorted(rows, key=lambda x: -(x["r30"] or -9))[:8]]
    rev = J("llama_rev.json")["protocols"]; mc = {m["id"]: m for m in cg}
    M = {"Hyperliquid": ("hyperliquid", r"^Hyperliquid (Perps|Spot)"), "Pump.fun": ("pump-fun", r"^(pump\.fun|PumpSwap)"), "Aave": ("aave", r"^Aave"), "Sky": ("sky", r"^Sky "), "Uniswap": ("uniswap", r"^Uniswap"), "Aerodrome": ("aero", r"^(Aero |Aerodrome|Velodrome)"), "Chainlink": ("chainlink", r"^Chainlink"), "Lighter": ("lighter", r"^Lighter"), "Tron": ("tron", r"^Tron$"), "Ethereum": ("ethereum", r"^Ethereum$"), "Solana": ("solana", r"^Solana$"), "PancakeSwap": ("pancakeswap-token", r"^PancakeSwap"), "Jupiter": ("jupiter-exchange-solana", r"^Jupiter"), "Ethena": ("ethena", r"^Ethena"), "Raydium": ("raydium", r"^Raydium"), "Venice": ("venice-token", r"^Venice")}
    R["fund"] = []
    for n, (i, rx) in M.items():
        q = [x for x in rev if re.match(rx, x["displayName"] or x["name"])]; a, b0 = sum(x.get("total30d") or 0 for x in q), sum(x.get("total60dto30d") or 0 for x in q)
        if i in mc and a > 1e5: R["fund"].append(dict(n=n, sym=mc[i]["symbol"].upper(), mcap=mc[i]["market_cap"], fdv=mc[i].get("fully_diluted_valuation"), rev=a, chg=f(a/b0-1) if b0 else None, ps=f(mc[i]["market_cap"]/(a*365/30), 1), r30=f((mc[i]["price_change_percentage_30d_in_currency"] or 0)/100), parts=[x["name"] for x in q]))
    # ---------- setup maths: chance of entry in 7 days, then target-before-stop within 21 days, fair-coin drift
    P = simulate(S, v7/100, vL/100, z4, 28, steps=6, n=8000); atr = {x["sym"]: x for x in rows}
    def trade(side, entry, stop, tgts, trig, paths, hold=126):
        """trig: limit = fills on touch; close = daily close beyond entry. Returns odds with zero drift."""
        sg = 1 if side == "long" else -1; n0 = paths.shape[1]; res = []; fill = 0
        w = paths[:, :42]
        if trig == "close": cl = paths[:, 5:42:6]; hit = (cl > entry) if sg > 0 else (cl < entry); at = np.where(hit.any(1), hit.argmax(1)*6+5, -1)
        else: hit = (w <= entry) if entry < paths[0, 0]*1.0001 and sg > 0 else (w >= entry); at = np.where(hit.any(1), hit.argmax(1), -1)
        ids = np.where(at >= 0)[0]; out = {str(x): 0 for x in tgts}; R_ = []
        for i in ids:
            q = paths[i, at[i]+1:at[i]+1+hold]*(1 if trig == "close" else entry/paths[i, at[i]]); fillpx = paths[i, at[i]] if trig == "close" else entry; sl = (q <= stop) if sg > 0 else (q >= stop); s_ = sl.argmax() if sl.any() else 10**6
            for x in tgts: tp = (q >= x) if sg > 0 else (q <= x); t_ = tp.argmax() if tp.any() else 10**6; out[str(x)] += t_ < s_
            tp = (q >= tgts[0]) if sg > 0 else (q <= tgts[0]); t_ = tp.argmax() if tp.any() else 10**6; ex_ = stop if s_ < t_ else tgts[0] if t_ < 10**6 else q[-1]; R_.append(sg*(ex_-fillpx)/abs(entry-stop))
        k = max(len(ids), 1); return dict(side=side, entry=entry, stop=stop, tgts=tgts, trig=trig, p_entry=f(len(ids)/len(paths)), p_tgt={a: f(v/k) for a, v in out.items()}, ev=f(np.mean(R_) if R_ else 0, 2), rr=[f(abs(x-entry)/abs(entry-stop), 2) for x in tgts])
    def alt(sym): a = atr[sym]; vv = float(np.std(np.diff(np.log(a["spark"][-31:]))))*np.sqrt(365); return simulate(a["px"], vv, vv, z4, 28, steps=6, n=8000)
    R["trades_math"] = {"btc_break": trade("long", 51600, 48600, [56000, 58100], "close", P), "btc_fade": trade("short", 51000, 52900, [46600, 44000], "limit", P), "btc_low": trade("long", 42500, 39800, [48700, 51000], "limit", P)}
    hy = atr["HYPE"]; R["trades_math"]["hype"] = trade("long", 66, 60.4, [76, 84], "limit", alt("HYPE"))
    big_ = [s for s in J("universe.json") if (atr.get(s.replace("USDT", "").replace("1000", "")) or {}).get("mcap") and atr[s.replace("USDT", "").replace("1000", "")]["mcap"] > 9e8]; R["basket"] = basket(big_)
    R["btc_ta"] = dict(ma50=f(px.tail(50).mean(), 0), ma200=f(px.tail(200).mean(), 0), w200=f(px.tail(1400).mean(), 0), hi20=atr["BTC"]["hi20"], lo20=atr["BTC"]["lo20"], atr=f(atr["BTC"]["atr"]), d7=f(S/px.iloc[-8]-1), d30=f(S/px.iloc[-31]-1), ytd=f(S/px.loc["2025-12-31"]-1), rsi=f((lambda d: 100-100/(1+d.clip(lower=0).ewm(alpha=1/14).mean().iloc[-1]/-d.clip(upper=0).ewm(alpha=1/14).mean().iloc[-1]))(px.diff().dropna()), 1))
    R["feeds"] = json.loads((ROOT/"data/status.json").read_text()); (ROOT/"data/report.json").write_text(json.dumps(R, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    return R
if __name__ == "__main__":
    R = main(); print("report.json written", R["generated"], "BTC", R["spot"])
