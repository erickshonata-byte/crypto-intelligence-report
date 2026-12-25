"""Track market-maker wallets on Ethereum from a free public node. Labels come from open copies of Etherscan's tags, not from Arkham."""
import json, sys, time, urllib.request, collections, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT = Path(__file__).resolve().parent.parent
NODE = "https://ethereum-rpc.publicnode.com"  # balances
LOGS = "https://rpc.mevblocker.io"  # transfers; the first node only serves recent blocks
LOG = "-v" in sys.argv
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TOK = {"USDT": "0xdAC17F958D2ee523a2206206994597C13D831ec7", "USDC": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "WETH": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "WBTC": "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599",
 "cbBTC": "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "USDe": "0x4c9EDD5852cd905f086C759E8383e09bff1E68B3", "stETH": "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84", "wstETH": "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0",
 "LINK": "0x514910771AF9Ca656af840dff83E8264EcF986CA", "AAVE": "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9", "UNI": "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984", "ENA": "0x57e114B691Db790C35207b2e685D4A43181e6061", "ONDO": "0xfAbA6f8e4a5E8Ab82F62fe7C39859FA577269BE3",
 "PEPE": "0x6982508145454Ce325dDbE47a25d4ec3d2311933", "SKY": "0x56072C95FAA701256059aa122697B133aDEd9279", "LDO": "0x5A98FcBEA516Cf06857215779Fd812CA3beF1B32", "PENDLE": "0x808507121B80c02388fAd14726482e061B8da827", "XAUt": "0x68749665FF8D2d112Fa859AA293F07A622782F38", "PAXG": "0x45804880De22913dAFE09f4980848ECE6EcbAf78", "MORPHO": "0x58D97B57BB95320F9a05dC918Aef65434969c2B2"}
