"""What moves crypto, which tokens look cheap or strong, and whether those signals have worked. Writes data/alpha.json."""
import json, itertools, math, warnings, numpy as np, pandas as pd
from lab import J, RAW, ROOT, fred, yahoo, bgeo, panel
from fetch import VAL
warnings.filterwarnings("ignore")
L1 = {"ETH", "TRX", "SOL", "NEAR", "BNB", "AVAX"}
LEV = {"SOXL", "SOXS", "TQQQ", "SQQQ", "KORU", "MUU", "MSTU", "ANUU", "SNXX", "NVDL", "TSLL", "UVXY", "CSOPSKHYNIX2L", "CSOPSAMSUNG2L", "SKHYNIX2L", "MSTZ", "CONL", "NVDU", "SPXL", "UPRO", "SPXS", "INTW", "MRVU"}
def kl(f):
    k = pd.DataFrame(J(f)).iloc[:, :8].astype(float); i = pd.to_datetime(k[0], unit="ms"); return pd.Series(k[4].values, i), pd.Series(k[7].values, i)
def drivers():
    p = panel(); w = lambda s: s[~s.index.duplicated(keep="last")].sort_index().resample("W-FRI").last(); D = {}
    btc = np.log(w(p.px)).diff(); D["Tech stocks (Nasdaq 100)"] = np.log(w(yahoo("ndx"))).diff(); D["Stock market fear (VIX)"] = np.log(w(yahoo("vix"))).diff(); D["US dollar"] = np.log(w(yahoo("dxy"))).diff()
    D["Gold"] = np.log(w(yahoo("gold"))).diff(); D["10-year real yield"] = w(fred("DFII10")).diff(); D["Credit spreads"] = w(fred("BAMLH0A0HYM2")).diff(); D["Stablecoin supply"] = np.log(w(p.stable.dropna())).diff()
    e = bgeo("etf-flow-btc", "etfFlow"); D["Bitcoin ETF flows"] = e.resample("W-FRI").sum()
    d = pd.concat([btc.rename("y"), pd.DataFrame(D)], axis=1).loc["2024-01-19":].dropna(); nm = list(D); Z = (d-d.mean())/d.std(); y = Z.y.values; memo = {}
    def r2(c):
        if not c: return 0.
        if c not in memo: A = Z[list(c)].values; b = np.linalg.lstsq(A, y, rcond=None)[0]; memo[c] = 1-((y-A@b)**2).sum()/(y**2).sum()
        return memo[c]
    n = len(nm); sh = {}
    for f in nm:
        o = [x for x in nm if x != f]; sh[f] = sum(math.factorial(k)*math.factorial(n-k-1)/math.factorial(n)*(r2(tuple(x for x in nm if x in s or x == f))-r2(tuple(x for x in nm if x in s))) for k in range(n) for s in map(set, itertools.combinations(o, k)))
    nxt = Z.y.shift(-1); N = len(d); out = [dict(name=f, corr=float(Z[f].corr(Z.y)), share=float(sh[f]), lead=float(Z[f].corr(nxt)), leadt=float(Z[f].corr(nxt)*((N-3)/(1-Z[f].corr(nxt)**2))**.5)) for f in nm]
    alts = []; b = np.log(kl("k_BTCUSDT.json")[0]).diff()
    for s in J("universe.json"):
        if s != "BTCUSDT" and (RAW/f"k_{s}.json").exists():
            q = pd.concat([np.log(kl(f"k_{s}.json")[0]).diff(), b], axis=1).dropna().tail(180)
            if len(q) > 100: alts.append((s.replace("USDT", ""), float(q.corr().iloc[0, 1]**2)))
    return dict(rows=sorted(out, key=lambda x: -x["share"]), r2=float(r2(tuple(nm))), weeks=N, alt=float(np.median([a[1] for a in alts])), altn=len(alts), eth=dict(alts).get("ETH"), coins=sorted(alts, key=lambda x: -x[1]))
