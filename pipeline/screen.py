"""Altcoin perp screen + test of which cross-sectional signals worked in the last ~500 days."""
import json, numpy as np, pandas as pd
from lab import J, RAW
STABLE = {"usdt", "usdc", "dai", "usds"}
def load():
    C, V, H, L = {}, {}, {}, {}
    for s in J("universe.json"):
        f = RAW/f"k_{s}.json"
        if not f.exists(): continue
        k = pd.DataFrame(json.loads(f.read_text())).iloc[:, :8].astype(float); i = pd.to_datetime(k[0], unit="ms")
        C[s], H[s], L[s], V[s] = (pd.Series(k[c].values, i) for c in (4, 2, 3, 7))
    return tuple(pd.DataFrame(x).sort_index() for x in (C, H, L, V))
def screen():
    C, H, L, V = load(); lc = np.log(C); btc = lc["BTCUSDT"]
    prem = {p["symbol"]: p for p in J("premium.json")}; mk = {m["symbol"].upper(): m for m in J("cg_markets.json")[::-1]}
    rows = []
    for s in C:
        c = C[s].dropna(); n = len(c); b = s.replace("USDT", "").replace("1000", ""); m = mk.get(b)
        oi = J(f"oi_{s}.json") if (RAW/f"oi_{s}.json").exists() else []; ls = J(f"ls_{s}.json") if (RAW/f"ls_{s}.json").exists() else []
        r = lc[s].diff(); rb = btc.diff(); w = pd.concat([r, rb], axis=1).dropna().tail(60)
        tr = pd.concat([H[s]-L[s], (H[s]-C[s].shift()).abs(), (L[s]-C[s].shift()).abs()], axis=1).max(axis=1)
        g = lambda k: float(np.expm1(lc[s].iloc[-1]-lc[s].iloc[-1-k])) if n > k else None
        rows.append(dict(sym=b, px=float(c.iloc[-1]), mcap=m and m["market_cap"], vol7=float(V[s].tail(8).iloc[:-1].mean()), r7=g(7), r30=g(30), r90=g(90),
            since=float(C[s].iloc[-1]/C[s].get(pd.Timestamp("2026-12-01"), np.nan)-1), rs30=(g(30) or 0)-float(np.expm1(btc.iloc[-1]-btc.iloc[-31])), beta=float(w.cov().iloc[0, 1]/w.iloc[:, 1].var()),
            atr=float(tr.tail(14).mean()/c.iloc[-1]), vs50=float(c.iloc[-1]/c.tail(50).mean()-1), vs200=float(c.iloc[-1]/c.tail(200).mean()-1) if n >= 200 else None,
            hi20=float(H[s].dropna().iloc[-21:-1].max()), lo20=float(L[s].dropna().iloc[-21:-1].min()), hi30=float(H[s].dropna().tail(30).max()), lo10=float(L[s].dropna().tail(10).min()),
            fund=float(prem[s]["lastFundingRate"]), oi=float(oi[-1]["sumOpenInterestValue"]) if oi else None, oi7=float(oi[-1]["sumOpenInterest"])/float(oi[-8]["sumOpenInterest"])-1 if len(oi) > 8 else None,
            ls=float(ls[-1]["longShortRatio"]) if ls else None, spark=[round(float(x), 8) for x in c.tail(45)]))
    # weekly rank-IC of candidate signals (liquid names only, >=60d history)
    y = lc.shift(-7)-lc; sig = {"7-day momentum": lc.diff(7), "30-day momentum": lc.diff(30), "Price vs 50-day average": lc-np.log(C.rolling(50).mean()), "Low volatility": -lc.diff().rolling(30).std(), "Rising volume": np.log(V.rolling(7).mean()/V.rolling(30).mean())}
    liq = V.rolling(30).mean() > 2e7; ic = []
    for k, x in sig.items():
        W = [[] for _ in range(7)]  # one set of separate weeks per starting weekday, because a single weekday can look good by luck
        for i, t in enumerate(C.index[60:-8]):
            d = pd.concat([x.loc[t], y.loc[t]], axis=1)[liq.loc[t]].dropna()
            if len(d) >= 10: W[i % 7].append(d.rank().corr().iloc[0, 1])
        W = [np.array(v) for v in W]; ts = [float(v.mean()/v.std(ddof=1)*len(v)**.5) for v in W]; v = np.concatenate(W)
        ic.append(dict(signal=k, ic=float(v.mean()), t=float(np.mean(ts)), tlo=min(ts), thi=max(ts), weeks=len(W[0]), pos=float((v > 0).mean())))
    return rows, ic
if __name__ == "__main__":
    r, ic = screen(); print(pd.DataFrame(ic).round(3).to_string()); d = pd.DataFrame(r).drop(columns="spark"); d["mcap"] /= 1e9; d["vol7"] /= 1e6; d["oi"] /= 1e6; d["fund"] *= 1e4
    print(d[(d.mcap > .3)].round(3).to_string())

def basket(names=None, k=5, cost=.0015, look=30, lag=0):
    """Weekly: long the k calmest, short the k most volatile coins, each side scaled by inverse beta. cost = per side per week on full turnover."""
    C, H, L, V = load(); C = C[names] if names else C; lc = np.log(C); r = lc.diff(); b = np.log(load()[0]["BTCUSDT"]).diff(); out = []
    for t in C.index[65:-7:7]:
        i = C.index.get_loc(t)-lag; v = r.iloc[i-look+1:i+1].std(); ok = v.index[(r.iloc[i-59:i+1].notna().sum() >= 55) & (V[C.columns].iloc[i-29:i+1].mean() > 2e7) & (v.index != "BTCUSDT")]; v = v[ok].sort_values()
        if len(v) < 2*k+2: continue
        j = C.index.get_loc(t); f = C.iloc[min(j+7, len(C)-1)]/C.iloc[j]-1; B = r.iloc[i-59:i+1]; beta = B.apply(lambda x: x.cov(b.iloc[i-59:i+1]))/b.iloc[i-59:i+1].var()
        lo, hi = v.index[:k], v.index[-k:]; bl, bh = max(beta[lo].mean(), .3), max(beta[hi].mean(), .3); wl, wh = 1/bl, 1/bh; s = 2/(wl+wh)
        out.append((t, s*(wl*f[lo].mean()-wh*f[hi].mean())-2*cost, s*wl, s*wh))
    d = pd.DataFrame(out, columns=["t", "ret", "wl", "wh"]).set_index("t"); x = d.ret
    lastv = r.tail(look).std(); liq = [s for s in C if s != "BTCUSDT" and V[s].tail(30).mean() > 2e7 and C[s].notna().sum() >= 60]; lv = lastv[liq].sort_values()
    return dict(weeks=len(x), mean=float(x.mean()), med=float(x.median()), t=float(x.mean()/x.std()*len(x)**.5), win=float((x > 0).mean()), worst=float(x.min()), best=float(x.max()), sharpe=float(x.mean()/x.std()*52**.5), h1=float(x.iloc[:len(x)//2].mean()), h2=float(x.iloc[len(x)//2:].mean()), curve=[[str(a.date()), round(float(c), 4)] for a, c in (1+x).cumprod().items()],
                long=[[s.replace("USDT", ""), round(float(v*365**.5), 2)] for s, v in lv.head(k).items()], short=[[s.replace("USDT", ""), round(float(v*365**.5), 2)] for s, v in lv.tail(k).items()], wl=float(d.wl.iloc[-1]), wh=float(d.wh.iloc[-1]))
