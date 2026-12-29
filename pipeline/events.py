"""Event study: how Bitcoin moved around Fed decisions, US inflation and jobs reports, and how tokens moved around team and investor unlocks."""
import html, json, re, sys, time
import numpy as np, pandas as pd
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fetch import get, RAW
ROOT = Path(__file__).resolve().parent.parent; START = "2018-01-01"; N = 4000; RNG = np.random.default_rng(7); D = pd.Timedelta(days=1)
# tokens with an unlock schedule on DefiLlama and a daily price history in data/raw
TOK = {"HYPE": "hyperliquid", "PUMP": "pump", "ENA": "ethena", "ETHFI": "ether.fi", "JTO": "jito", "JUP": "jupiter", "ARB": "arbitrum-foundation", "STRK": "starknet-bridge", "SUI": "sui-foundation", "MOVE": "movement", "ME": "magic-eden", "INIT": "initia", "ONDO": "ondo-finance", "TRUMP": "official-trump", "BABY": "babylon-protocol", "BIGTIME": "big-time", "WLD": "worldcoin", "AVAX": "avalanche", "DYDX": "dydx", "MORPHO": "morpho", "COW": "cowswap", "PENDLE": "pendle"}
FED = "https://www.federalreserve.gov/monetarypolicy/"; yr = pd.Timestamp.now().year
FEEDS = {"ev_fomc.html": FED+"fomccalendars.htm", **{f"ev_fomc{y}.html": f"{FED}fomchistorical{y}.htm" for y in range(2018, 2021)},
         **{f"ev_v_{s}.html": f"https://alfred.stlouisfed.org/series/downloaddata?seid={s}" for s in ("CPIAUCSL", "UNRATE")}, "ev_cpi.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCNS",
         **{f"ev_cal{r}_{y}.html": f"https://fred.stlouisfed.org/releases/calendar?rid={r}&y={y}&vs={y}-01-01&ve={y}-12-31" for r in (10, 50) for y in (yr, yr+1)},
         **{f"ev_u_{k}.json": f"https://defillama-datasets.llama.fi/emissions/{v}" for k, v in TOK.items()}}

def download():
    st = json.loads((ROOT/"data/status.json").read_text())
    def one(n, u):
        try: b = get(u); (RAW/n).write_bytes(b); return n, dict(ok=True, bytes=len(b), url=u)
        except Exception as e: return n, dict(ok=False, error=str(e)[:120], url=u, stale_copy=(RAW/n).exists())
    with ThreadPoolExecutor(6) as ex: res = dict(ex.map(lambda x: one(*x), FEEDS.items()))
    st["feeds"].update(res); (ROOT/"data/status.json").write_text(json.dumps(st, indent=1)); print("events:", sum(v["ok"] for v in res.values()), "of", len(res), "feeds", [k for k, v in res.items() if not v["ok"]])

txt = lambda n: (RAW/n).read_text(encoding="utf8", errors="ignore")
def fomc():
    """Scheduled decisions end on a Wednesday, or a Thursday around elections; emergency moves are left out because nobody could plan for them. 27 August 2020 was a strategy statement, not a meeting."""
    d = {x for n in FEEDS if n.startswith("ev_fomc") for x in re.findall(r"monetary(\d{8})a", txt(n))}-{"20200827"}; d = pd.DatetimeIndex(sorted(pd.Timestamp(x) for x in d))
    r = pd.read_csv(RAW/"fred_DFEDTARU.csv", index_col=0, parse_dates=True).iloc[:, 0].dropna(); O = []
    for t in d[(d >= START) & d.weekday.isin([2, 3])]:
        a = r.asof(t+2*D)-r.asof(t-D); O.append((t, "hike" if a > .01 else "cut" if a < -.01 else "hold"))
    return O
def vint(s): v = pd.DatetimeIndex(sorted(set(re.findall(r'<option[^>]*value="(\d{4}-\d\d-\d\d)"', txt(f"ev_v_{s}.html"))))); return v[v >= START]
def cpi():
    c = pd.read_csv(RAW/"ev_cpi.csv", index_col=0, parse_dates=True).iloc[:, 0]; c = pd.to_numeric(c, errors="coerce"); y = (c/c.shift(12, freq="MS").reindex(c.index)-1).mul(100).round(1); O = []; last = None
    for t in vint("CPIAUCSL"):
        m = t.to_period("M").to_timestamp()-pd.DateOffset(months=1)
        if t.day < 9 or m == last or m not in y.index or pd.isna(y[m]): 
            if not (m in y.index and pd.isna(y.get(m)) and t.day >= 9): continue
        last = m; p = y.loc[:m-D].dropna(); a = y.get(m); O.append((t, "?" if pd.isna(a) else "up" if a > p.iloc[-1] else "down" if a < p.iloc[-1] else "same"))
    return O
