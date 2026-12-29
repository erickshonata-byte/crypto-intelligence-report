"""Score every forecast and trade idea that was published. Editions are read from the git history, so only published ones count and none can be changed later."""
import json, subprocess
import numpy as np, pandas as pd
from pathlib import Path
from fetch import get
ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT/"data"/"track.json"; CG = "https://api.coingecko.com/api/v3/coins/"
# levels printed in editions made before the levels were saved with the odds
OLD = {"btc_break": ("long", 51600, 48600, [56000, 58100], "close"), "btc_fade": ("short", 51000, 52900, [46600, 44000], "limit"), "btc_low": ("long", 42500, 39800, [48700, 51000], "limit"), "hype": ("long", 66, 60.4, [76, 84], "limit")}
WAIT, HOLD, COST = 7, 21, .001  # days to trigger, days to hold, round-trip cost
T = lambda s: pd.Timestamp(s.replace(" UTC", ""))
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf8")

def editions(done):
    for ln in git("log", "--reverse", "--format=%H %cI", "--", "data/report.json").splitlines():
        h, at = ln.split()
        if h[:7] in done: continue
        r = json.loads(git("show", h+":data/report.json")); q = {str(i+1): x for i, x in enumerate(r["week"]["q"])}
        q |= {str(d["h"]): d["q"] for d in r.get("dots", []) if d["h"] > 7} or {k: v["q"] for k, v in r["horizon"].items() if int(k) > 7}
        ideas = {k: dict(zip(("side", "entry", "stop", "tgts", "trig"), [v[x] for x in ("side", "entry", "stop", "tgts", "trig")] if "side" in v else OLD[k])) | dict(p=v["p_entry"], w=v["p_tgt"], ev=v["ev"]) for k, v in r["trades_math"].items()}
        yield dict(id=h[:7], made=r["generated"], published=pd.Timestamp(at).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M UTC"), spot=r["spot"], q=q, ideas=ideas)

def prices(coin):
    h = pd.Series({pd.Timestamp(t, unit="ms"): p for t, p in json.loads(get(f"{CG}{coin}/market_chart?vs_currency=usd&days=89"))["prices"]}).sort_index()
    o = pd.DataFrame(json.loads(get(f"{CG}{coin}/ohlc?vs_currency=usd&days=30")), columns=["t", "o", "h", "l", "c"]); o.index = pd.to_datetime(o.t, unit="ms")  # stamped at the candle's end
    return h, o

def at(h, t):
    """Price nearest to t, only once t has passed and only if a reading exists within 90 minutes."""
    if t > h.index[-1]: return None
    i = h.index.get_indexer([t], method="nearest")[0]; return float(h.iloc[i]) if abs(h.index[i]-t) <= pd.Timedelta(minutes=90) else None

def walk(x, h, o):
    """Replay one idea on hourly prices and 4-hour highs and lows. If stop and target fall in one candle the stop counts."""
    s = 1 if x["side"] == "long" else -1; t0 = T(x["published"]); end = t0+pd.Timedelta(days=WAIT)
    bars = [(t, p, p, p) for t, p in h[h.index > t0].items()]+[(t, r.h, r.l, r.c) for t, r in o[o.index-pd.Timedelta(hours=4) >= t0].iterrows()]; bars.sort(key=lambda b: b[0])
    fill = ft = None
    if x["trig"] == "close":
        for d in pd.date_range(t0.ceil("D"), min(end, h.index[-1]), freq="D"):
            c = at(h, d)
            if c and (c-x["entry"])*s > 0: fill, ft = c, d; break
    else:
        up = x["entry"] > x["spot"]
        for t, hi, lo, c in bars:
            if t > end: break
            if (hi >= x["entry"]) if up else (lo <= x["entry"]): fill, ft = x["entry"], t; break
    if fill is None: return dict(state="waiting" if h.index[-1] < end else "not triggered", until=str(end.date()))
    risk = abs(fill-x["stop"]); R = lambda p: round(((p-fill)*s-COST*fill)/risk, 2); out = dict(fill=round(fill, 2), filled=str(ft)[:16])
    for t, hi, lo, c in bars:
        if t < ft: continue
        if t > ft+pd.Timedelta(days=HOLD): return out | dict(state="time up", closed=str(t)[:16], r=R(c))
        if (lo <= x["stop"]) if s > 0 else (hi >= x["stop"]): return out | dict(state="stopped", closed=str(t)[:16], r=R(x["stop"]))
        if t > ft and ((hi >= x["tgts"][0]) if s > 0 else (lo <= x["tgts"][0])): return out | dict(state="target hit", closed=str(t)[:16], r=R(x["tgts"][0]))
    return out | dict(state="open", r=R(float(h.iloc[-1])))

def main():
    old = json.loads(OUT.read_text(encoding="utf8")) if OUT.exists() else {"editions": []}
    E = old["editions"]+list(editions({e["id"] for e in old["editions"]})); E.sort(key=lambda e: T(e["published"]))
    P = {"btc": prices("bitcoin"), "hype": prices("hyperliquid")}; h = P["btc"][0]; now = h.index[-1]
    seen = set()
    for e in E:
        d = e["made"][:10]; e["counts"] = d not in seen; seen.add(d); e.setdefault("res", {})  # the first edition of each day counts
        for k, q in e["q"].items():
            if k in e["res"]: continue
            p = at(h, T(e["made"])+pd.Timedelta(days=int(k)))
            if p: e["res"][k] = dict(px=round(p), in80=bool(q[1] <= p <= q[5]), in50=bool(q[2] <= p <= q[4]), miss=round(abs(q[3]/p-1), 4), flat=round(abs(e["spot"]/p-1), 4))
    I = [x for x in old.get("ideas", []) if x["state"] not in ("waiting", "open")]  # finished ideas are never rescored
    for e in E:
        for k, v in e["ideas"].items():
            lv = {a: v[a] for a in ("side", "entry", "stop", "tgts", "trig")}; prev = [x for x in I if x["k"] == k and all(x[a] == lv[a] for a in lv)]
            if any(T(e["published"]) <= T(x["ends"]) for x in prev): continue  # the same idea repeated while still live is one idea
            x = dict(k=k, made=e["made"], published=e["published"], spot=e["spot"] if k != "hype" else at(P["hype"][0], T(e["published"])), p=v["p"], w=max(v["w"].values()), **lv); x |= walk(x, *P["hype" if k == "hype" else "btc"])
            fin = x.get("closed") or (x["until"] if x["state"] == "not triggered" else None); x["ends"] = fin or "2100-01-01"; I.append(x)
    I.sort(key=lambda x: T(x["published"])); C = [(int(k), r) for e in E if e["counts"] for k, r in e["res"].items()]
    def score(rows): n = len(rows); return dict(n=n, in80=sum(r["in80"] for r in rows), in50=sum(r["in50"] for r in rows), miss=round(float(np.median([r["miss"] for r in rows])), 4), flat=round(float(np.median([r["flat"] for r in rows])), 4)) if n else dict(n=0)
    S = {str(k): score([r for a, r in C if a == k]) for k in sorted({int(k) for e in E if e["counts"] for k in e["q"]})}
    nxt = sorted((str((T(e["made"])+pd.Timedelta(days=int(k))))[:16], int(k)) for e in E if e["counts"] for k in e["q"] if k not in e["res"])
    px = h[h.index >= T(E[0]["made"])-pd.Timedelta(hours=12)]
    OUT.write_text(json.dumps(dict(asof=now.strftime("%Y-%m-%dT%H:%M UTC"), editions=E, ideas=I, by_h=S, all=score([r for _, r in C]), next=nxt[:3], px=[[str(t)[:16], round(p)] for t, p in px.iloc[::max(1, len(px)//300)].items()]), indent=1), encoding="utf8")
    print("track.json written,", len(E), "editions,", sum(e["counts"] for e in E), "counted,", len(C), "ranges scored,", [(x["k"], x["state"], x.get("r")) for x in I])
if __name__ == "__main__": main()
