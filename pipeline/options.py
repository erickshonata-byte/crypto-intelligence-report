"""Deribit option surface: expected move, skew, max pain, and probabilities implied by prices."""
import re, numpy as np, pandas as pd
from math import erf, log, sqrt
from lab import J
N = lambda x: .5*(1+erf(x/sqrt(2)))
def surface(now):
    d = pd.DataFrame(J("deribit_opts.json")["result"]); x = d.instrument_name.str.extract(r"BTC-(\d+\w+)-(\d+)-(\w)"); d["exp"] = pd.to_datetime(x[0], format="%d%b%y")+pd.Timedelta(hours=8); d["K"] = x[1].astype(float); d["cp"] = x[2]
    d["T"] = (d.exp-now).dt.total_seconds()/86400/365; d = d[d["T"] > 0]; out = []
    for e, g in d.groupby("exp"):
        F = g.underlying_price.median(); T = g["T"].iloc[0]; o = g[((g.cp == "C") & (g.K >= F)) | ((g.cp == "P") & (g.K < F))].sort_values("K"); o = o[o.mark_iv > 0]
        if len(o) < 5: continue
        iv = lambda k: float(np.interp(k, o.K, o.mark_iv))/100; atm = iv(F)
        dl = [N((log(F/k)+.5*(v/100)**2*T)/((v/100)*sqrt(T))) for k, v in zip(o.K, o.mark_iv)]
        c25 = float(np.interp(-.25, [-a for a in dl], o.mark_iv)); p25 = float(np.interp(-.75, [-a for a in dl], o.mark_iv))
        ks = np.sort(g.K.unique()); pain = [((np.maximum(k-g.K, 0)*(g.cp == "C")+np.maximum(g.K-k, 0)*(g.cp == "P"))*g.open_interest).sum() for k in ks]
        def above(k):  # digital from call-spread slope incl. skew
            h = k*.005; c = lambda q: F*N((log(F/q)+.5*iv(q)**2*T)/(iv(q)*sqrt(T)))-q*N((log(F/q)-.5*iv(q)**2*T)/(iv(q)*sqrt(T)))
            return float(np.clip((c(k-h)-c(k+h))/(2*h), 0, 1))
        out.append(dict(exp=str(e.date()), days=T*365, F=float(F), atm=atm*100, skew25=p25-c25, move=atm*sqrt(T), oi=float(g.open_interest.sum()), oi_usd=float(g.open_interest.sum()*F), pc=float(g[g.cp == "P"].open_interest.sum()/max(g[g.cp == "C"].open_interest.sum(), 1)), pain=float(ks[int(np.argmin(pain))]),
            p={int(k): above(k) for k in range(30000, 80001, 1000)}, strikes=[dict(K=float(k), c=float(g[(g.K == k) & (g.cp == "C")].open_interest.sum()), p=float(g[(g.K == k) & (g.cp == "P")].open_interest.sum())) for k in ks]))
    return out
if __name__ == "__main__":
    for r in surface(pd.Timestamp.now("UTC").tz_localize(None)): print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k not in ("p", "strikes")}, {k: round(r["p"][k], 2) for k in (41000, 45000, 51000, 55000, 60000)})