def jobs():
    O = []; last = None
    for t in vint("UNRATE"):
        k = t.to_period("M")
        if k != last: O.append((t, "")); last = k
    return O

def btc():
    d = pd.DataFrame(json.loads(txt("cm_btc.json"))); return pd.Series(pd.to_numeric(d.PriceUSD, errors="coerce").values, pd.to_datetime(d.time).dt.tz_localize(None).dt.normalize()).dropna()

class Study:
    """Close to close in UTC. Day 0 is the event day, so its move includes the hours before the news."""
    def __init__(s, px):
        s.lp = np.log(px.asfreq("D").ffill()); s.ix = s.lp.index; r = s.lp.diff(); s.r = r.values; s.size = (r.abs()/r.abs().rolling(30).mean().shift(1)).values; s.v = s.lp.values; s.first = s.ix.get_loc(pd.Timestamp(START))
    def fwd(s, i, h): i = np.asarray(i); j = i+h; o = np.full(i.shape, np.nan); k = j < len(s.v); o[k] = s.v[j[k]]-s.v[i[k]]; return o
    def pool(s, i):  # ordinary days to compare with: same weekday, within half a year of the real event
        c = np.arange(i-182, i+183, 7); return c[(c >= s.first) & (c < len(s.v)) & (c != i)]
    def run(s, dates):
        I = np.array([s.ix.get_loc(t) for t in dates if t in s.ix]); P = [s.pool(i) for i in I]; B = np.stack([RNG.choice(p, N) for p in P], 1); out = dict(n=len(I))
        def cmp(f, key):
            a = np.nanmedian(f(I)); b = np.nanmedian(f(B), axis=1); m = np.nanmedian(b); out[key] = dict(v=float(a), usual=float(m), p=float((np.sum(np.abs(b-m) >= abs(a-m)-1e-12)+1)/(N+1)))
        cmp(lambda i: s.size[i], "size"); cmp(lambda i: np.expm1(s.r[i]), "day"); cmp(lambda i: np.expm1(s.fwd(i, 7)), "d7"); cmp(lambda i: np.expm1(s.fwd(i, 30)), "d30")
        x = np.expm1(s.fwd(I, 7)); x = x[~np.isnan(x)]; out["up7"] = float((x > 0).mean()); out["n7"] = len(x); K = range(-7, 15); base = lambda i, k: np.expm1(s.fwd(i+k, 0)*0+s.v[np.minimum(i+k, len(s.v)-1)]-s.v[i-1]+np.where(i+k < len(s.v), 0, np.nan))
        out["path"] = [[k, float(np.nanmedian(base(I, k))), *map(float, np.nanquantile(np.nanmedian(base(B, k), axis=1), [.1, .9]))] for k in K]
        return out

def tok_px(k, live=[]):
    f = next((RAW/n for n in (f"vk_{k}.json", f"k_{k}USDT.json") if (RAW/n).exists()), None)
    if not f: return None
    a = json.loads(f.read_bytes()); return pd.Series([float(x[4]) for x in a], pd.to_datetime([x[0] for x in a], unit="ms")).iloc[:-1]
def unlocks(bp):
    """Team and investor tokens released in one step worth at least 1% of everything unlocked so far. Move is measured against Bitcoin and against the token's own ordinary days."""
    E = []; NXT = []; now = bp.index[-1]
    for k in TOK:
        try: j = json.loads(txt(f"ev_u_{k}.json"))
        except Exception: continue
        ins = {x for c in ("insiders", "privateSale") for x in j.get("categories", {}).get(c, [])}; tot = own = None
        for s in j["documentedData"]["data"]:
            v = pd.Series([x["unlocked"] for x in s["data"]], pd.to_datetime([x["timestamp"] for x in s["data"]], unit="s").normalize(), dtype=float); v = v[~v.index.duplicated(keep="last")]; tot = v if tot is None else tot.add(v, fill_value=0)
            if s["label"] in ins: own = v if own is None else own.add(v, fill_value=0)
        if own is None: continue
        st = own.diff().fillna(0); sh = st/tot.shift(1); q = st.rolling(30, min_periods=5).median().shift(1).fillna(0); big = sh[(sh >= .01) & (st > 3*q)]
        NXT += [dict(sym=k, date=str(t.date()), share=float(x), tokens=float(st[t])) for t, x in big.items() if now < t <= now+45*D]
        p = tok_px(k)
        if p is None: continue
        a = (np.log(p)-np.log(bp.reindex(p.index))).dropna(); last = None
        for t, x in big.items():
            if t-7*D < a.index[0]+30*D or t+7*D > a.index[-1] or (last is not None and (t-last).days < 14): continue
            last = t; E.append((k, t, x, a))
    if len(E) < 8: return dict(n=len(E), next=NXT)
    def meas(a, i, k): return a.values[i+k]-a.values[i-1]
    win = {"before": (-8, -1), "after": (-1, 7)}; O = dict(n=len(E), tokens=sorted({e[0] for e in E}), first=str(min(e[1] for e in E).date()), last=str(max(e[1] for e in E).date()), share=float(np.median([e[2] for e in E])), next=sorted(NXT, key=lambda x: x["date"]))
    pos = [(a, a.index.get_loc(t)) for _, t, _, a in E]; al = [RNG.integers(38, len(a)-8, N) for a, _ in pos]
    for n, (x, y) in win.items():
        v = np.array([a.values[i+y]-a.values[i+x] for a, i in pos]); b = np.median(np.stack([a.values[r+y]-a.values[r+x] for (a, _), r in zip(pos, al)], 1), 1); m = np.median(b)
        O[n] = dict(v=float(np.expm1(np.median(v))), usual=float(np.expm1(m)), down=float((v < 0).mean()), p=float((np.sum(np.abs(b-m) >= abs(np.median(v)-m)-1e-12)+1)/(N+1)))
    O["path"] = [[k, float(np.expm1(np.median([meas(a, i, k) for a, i in pos]))), *map(float, np.expm1(np.quantile(np.median(np.stack([a.values[r+k]-a.values[r-1] for (a, _), r in zip(pos, al)], 1), 1), [.1, .9])))] for k in range(-7, 8)]
    by = {}
    for (k, t, x, a), (_, i) in zip(E, pos): by.setdefault(k, []).append(a.values[i+7]-a.values[i-1])
    O["by"] = [dict(sym=k, n=len(v), v=float(np.expm1(np.median(v)))) for k, v in sorted(by.items(), key=lambda z: np.median(z[1]))]
    return O