def series():
    P, R = {}, {}
    for k in VAL:
        if (RAW/f"vk_{k}.json").exists(): P[k] = kl(f"vk_{k}.json")[0]
        try: c = J(f"rev_{k}.json")["totalDataChart"]; R[k] = pd.Series([float(x[1] or 0) for x in c], pd.to_datetime([x[0] for x in c], unit="s").normalize()).groupby(level=0).last()
        except Exception: pass
    return pd.DataFrame(P).sort_index(), pd.DataFrame(R).sort_index()
def test(P, R, cg):
    """Weekly cross-sectional rank correlation with the next 30 days' return. Revenue is lagged 2 days. Supply is today's, a known weakness."""
    c = [k for k in P if k in R and k not in L1]; lp = np.log(P[c]); r30 = R[c].rolling(30, min_periods=25).sum().shift(2).reindex(P.index).ffill(limit=4); r30 = r30.where(r30 > 1e5); lr = np.log(r30)
    sup = pd.Series({k: np.log(cg[k]["market_cap"]/cg[k]["current_price"]) for k in c if cg.get(k)}); ps = lr-lp-sup
    S = {"Cheap on revenue": ps, "Cheap against its own past year": -((lp-lr)-(lp-lr).rolling(365, min_periods=200).mean())/(lp-lr).rolling(365, min_periods=200).std(), "Revenue growing (30 days)": lr-lr.shift(30), "Price strength (90 days)": lp.diff(90), "Price strength (30 days)": lp.diff(30)}
    S["Growing and strong together"] = S["Revenue growing (30 days)"].rank(axis=1, pct=True)+S["Price strength (90 days)"].rank(axis=1, pct=True); out = []
    y = lp.shift(-30)-lp
    for n, x in S.items():
        v, sp = [], []
        for t in P.index[:-30:7]:
            d = pd.concat([x.loc[t], y.loc[t]], axis=1).dropna()
            if len(d) >= 9: v.append(d.rank().corr().iloc[0, 1]); q = d.iloc[:, 0].rank(pct=True); sp.append(np.expm1(d[q > 2/3].iloc[:, 1]).mean()-np.expm1(d[q <= 1/3].iloc[:, 1]).mean())
        v = np.array(v); sp = np.array(sp); h = len(v)//2; out.append(dict(name=n, ic=float(v.mean()), t=float(v.mean()/v.std(ddof=1)*(len(v)*7/30)**.5), weeks=len(v), spread=float(sp.mean()), h1=float(v[:h].mean()), h2=float(v[h:].mean())))
    return out
