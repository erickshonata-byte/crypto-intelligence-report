"""Signals in the style of CryptoQuant, Glassnode and Token Terminal, rebuilt from free data and tested. Writes data/signals.json."""
import json, sys, numpy as np, pandas as pd
from lab import *
from fetch import SUP
RNG = np.random.default_rng(11)
f = lambda x, n=4: None if x is None or not np.isfinite(x) else round(float(x), n)
def bg(m, k): 
    s = pd.DataFrame(J(f"bg_{m}.json")); return pd.to_numeric(pd.Series(s[k].values, pd.to_datetime(s.d)), errors="coerce").dropna()
def ser(s, step=7, n=4): return [[str(d.date()), f(v, n)] for d, v in s.dropna().iloc[::-step][::-1].items()]

if __name__ == "__main__":
    p = panel(); px = p.px.dropna(); lp = np.log(px); O = {}
    sth, stc, lsopr, ssopr, tmm, lrp = bg("sth-mvrv", "sthMvrv"), bg("sth-realized-price", "sthRealizedPrice"), bg("lth-sopr", "lthSopr"), bg("sth-sopr", "sthSopr"), bg("true-market-mean", "trueMarketMean"), bg("lth-realized-price", "lthRealizedPrice")
    # CryptoQuant style: valuation index minus its own 365-day average. Their weights are private, so this uses equal z-scores of MVRV and NUPL.
    mv = p.mvrv.loc["2011-06":].dropna(); z = lambda s: (s-s.rolling(1460, min_periods=365).mean())/s.rolling(1460, min_periods=365).std()
    pnl = (z(np.log(mv))+z(1-1/mv))/2; bb = pnl-pnl.rolling(365, min_periods=300).mean()
    a = pd.DataFrame(J("spot_pair.json"), columns=["t", "cb", "bn"]); prem = pd.Series((a.cb/a.bn-1).values, pd.to_datetime(a.t, unit="s")); p30 = prem.rolling(30).mean()
    st = p.stable.dropna(); sg = st.pct_change(30)
    S = [("CryptoQuant", "Bull-bear cycle below zero", bb < 0, bb, "2013"), ("CryptoQuant", "Coinbase premium positive, 30-day average", p30 > 0, p30, "2019"), ("CryptoQuant", "Long-term holders selling at a loss", lsopr.rolling(7).mean() < 1, lsopr.rolling(7).mean(), "2022-12-25"),
         ("Glassnode", "Price below the average cost of all coins", mv < 1, mv, "2012"), ("Glassnode", "Recent buyers 15% or more under water", sth < .85, sth, "2022-12-25"), ("Glassnode", "Stablecoin supply growing over 30 days", sg > 0, sg, "2019")]
    rows = []
    for src, n, m, raw, start in S:
        m = m.where(raw.notna()).dropna().astype(bool); m = m[m.index >= start]; r = dict(src=src, name=n, start=str(m.index[0].date()), on=bool(m.iloc[-1]), asof=str(m.index[-1].date()), now=f(raw.dropna().iloc[-1]), share=f(m.mean(), 3), episodes=int((m & ~m.shift(1, fill_value=False).rolling(60, min_periods=1).max().astype(bool)).sum()), h={})
        for h in (30, 90):
            y = (lp.shift(-h)-lp).reindex(m.index); ok = y.notna(); Y, G = y[ok].values, m[ok].values; d = np.median(Y[G])-np.median(Y[~G]); nn = len(Y)
            sim = np.array([np.median(Y[g])-np.median(Y[~g]) for g in (np.roll(G, s) for s in RNG.integers(60, nn-60, 3000))]); r["h"][h] = dict(on=f(np.exp(np.median(Y[G]))-1), off=f(np.exp(np.median(Y[~G]))-1), win=f((Y[G] > 0).mean(), 3), p=f(np.mean(np.abs(sim) >= abs(d)), 3))
        rows.append(r)
    O["tests"] = rows; O["bb"] = ser(bb.rolling(7).mean().loc["2013":], 5, 3); O["bb_now"] = f(bb.dropna().iloc[-1], 2); O["bb_low"] = [[str(q.idxmin().date()), f(q.min(), 2)] for q in (bb.loc[a:b] for a, b in (("2013", "2015"), ("2016", "2019-06"), ("2021-06", "2023"), ("2025", "2027")))]; O["prem"] = ser(p30.loc["2024":]*100, 3, 4); O["prem_now"] = dict(d7=f(prem.tail(7).mean(), 6), d30=f(p30.iloc[-1], 6), last=str(prem.index[-1].date()))
    O["ladder"] = dict(tmm=f(tmm.iloc[-1], 0), sth=f(stc.iloc[-1], 0), lth=f(lrp.iloc[-1], 0), real=f((px/p.mvrv).dropna().iloc[-1], 0), d=str(tmm.index[-1].date()))
    c = pd.DataFrame(dict(px=px, tmm=tmm, sth=stc, real=px/p.mvrv)).loc["2022-12-25":]; O["lines"] = {k: ser(c[k], 5, 0) for k in c}
    O["sthsopr_run"] = int((ssopr.rolling(7).mean()[::-1] < 1).cumprod().sum())
    # Token Terminal style: gross fees, share kept, payout to holders minus new supply
    P = {x["sym"]: x for x in json.loads((RAW.parent/"alpha.json").read_text())["value"]["rows"]}; from fetch import VAL; fees = {}; 
    for x in J("llama_fees.json")["protocols"]:
        k = x.get("parentProtocol") or x["slug"]; fees[k] = fees.get(k, 0)+(x.get("total30d") or 0)
    T = []
    for k in SUP:
        try: q = J(f"sup_{k}.json"); mc, pr = (pd.Series([v[1] for v in q[n]], pd.to_datetime([v[0] for v in q[n]], unit="ms")) for n in ("market_caps", "prices")); s = (mc/pr).replace([np.inf, 0], np.nan).dropna()
        except Exception as e: print("no supply", k, e); continue
        r = P.get(k); 
        if r is None: continue
        t = s.index[-1]; g90 = s.iloc[-3:].median()/s.loc[:t-pd.Timedelta(days=88)].iloc[-5:].median()-1; g365 = s.iloc[-3:].median()/s.iloc[:5].median()-1; jump = float(s.pct_change().abs().max())
        fe = fees.get(VAL[k][1], 0); T.append(dict(sym=k, fees=f(fe, 0), rev=f(r["rev"]/12.17, 0), take=f(min(r["rev"]/12.17/fe, 1), 3) if fe else None, pf=f(r["mcap"]/(fe*12.17), 2) if fe else None, ps=r["ps"], hy=r["hy"], g90=f(g90), g365=f(g365), net=f(r["hy"]-g365), days=len(s), jump=f(jump, 3)))
    O["tt"] = T
    (RAW.parent/"signals.json").write_text(json.dumps(O, separators=(",", ":")))
    if "-v" in sys.argv:
        for r in rows: print(r)
        print(O["ladder"], O["prem_now"], "bb", O["bb"][-3:], "run", O["sthsopr_run"]); print(pd.DataFrame(T).to_string())