CG = {"WETH": "ethereum", "stETH": "ethereum", "wstETH": "wrapped-steth", "WBTC": "bitcoin", "cbBTC": "bitcoin", "LINK": "chainlink", "AAVE": "aave", "UNI": "uniswap", "ENA": "ethena", "ONDO": "ondo-finance", "PEPE": "pepe", "SKY": "sky", "LDO": "lido-dao", "PENDLE": "pendle", "XAUt": "tether-gold", "PAXG": "pax-gold", "MORPHO": "morpho"}
# Not in the label lists. It exchanged 200+ transfers in both directions with a labelled Wintermute wallet in a sample of 2024-26 blocks.
UNCONFIRMED = {"0x51c72848c68a965f66fa7a88855f9f7784502a7f": "Wintermute, likely wallet"}
FIRMS = ("Wintermute", "Jump Trading", "Galaxy Digital", "Cumberland", "DWF Labs", "FalconX", "Amber Group")
pad = lambda a: "0x"+a[2:].lower().rjust(64, "0")
def rpc(calls, node=None, tries=4, timeout=30):
    b = json.dumps([dict(jsonrpc="2.0", id=i, method=m, params=p) for i, (m, p) in enumerate(calls)]).encode(); e = None
    for k in range(tries):
        try:
            t0 = time.time(); r = json.loads(urllib.request.urlopen(urllib.request.Request(node or NODE, b, {"content-type": "application/json", "User-Agent": "Mozilla/5.0"}), timeout=timeout).read())
            r = sorted(r if isinstance(r, list) else [r], key=lambda x: x.get("id") or 0)
            if any("error" in x for x in r): raise RuntimeError(str(next(x["error"] for x in r if "error" in x))[:150])
            if LOG: print(calls[0][0], len(calls), f"{time.time()-t0:.1f}s", len(str(r))//1000, "KB", flush=True)
            time.sleep(.35); return [x["result"] for x in r]
        except Exception as x:
            e = x
            if "10000 results" in str(x): break
            if LOG: print("retry", str(x)[:90], flush=True)
            time.sleep(min(1+k, 4))
    raise RuntimeError(f"Ethereum node: {e}")
num = lambda h: int(h, 16) if h and h != "0x" else 0
def firm(n): return next((f for f in FIRMS if n.lower().replace(" ", "").startswith(f.lower().replace(" ", ""))), None)
def main(days=7):
    L = json.loads((ROOT/"data/labels.json").read_text()); EX = L["exchanges"]
    W = {a: firm(n) for a, n in L["firms"].items() if firm(n) and "Deposit" not in n}; W.update(UNCONFIRMED)
    DEP = {a: re.search(r":\s*(\w+) Deposit", n)[1] for a, n in L["firms"].items() if re.search(r":\s*(\w+) Deposit", n)}
    px = {m["id"]: m["current_price"] for f in ("cg_markets.json", "cg_alpha.json") if (ROOT/"data/raw"/f).exists() for m in json.loads((ROOT/"data/raw"/f).read_text(encoding="utf8"))}
    P = {s: 1. if s in ("USDT", "USDC", "USDe") else px.get(CG[s]) for s in TOK}; eth = px["ethereum"]
    dec = dict(zip(TOK, [num(x) for x in rpc([("eth_call", [{"to": c, "data": "0x313ce567"}, "latest"]) for c in TOK.values()])])); by = {c.lower(): s for s, c in TOK.items()}
    H = num(rpc([("eth_blockNumber", [])])[0]); now = int(time.time()); aw = list(W); hold = {}
    for a, r in zip(aw, rpc([("eth_getBalance", [a, "latest"]) for a in aw])): hold[a] = {"ETH": num(r)/1e18}
    for i in range(0, len(aw), 4):
        g = aw[i:i+4]; r = iter(rpc([("eth_call", [{"to": c, "data": "0x70a08231"+pad(a)[2:]}, "latest"]) for a in g for c in TOK.values()]))
        for a in g:
            for s in TOK:
                q = num(next(r))
                if q: hold[a][s] = q/10**dec[s]
    val = lambda s, q: q*(eth if s == "ETH" else (P[s] or 0))
    X = {}
    def logs(ws, d, side, step=7000, node=LOGS):
        t = [T, [pad(a) for a in ws]] if side == "out" else [T, None, [pad(a) for a in ws]]
        one = lambda b: rpc([("eth_getLogs", [dict(fromBlock=hex(b), toBlock=hex(min(b+step-1, H)), address=list(TOK.values()), topics=t)])], node, 7, 5)[0]
        with ThreadPoolExecutor(2) as ex:
            for x in (x for part in ex.map(one, range(H-int(d*7200), H, step)) for x in part):
                s = by[x["address"].lower()]; q = num(x["data"])/10**dec[s]
                yield x["transactionHash"]+x["logIndex"], (num(x["blockNumber"]), "0x"+x["topics"][1][-40:], "0x"+x["topics"][2][-40:], s, q, val(s, q), x["transactionHash"])
    span = {a: 0 for a in aw}
    for a in aw:
        if sum(val(s, q) for s, q in hold[a].items()) < 250000: continue  # empty or retired wallet
        for d, step, node in (((days, 7000, LOGS), (1, 1200, LOGS)) if a not in UNCONFIRMED else ((1, 600, LOGS),)):
            try:
                Y = {}
                for sd in ("out", "in"): Y.update(logs([a], d, sd, step, node))
                X.update(Y); span[a] = d; break
            except RuntimeError as e: print("retrying shorter window" if d > 1 else "skipped", W[a], a[:8], str(e)[:70], flush=True)
    # an address that forwards tokens to a known exchange wallet is treated as that exchange's deposit address
    c = collections.Counter()
    for v in X.values():
        if v[1] in W and v[2] not in W and v[2] not in EX and v[2] not in DEP: c[v[2]] += v[5]
    top = [a for a, v in c.most_common(40) if v > 250000]; seen = {}
    if top:
        Z = {}
        for i in range(0, len(top), 10):
            try: Z.update(logs(top[i:i+10], 1, "out", 2400, LOGS))
            except RuntimeError as e: print("deposit check skipped", str(e)[:60])
        for v in Z.values():
            if v[2] in EX: seen.setdefault(v[1], collections.Counter())[EX[v[2]]] += v[5]
    for a, k in seen.items():
        n, u = k.most_common(1)[0]
        if u > .05*c[a]: DEP[a] = n
    exch = lambda a: EX.get(a) or DEP.get(a)
    E = {}
    for a in aw:
        n = W[a]; e = E.setdefault(n, dict(name=n, confirmed=a not in UNCONFIRMED, days=span[a], wallets=[], hold={}, to={}, frm={}, n=0, vol=0)); e["wallets"].append(a); e["days"] = max(e["days"], span[a])
        for s, q in hold[a].items(): e["hold"][s] = e["hold"].get(s, 0)+val(s, q)
    big = []
    for bl, f, t, s, q, u, h in X.values():
        if f in W and t in W and W[f] == W[t]: continue
        for a, o, k in ((f, t, "to"), (t, f, "frm")):
            if a in W:
                e = E[W[a]]; e["n"] += 1; e["vol"] += u; x = exch(o)
                if x: g = "Stablecoins" if s in ("USDT", "USDC", "USDe") else s; e[k][g] = e[k].get(g, 0)+u
                if u >= 1e6: big.append(dict(t=now-(H-bl)*12, firm=W[a], dir="out" if k == "to" else "in", tok=s, qty=q, usd=u, other=x or (W.get(o) or "Unlabelled wallet"), ex=bool(x), tx=h))
    for e in E.values(): e["total"] = sum(e["hold"].values())
    out = dict(at=now, block=H, firms=sorted(E.values(), key=lambda e: -e["total"]), big=sorted(big, key=lambda b: -b["usd"])[:40], nbig=len(big), exlabels=len(EX), deposits=len(seen))
    (ROOT/"data/wallets.json").write_text(json.dumps(out))
    hf = ROOT/"data/wallet_history.json"; h = json.loads(hf.read_text()) if hf.exists() else []
    h.append(dict(at=now, hold={e["name"]: {k: round(v) for k, v in e["hold"].items() if v > 1000} for e in E.values()})); hf.write_text(json.dumps(h[-400:])); return out
if __name__ == "__main__":
    t = time.time(); o = main(); print(f"{time.time()-t:.0f}s")
    for e in o["firms"]: print(e["name"], len(e["wallets"]), f"${e['total']/1e6:.1f}M", e["days"], "d", e["n"], "transfers", "TO", {k: round(v/1e6, 2) for k, v in e["to"].items()}, "FROM", {k: round(v/1e6, 2) for k, v in e["frm"].items()}, {k: round(v/1e6, 1) for k, v in sorted(e["hold"].items(), key=lambda x: -x[1])[:5]})
    for b in o["big"][:12]: print(b["firm"], b["dir"], b["tok"], round(b["usd"]/1e6, 1), b["other"])
    print(o["nbig"], o["deposits"])
