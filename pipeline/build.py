"""Combine data/report.json and template.html into one self-contained HTML file."""
import json, datetime as dt
from pathlib import Path
from sources import build as src
R = Path(__file__).resolve().parent.parent
d = (R/"data/report.json").read_text(encoding="utf8"); j = json.loads(d); j.pop("feeds", None); j.pop("ic", None); j["src"] = src()
j["al"] = json.loads((R/"data/alpha.json").read_text())
j["w"] = json.loads((R/"data/wallets.json").read_text()) if (R/"data/wallets.json").exists() else None
wh = R/"data/wallet_history.json"; hs = json.loads(wh.read_text()) if wh.exists() else []
j["wh"] = [x for x in hs if j["w"] and x["at"] <= j["w"]["at"]-20*3600][-1:]
h = (R/"pipeline/template.html").read_text(encoding="utf8").replace("/*DATA*/", json.dumps(j, ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/"))
[(R/f).write_text(h, encoding="utf8") for f in ("index.html", "Crypto Intelligence Report.html")]; print("built", round(len(h)/1024), "KB")
