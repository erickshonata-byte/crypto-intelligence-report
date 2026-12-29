"""Combine the data files and template.html into the website: one HTML page per section, sharing assets/style.css, data.js and app.js."""
import hashlib, json, re
from pathlib import Path
from sources import build as src
R = Path(__file__).resolve().parent.parent; D = R/"data"; URL = "https://erickshonata-byte.github.io/crypto-intelligence-report/"
rd = lambda n: json.loads((D/n).read_text(encoding="utf8"))
# id, file, menu label, description for search engines and link previews
MENU = [("Overview", [("brief", "index", "Summary", "Weekly Bitcoin and crypto research: price forecast, macro, on-chain data, token valuation and big-wallet tracking."), ("week", "week", "This week", "Bitcoin price levels, calendar and odds for the week."), ("forecast", "forecast", "Forecast", "Bitcoin forecast ranges from 7 days to 12 months."), ("ideas", "ideas", "Trade ideas", "Conditional trade setups with entries, stops and tested odds."), ("track", "track-record", "Track record", "Every published Bitcoin forecast and trade idea, scored against what happened.")]),
        ("Cycles and macro", [("economy", "economy", "Economy", "The US economy in nine charts: growth, inflation, jobs, government, the Fed, demand and supply, the cycle and trade."), ("cycle", "cycle", "Four-year cycle", "Bitcoin's four-year cycle theory tested on real data."), ("yields", "cycle-yields", "Cycle and yields", "How Bitcoin's four-year cycle lines up with the four phases of the US yield curve."), ("macro", "macro", "Yields and macro", "Yield curve, Fed policy and what they have meant for Bitcoin."), ("drivers", "drivers", "What moves crypto", "How much ETF flows, stablecoins, stocks and rates explain of Bitcoin's moves."), ("events", "event-study", "Event study", "How Bitcoin moved around Fed decisions, inflation and jobs reports, and how tokens moved around unlocks.")]),
        ("Tokens", [("alpha", "alpha", "Alpha finder", "Crypto tokens ranked by value against real revenue."), ("tradfi", "tradfi", "TradFi tokens", "Tokenized shares, commodities and gold compared."), ("funda", "fundamentals", "Token fundamentals", "Fees, revenue, payouts and dilution for major crypto tokens."), ("alts", "altcoins", "Altcoins", "Altcoin prices, protocol revenue and funding.")]),
        ("Market data", [("wallets", "wallets", "Big wallets", "What trading firms such as Wintermute and Jump hold and move on Ethereum."), ("signals", "signals", "What the pros watch", "CryptoQuant and Glassnode style Bitcoin signals, rebuilt from free data and tested."), ("chain", "onchain", "On-chain", "Bitcoin on-chain valuation and activity."), ("flows", "flows", "Flows and leverage", "ETF flows, stablecoins, open interest and options."), ("story", "news", "News and X", "The stories and arguments behind the market."), ("more", "more", "More data", "Extra market readings.")]),
        ("About", [("method", "method", "Tests and limits", "How the forecast was tested and where it is weak."), ("sources", "sources", "Data sources", "Every data source used in the report.")])]
P = [p for _, g in MENU for p in g]

j = rd("report.json"); j.pop("feeds", None); j.pop("ic", None); j["src"] = src(); j["al"] = rd("alpha.json"); j["cy"] = rd("cycle.json"); j["sg"] = rd("signals.json"); j["ec"] = rd("economy.json"); j["tr"] = rd("track.json"); j["ev"] = rd("events.json")
for e in j["tr"]["editions"]: e.pop("ideas")
j["w"] = rd("wallets.json") if (D/"wallets.json").exists() else None
hs = rd("wallet_history.json") if (D/"wallet_history.json").exists() else []
j["wh"] = [x for x in hs if j["w"] and x["at"] <= j["w"]["at"]-20*3600][-1:]
t = (R/"pipeline/template.html").read_text(encoding="utf8")
css, shell, js = (re.search(rf"<!--{n}-->\n(?:<\w+>\n)?(.*?)\n(?:</\w+>\n)?<!--/{n}-->", t, re.S)[1] for n in ("css", "page", "js"))
HIDE = {"LIT"}  # tokens left off every page
j["fund"] = [x for x in j["fund"] if x.get("sym") not in HIDE]
j["al"]["value"]["rows"] = [x for x in j["al"]["value"]["rows"] if x["sym"] not in HIDE]
j["sg"]["tt"] = [x for x in j["sg"]["tt"] if x["sym"] not in HIDE]
A = R/"assets"; A.mkdir(exist_ok=True); out = {"style.css": css, "data.js": "window.REPORT="+json.dumps(j, ensure_ascii=True, separators=(",", ":"))+";", "app.js": js}
ver = hashlib.sha256("".join(out.values()).encode()).hexdigest()[:8]
for n, s in out.items(): (A/n).write_text(s, encoding="utf8", newline="\n")
href = lambda f: "./" if f == "index" else f+".html"
for i, (sid, file, label, desc) in enumerate(P):
    nav = "".join(f'<div class="grp"><span>{g}</span>'+"".join(f'<a href="{x[1]}.html"{" aria-current=page" if x[0] == sid else ""}>{x[2]}</a>' for x in ps)+"</div>" for g, ps in MENU)
    pn = "".join(f'<a class="{c}" href="{P[k][1]}.html"><span>{w}</span>{P[k][2]}</a>' if 0 <= k < len(P) else "<i></i>" for c, w, k in (("prev", "Previous", i-1), ("next", "Next", i+1)))
    rep = dict(TITLE="Crypto intelligence weekly" if i == 0 else f"{label} | Crypto intelligence weekly", DESC=desc+" General research, not financial advice.", URL=URL+("" if i == 0 else file+".html"), PAGE=sid, LABEL=label, NAV=nav, PN=pn, VER=ver)
    s = shell
    for k, v in rep.items(): s = s.replace("{{"+k+"}}", v)
    assert "{{" not in s; (R/f"{file}.html").write_text(s, encoding="utf8", newline="\n")
(R/"Crypto Intelligence Report.html").write_text('<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=index.html"><a href="index.html">Open the report</a>', encoding="utf8")
print("built", len(P), "pages,", round(sum(len(s) for s in out.values())/1024), "KB shared")