def value():
    cgl = {x["id"]: x for f in ("cg_markets.json", "cg_alpha.json") for x in J(f)}; cg = {k: cgl.get(v[0]) for k, v in VAL.items()}; A = {}
    ll = {}
    for x in J("llama_protocols.json"):
        if x.get("gecko_id") and x.get("mcap"): ll[x["gecko_id"]] = max(ll.get(x["gecko_id"], 0), x["mcap"])
    del x
    for f, key in (("llama_rev.json", "r"), ("llama_holders.json", "h")):
        for x in J(f)["protocols"]:
            a = A.setdefault(x.get("parentProtocol") or x["slug"], {"r": [0, 0, 0], "h": [0, 0, 0]})
            for i, c in enumerate(("total30d", "total60dto30d", "total1y")): a[key][i] += x.get(c) or 0
    P, R = series(); lb = np.log(kl("k_BTCUSDT.json")[0]); rows = []; rep = json.loads((ROOT/"data/report.json").read_text()); rng = np.random.default_rng(7)
    b90 = rep["horizon"]["90"]["q"]
    for k, v in VAL.items():
        m, a = cg[k], A.get(v[1])
        if not m or not a or a["r"][0] < 2.5e5 or not m["market_cap"]: continue
        mc = m["market_cap"]; o = ll.get(v[0]); warn = bool(o and max(mc, o)/min(mc, o) > 1.4); mc = max(mc, o or 0) if warn else mc; fd = max(m["fully_diluted_valuation"] or mc, mc); r, h = a["r"], a["h"]; base = min(r[0]*12.17, r[2]) if r[2] else r[0]*12.17; hb = min(h[0]*12.17, h[2]) if h[2] else h[0]*12.17; warn = warn or fd/mc > 10
        d = dict(sym=k, l1=k in L1, px=m["current_price"], mcap=mc, fdv=fd, dil=fd/mc, rev=r[0]*12.17, rev1y=r[2], base=base, hold30=h[0], ps=mc/base, psf=fd/base, hy=hb/mc, hyf=hb/fd, share=min(h[0]/r[0], 1), g=r[0]/r[1]-1 if r[1] else None, gy=r[0]*12.17/r[2]-1 if r[2] else None, warn=warn)
        if k in P:
            lp = np.log(P[k].dropna()); g = lambda n: float(np.expm1(lp.iloc[-1]-lp.iloc[-1-n])) if len(lp) > n else None; q = pd.concat([lp.diff(), lb.diff()], axis=1).dropna().tail(120); be = q.cov().iloc[0, 1]/q.iloc[:, 1].var(); res = q.iloc[:, 0]-be*q.iloc[:, 1]
            d.update(r30=g(30), r90=g(90), rb90=(g(90) or 0)-float(np.expm1(lb.iloc[-1]-lb.iloc[-91])), beta=float(be), vol=float(q.iloc[:, 0].std()*365**.5), vol30=float(kl(f"vk_{k}.json")[1].tail(31).iloc[:-1].mean()), high=float(P[k].iloc[-1]/P[k].tail(365).max()-1))
            if True:
                lo, md, hi = (math.log(b90[x]/rep["spot"]) for x in (1, 3, 5)); z = rng.standard_normal(40000); bt = md+np.where(z < 0, z*(md-lo)/1.2816, z*(hi-md)/1.2816); x = be*bt+rng.standard_t(4, 40000)/2**.5*res.std()*90**.5; d["sc"] = [float(m["current_price"]*np.exp(np.quantile(x, u))) for u in (.1, .5, .9)]
        rows.append(d)
    app = pd.DataFrame([r for r in rows if not r["l1"]]).set_index("sym"); rk = lambda s, up=True: (s if up else -s).astype(float).rank(pct=True).fillna(.3)
    parts = pd.DataFrame({"Cheapness": rk(app.psf, False), "Paid to holders": rk(app.hyf), "Revenue growth": .5*rk(app.g)+.5*rk(app.gy), "Low dilution": rk(app.dil, False), "Strength vs Bitcoin": rk(app.rb90), "Liquidity": rk(app.vol30)})
    W = dict(zip(parts, (.35, .25, .1, .15, .05, .1))); sc = (parts*pd.Series(W)).sum(axis=1)
    for r in rows:
        if r["sym"] in sc: r["score"] = float(sc[r["sym"]]*100); r["parts"] = {k: round(float(x)*100) for k, x in parts.loc[r["sym"]].items()}
    # how stable is the order if the weights are wrong?
    top = np.zeros(len(parts)); 
    for _ in range(4000): s = parts.values@rng.dirichlet(np.ones(6)); top[np.argsort(-s)[:5]] += 1
    for k, x in zip(parts.index, top/4000): next(r for r in rows if r["sym"] == k)["top5"] = float(x)
    return dict(rows=sorted(rows, key=lambda r: -(r.get("score") or -1)), weights=W, test=test(P, R, cg))