# 2027 dates from the BLS release schedule (bls.gov/schedule/2027), used until FRED lists them
BLS = [("2027-01-08", "Jobs report"), ("2027-01-13", "Inflation report (CPI)"), ("2027-02-05", "Jobs report"), ("2027-02-11", "Inflation report (CPI)"), ("2027-03-05", "Jobs report"), ("2027-03-10", "Inflation report (CPI)")]
def coming(now):
    c = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt("ev_fomc.html")))); O = []; mon = "January February March April May June July August September October November December".split()
    for y in (yr, yr+1):
        s = c.split(f"{y} FOMC Meetings")[1] if f"{y} FOMC Meetings" in c else ""
        for m, d in re.findall(r"("+"|".join(mon)+r")(?:/\w+)? \d+-(\d+)(?!, \d{4})\b", s.split("FOMC Meetings")[0].split("Note:")[0][:6000]): O.append((pd.Timestamp(y, mon.index(m)+1, int(d)), "Fed decision"))
        for r, n in ((10, "Inflation report (CPI)"), (50, "Jobs report")):
            q = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt(f"ev_cal{r}_{y}.html")))); O += [(pd.Timestamp(x), n) for x in re.findall(r"(?:Mon|Tues|Wednes|Thurs|Fri)day (\w+ \d+, \d{4})", q)]
    have = {(t.year, n) for t, n in O}; O += [(pd.Timestamp(d), n) for d, n in BLS if (int(d[:4]), n) not in have]
    return [dict(date=str(t.date()), what=n) for t, n in sorted(set(O)) if now < t <= now+75*D]

def main():
    if "--offline" not in sys.argv: download()
    p = btc(); S = Study(p); F, C, J = fomc(), cpi(), jobs(); g = lambda L, *k: [t for t, a in L if not k or a in k]; now = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    G = [("fed", "Fed decisions", g(F)), ("hike", "Rate raised", g(F, "hike")), ("cut", "Rate cut", g(F, "cut")), ("hold", "No change", g(F, "hold")), ("cpi", "Inflation reports", g(C)), ("up", "Inflation rose", g(C, "up")), ("down", "Inflation fell", g(C, "down")), ("jobs", "Jobs reports", g(J))]
    O = dict(asof=str(p.index[-1].date()), start=START, groups=[dict(id=i, name=n, **S.run(d)) for i, n, d in G], late=[dict(id=i, name=n, **{k: v for k, v in S.run([t for t in d if t >= pd.Timestamp("2022-01-01")]).items() if k != "path"}) for i, n, d in G if i in ("fed", "cpi", "jobs")], unlock=unlocks(p), next=coming(now))
    O["last"] = [dict(date=str(t.date()), act=a, day=float(np.expm1(S.r[S.ix.get_loc(t)])), d7=(lambda v: None if np.isnan(v) else float(np.expm1(v)))(S.fwd([S.ix.get_loc(t)], 7)[0])) for t, a in F[-8:] if t in S.ix]
    (ROOT/"data/events.json").write_text(json.dumps(O, indent=1)); print("events.json written", [(x["id"], x["n"]) for x in O["groups"]], "unlocks", O["unlock"]["n"], "next", len(O["next"])); return F, C, J, O
if __name__ == "__main__": main()
