"""LIT, PONS and MORPHO: price, revenue, supply, simulated ranges, and whether LIT's launch wallets have moved. Writes data/focus.json."""
import json, time, urllib.request
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from wallets import rpc, num, pad, ROOT
D = ROOT/"data"; LIT = "0x232ce3bd40fcd6f80f3d55a522d03f25df784ee2"
TOK = {"LIT": "lighter", "PONS": "pons", "MORPHO": "morpho"}
def get(u, tries=3):
    for i in range(tries):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read())
        except Exception:
            if i == tries-1: raise
            time.sleep(20 if "coingecko" in u else 3)
def market(s):
    c = np.array([float(x[4]) for x in get(f"https://fapi.binance.com/fapi/v1/klines?symbol={s}USDT&interval=1d&limit=200")]); S = c[-1]
    r = np.diff(np.log(c))[-120:]; w = .97**np.arange(len(r))[::-1]; r = r-r.mean(); v = np.sqrt((r**2*w).sum()/w.sum()); r = r/r.std()*v
    g = np.random.default_rng(1); st = g.integers(0, len(r)-3, (20000, 11)); p = np.cumsum(np.stack([r[st+i] for i in range(3)], 2).reshape(20000, -1), 1)
    q = lambda h: [float(x) for x in S*np.exp(np.quantile(p[:, h-1], (.1, .5, .9)))]
    return dict(px=float(S), d1=float(S/c[-2]-1), d30=float(S/c[-31]-1), d90=float(S/c[-91]-1) if len(c) > 91 else None, vol=float(v), q7=q(7), q30=q(30))
def fees(n):
    o = {}
    for k, t in (("fees", "dailyFees"), ("rev", "dailyRevenue"), ("hold", "dailyHoldersRevenue")):
        x = get(f"https://api.llama.fi/summary/fees/{n}?dataType={t}"); o[k+"30"], o[k+"7"] = x.get("total30d"), x.get("total7d")
        if k == "fees":
            m = [y[1] if not isinstance(y[1], dict) else 0 for y in x["totalDataChart"]]; o["peak30"] = float(max(np.convolve(m, np.ones(30), "valid"))) if len(m) >= 30 else None
    return o
def supply():
    o = {}
    for s, i in TOK.items():
        x = get(f"https://api.coingecko.com/api/v3/coins/{i}?localization=false&tickers=false&community_data=false&developer_data=false")["market_data"]; time.sleep(4)
        h = get(f"https://api.coingecko.com/api/v3/coins/{i}/market_chart?vs_currency=usd&days=365&interval=daily"); time.sleep(4)
        q = [a[1]/b[1] for a, b in zip(h["market_caps"], h["prices"]) if a[1] and b[1]]
        o[s] = dict(circ=x["circulating_supply"], total=x["total_supply"], g365=q[-1]/q[5]-1 if len(q) > 350 else None, g90=q[-1]/q[-91]-1 if len(q) > 91 else None)
    return o
def wallets():
    B = json.loads((D/"lit_wallets.json").read_text()); A = list(B["wallets"]); now = {}
    for i in range(0, len(A), 15): now.update({a: num(r)/1e18 for a, r in zip(A[i:i+15], rpc([("eth_call", [{"to": LIT, "data": "0x70a08231"+pad(a)[2:]}, "latest"]) for a in A[i:i+15]]))})
    g = [a for a in A if a not in (B["big"], B["source"])]
    return dict(base=B["at"], at=time.strftime("%Y-%m-%d", time.gmtime()), n=len(g), held0=sum(B["wallets"][a] for a in g), held=sum(now[a] for a in g), moved=sum(now[a] < B["wallets"][a]*.99 for a in g), big0=B["wallets"][B["big"]], big=now[B["big"]], source=B["source"], bigw=B["big"])
if __name__ == "__main__":
    with ThreadPoolExecutor(8) as ex:
        m = {s: ex.submit(market, s) for s in TOK}; f = {s: ex.submit(fees, i) for s, i in TOK.items()}; s = ex.submit(supply); w = ex.submit(wallets)
        t = {k: m[k].result() | f[k].result() | s.result()[k] for k in TOK}; o = dict(at=time.strftime("%Y-%m-%dT%H:%M UTC", time.gmtime()), tok=t, w=w.result())
    for x in t.values(): x["mcap"], x["fdv"] = x["px"]*x["circ"], x["px"]*x["total"]
    # burned PONS is already out of total supply; LIT and MORPHO count every token
    t["LIT"]["fdv"] = t["LIT"]["px"]*1e9; t["MORPHO"]["fdv"] = t["MORPHO"]["px"]*1e9
    (D/"focus.json").write_text(json.dumps(o)); print(json.dumps(o))