def tradfi():
    q = kl("tk_QQQUSDT.json")[0]; rows = []; C = {}
    for t in J("tradfi.json"):
        s = t["s"]; b = s[:-4]
        try: c, v = kl(f"tk_{s}.json"); f = pd.DataFrame(J(f"tf_{s}.json"))
        except Exception: continue
        if len(c) < 35: continue
        if b not in LEV and "EQUITY" in t["type"]: C[b] = c
        jump = c.pct_change().tail(95).abs(); bad = jump > .6  # share split or a broken print
        if bad.tail(35).any(): continue
        ft = pd.to_datetime(f.fundingTime.astype(float), unit="ms"); fr = f.fundingRate.astype(float); days = (ft.iloc[-1]-ft.iloc[0]).total_seconds()/86400; g = lambda n: float(c.iloc[-1]/c.iloc[-1-n]-1) if len(c) > n else None; qq = lambda n: float(q.iloc[-1]/q.iloc[-1-n]-1)
        rows.append(dict(sym=b, type=t["type"], lev=b in LEV, px=float(c.iloc[-1]), r7=g(7), r30=g(30), r90=g(90), x30=g(30)-qq(30), x90=g(90)-qq(90) if g(90) is not None else None, vs50=float(c.iloc[-1]/c.tail(50).mean()-1), vol=float(np.log(c).diff().tail(60).std()*365**.5), fund=float(fr.iloc[1:].sum()/days*365) if days else None, volume=float(v.tail(15).iloc[:-1].mean()), days=len(c)))
    lc = np.log(pd.DataFrame(C).sort_index()); out = []
    for n, k in (("30-day strength", 30), ("7-day strength", 7)):
        for h in (7, 30):
            v = []
            for t in lc.index[k:-h:7]:
                d = pd.concat([(lc.diff(k)).loc[t], (lc.shift(-h)-lc).loc[t]], axis=1).dropna()
                if len(d) >= 8: v.append(d.rank().corr().iloc[0, 1])
            v = np.array(v); out.append(dict(name=n, h=h, ic=float(v.mean()), t=float(v.mean()/v.std(ddof=1)*(len(v)*7/h)**.5), weeks=len(v)))
    st = [x for x in J("cg_stock.json") if x.get("market_cap")]; xau = kl("tk_XAUUSDT.json")[0].iloc[-1]; g = {x["id"]: x for x in J("cg_alpha.json")}
    rwa = [x for x in J("cg_rwa.json") if x.get("market_cap")]
    return dict(rows=rows, test=out, stocks=sum(x["market_cap"] for x in st), nst=len(st), topst=[[x["name"], x["symbol"].upper(), x["market_cap"], x["total_volume"]] for x in st[:10]], gold=[[g[i]["symbol"].upper(), g[i]["current_price"], g[i]["market_cap"], g[i]["current_price"]/float(xau)-1] for i in ("pax-gold", "tether-gold") if i in g])
def main():
    o = dict(drivers=drivers(), value=value(), tradfi=tradfi()); (ROOT/"data/alpha.json").write_text(json.dumps(o)); return o
if __name__ == "__main__":
    import sys
    o = json.loads((ROOT/"data/alpha.json").read_text()) if "-p" in sys.argv else main()
    d = o["drivers"]; print("R2", round(d["r2"], 2), d["weeks"], "alt R2", round(d["alt"], 2), "ETH", d["eth"]); print(pd.DataFrame(d["rows"]).round(3).to_string())
    print(pd.DataFrame(o["value"]["test"]).round(3).to_string()); x = pd.DataFrame(o["value"]["rows"]); x["mcap"] /= 1e6; x["rev"] /= 1e6; x["vol30"] /= 1e6; print(x.drop(columns=["parts", "beat", "rev1y", "l1", "fdv"], errors="ignore").round(2).to_string())
    print(pd.DataFrame(o["tradfi"]["test"]).round(3).to_string()); t = pd.DataFrame(o["tradfi"]["rows"]); t["volume"] /= 1e6; print(t[~t.lev].sort_values("x90", ascending=False).round(2).to_string()); print(o["tradfi"]["gold"], o["tradfi"]["stocks"], o["tradfi"]["topst"][:4])
