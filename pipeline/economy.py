"""Nine-topic view of the US economy for the Economy page. Reads the FRED files saved by fetch.py and writes data/economy.json."""
import csv, datetime as dt, json, re
from pathlib import Path
import numpy as np, pandas as pd
import macro_check as mc
R = Path(__file__).resolve().parent.parent; RAW = R/"data/raw"

def read(s):
    p = RAW/f"fred_{s}.csv"
    if not p.exists(): return None
    x = [(dt.date.fromisoformat(a), float(b)) for a, b in list(csv.reader(p.open()))[1:] if b not in ("", ".")]
    return x or None

def main():
    raw = {s: v for s in mc.IDS if (v := read(s))}; miss = [s for s in mc.IDS if s not in raw]; d = mc.Data(raw); dash = []
    for name, fs in mc.topics(d):
        for f in fs:
            try: m, v, t, n = f(); dash.append(dict(topic=name[2:], m=m, v=re.sub(r"([+-]?)([\d.]+T) USD", r"\1$\2", v).replace("-", "−"), d=str(t), n=n.replace("-", "−") if n[:1] in "+-" else n))
            except (KeyError, IndexError) as e: print("skipped a reading:", e)
    S = {s: pd.Series([b for _, b in v], pd.to_datetime([a for a, _ in v])) for s, v in raw.items()}
    pub = lambda x, since: [[str(a.date()), round(float(b), 3)] for a, b in x.loc[since:].dropna().items()]
    def yoy(s, n=12, fr="MS"):
        x = S[s]; full = x.asfreq(fr); return ((full/full.interpolate().shift(n)-1)*100).loc[x.index]  # a month never published is estimated only as the base
    gdp, pot = S["GDPC1"], S["GDPPOT"]; gap = (gdp/pot.reindex(gdp.index)-1)*100
    ngdp = S["GDP"]; bal = S["MTSDS133FMS"].rolling(12).sum(); near = lambda x: ngdp.reindex(x.index, method="ffill")
    rec = S["USREC"]; on = rec.eq(1); st = rec.index[on & ~on.shift(1, fill_value=False)]; en = rec.index[on & ~on.shift(-1, fill_value=False)]
    gy = yoy("GDPC1", 4, "QS"); cy = yoy("CPILFESL").resample("QS").mean(); dg, di = gy-gy.shift(2), cy.reindex(gy.index)-cy.reindex(gy.index).shift(2)
    q = pd.DataFrame(dict(g=dg, i=di)).dropna().tail(8)
    s = dict(gap=pub(gap, "1990"), gdp=pub(S["A191RL1Q225SBEA"], "2021"), cpi=pub(yoy("CPIAUCSL"), "2015"), core=pub(yoy("PCEPILFE"), "2015"), un=pub(S["UNRATE"], "2000"), bal=pub((bal/1e3/near(bal)*100), "2000"),
             fed=pub(S["DFEDTARU"].resample("MS").last(), "2009"), real=pub((S["DFEDTARU"].resample("MS").last()-yoy("PCEPILFE")), "2009"), core9=pub(yoy("PCEPILFE"), "2009"),
             ca=pub(S["IEABC"].rolling(4).sum()/1e3/near(S["IEABC"])*100, "2000"), usd=pub(S["DTWEXBGS"].resample("W-FRI").last(), "2015"), adas=[[str(a.date()), round(float(b.g), 2), round(float(b.i), 2)] for a, b in q.iterrows()])
    out = dict(dash=dash, s=s, rec=[[str(a.date()), str(b.date())] for a, b in zip(st, en) if b.year >= 1990], est=sorted(d.est), miss=miss)
    assert len(dash) >= 25 and all(s.values()), "too much economic data is missing"
    (R/"data/economy.json").write_text(json.dumps(out), encoding="utf8"); print("economy.json written,", len(dash), "readings, missing:", miss or "none")
if __name__ == "__main__": main()
