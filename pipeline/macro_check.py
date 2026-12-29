"""US macro dashboard for nine topics, from FRED's public CSV files. Standard library only, no key.

python macro_check.py                 all topics
python macro_check.py --topic trade   one topic (part of its name)
python macro_check.py --json out.json also save the readings
"""
import argparse, csv, datetime as dt, io, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

IDS = """GDPC1 GDPPOT A191RL1Q225SBEA PCEC96 CPIAUCSL CPILFESL PCEPI PCEPILFE T10YIE UNRATE CIVPART PAYEMS ICSA
SAHMREALTIME MTSDS133FMS GFDEGDQ188S A091RC1Q027SBEA GDP DFEDTARU DFII10 DGS2 DGS10 T10Y2Y T10Y3M WALCL WTREGEN
RRPONTSYD M2SL NFCI BOPGSTB IEABC DTWEXBGS INDPRO RRSFS PERMIT CFNAIMA3 USREC""".split()


def fetch(sid):
    url, err = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + sid, ""
    for n in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            rows = list(csv.reader(io.StringIO(urllib.request.urlopen(req, timeout=20).read().decode())))[1:]
            out = [(dt.date.fromisoformat(a), float(b)) for a, b in rows if b not in ("", ".")]
            if out:
                return sid, out, ""
            err = "no data"
        except Exception as e:
            err = str(e)[:80]
        time.sleep(1 + n)
    return sid, None, err


def back(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    return dt.date(y, m + 1, min(day.day, 28))


class Data:
    def __init__(self, raw):
        self.raw, self.est = raw, set()

    def last(self, s):
        return self.raw[s][-1]

    def ago(self, s, months):
        """Value `months` before the latest reading. A period that was never published is estimated from its neighbours."""
        cut = back(self.raw[s][-1][0], months); before = [x for x in self.raw[s] if x[0] <= cut][-1]
        if (cut - before[0]).days <= 10:
            return before[1]
        after = next(x for x in self.raw[s] if x[0] > cut); self.est.add(f"{s} {cut:%b %Y}")
        return before[1] + (after[1] - before[1]) * (cut - before[0]).days / (after[0] - before[0]).days

    def yoy(self, s, lag=0):
        """Yearly change in percent, `lag` months before the latest reading (monthly or quarterly series)."""
        end = self.ago(s, lag) if lag else self.last(s)[1]
        return (end / self.ago(s, lag + 12) - 1) * 100

    def ann(self, s, months):
        return ((self.last(s)[1] / self.ago(s, months)) ** (12 / months) - 1) * 100

    def total(self, s, n):
        return sum(v for _, v in self.raw[s][-n:])


def sg(v, n=1, u=""):
    return f"{v:+.{n}f}{u}"


def topics(d):
    """Each topic is a list of functions returning (measure, value, date, note). A missing series only removes its own line."""
    L = d.last

    def gdp_g(): t, v = L("A191RL1Q225SBEA"); return "Real GDP growth, quarter annualised", sg(v, 1, "%"), t, ""
    def gdp_y(): return "Real GDP growth, yearly", sg(d.yoy("GDPC1"), 1, "%"), L("GDPC1")[0], ""
    def gap():
        t, v = L("GDPC1"); p = dict(d.raw["GDPPOT"])[t]; g = (v / p - 1) * 100
        return "Output gap", sg(g, 1, "% of potential"), t, "above capacity" if g > .5 else "below capacity" if g < -.5 else "close to capacity"
    def cons(): return "Real consumer spending, yearly", sg(d.yoy("PCEC96"), 1, "%"), L("PCEC96")[0], ""

    def infl(s, n):
        def f():
            now, was = d.yoy(s), d.yoy(s, 3)
            return n, f"{now:.1f}%", L(s)[0], f"{was:.1f}% three months earlier, " + ("rising" if now - was > .15 else "falling" if now - was < -.15 else "steady")
        return f
    def core3(): return "Core CPI, 3 months annualised", f"{d.ann('CPILFESL', 3):.1f}%", L("CPILFESL")[0], "turns earlier, noisier"
    def be(): t, v = L("T10YIE"); return "Expected inflation, 10-year market rate", f"{v:.2f}%", t, ""

    def un(): t, v = L("UNRATE"); return "Unemployment rate", f"{v:.1f}%", t, f"{sg(v - d.ago('UNRATE', 12))} points in a year (lagging)"
    def part(): t, v = L("CIVPART"); return "Participation rate", f"{v:.1f}%", t, f"{sg(v - d.ago('CIVPART', 12))} points in a year"
    def pay(): t, v = L("PAYEMS"); return "Payrolls, 3-month average", f"{(v - d.ago('PAYEMS', 3)) / 3:+.0f}K a month", t, ""
    def icsa(): t = L("ICSA")[0]; return "Jobless claims, 4-week average", f"{d.total('ICSA', 4) / 4e3:.0f}K", t, "leading"
    def sahm(): t, v = L("SAHMREALTIME"); return "Sahm rule", f"{v:.2f}", t, "recession signal" if v >= .5 else "no recession signal (needs 0.50)"

    def deficit():
        t = L("MTSDS133FMS")[0]; b = d.total("MTSDS133FMS", 12) / 1e6; pct = b * 1e3 / L("GDP")[1] * 100
        prev = sum(v for _, v in d.raw["MTSDS133FMS"][-24:-12]) / 1e6
        return "Federal balance, 12-month sum", f"{b:+.2f}T USD ({pct:+.1f}% of GDP)", t, f"{prev:+.2f}T a year earlier, " + ("adding" if b < prev else "removing") + " support"
    def debt(): t, v = L("GFDEGDQ188S"); return "Federal debt", f"{v:.0f}% of GDP", t, ""
    def interest(): t, v = L("A091RC1Q027SBEA"); return "Federal interest cost", f"{v / 1e3:.2f}T USD a year", t, f"{sg(d.yoy('A091RC1Q027SBEA'), 0, '%')} in a year"

    def ffr(): t, v = L("DFEDTARU"); return "Fed rate, upper bound", f"{v:.2f}%", t, f"{sg(v - d.ago('DFEDTARU', 12), 2)} points in a year"
    def rffr():
        r = L("DFEDTARU")[1] - d.yoy("PCEPILFE")
        return "Real policy rate", sg(r, 1, "%"), L("PCEPILFE")[0], "Fed rate minus core PCE"
    def ry(): t, v = L("DFII10"); return "10-year real yield", f"{v:.2f}%", t, f"{sg(v - d.ago('DFII10', 3), 2)} points in 3 months"
    def curve(): t, v = L("T10Y2Y"); return "10-year minus 2-year yield", sg(v, 2, " points"), t, "inverted" if v < 0 else "not inverted"
    def liq():
        def net(m):
            g = (lambda s: d.ago(s, m)) if m else (lambda s: L(s)[1])
            return g("WALCL") / 1e6 - g("WTREGEN") / 1e6 - g("RRPONTSYD") / 1e3
        return "Net liquidity, rough gauge", f"{net(0):.2f}T USD", L("WALCL")[0], f"{(net(0) - net(3)) * 1e3:+.0f}B in 3 months"
    def m2(): return "M2 money supply, yearly", sg(d.yoy("M2SL"), 1, "%"), L("M2SL")[0], ""
    def nfci(): t, v = L("NFCI"); return "Financial conditions (NFCI)", sg(v, 2), t, "looser than average" if v < 0 else "tighter than average"

    def adas():
        dg, di = d.yoy("GDPC1") - d.yoy("GDPC1", 6), d.yoy("CPILFESL") - d.yoy("CPILFESL", 6)
        if abs(dg) < .3 or abs(di) < .2:
            r = "no clear shift: changes are small"
        else:
            r = {(1, 1): "demand rising", (0, 0): "demand falling", (0, 1): "supply worsening", (1, 0): "supply improving"}[(int(dg > 0), int(di > 0))]
        return "Dominant shift, last 6 months", r, min(L("GDPC1")[0], L("CPILFESL")[0]), f"yearly growth {sg(dg)} points, core inflation {sg(di)} points"

    def phase():
        def gp(q): t, v = d.raw["GDPC1"][q]; return (v / dict(d.raw["GDPPOT"])[t] - 1) * 100
        g, ch = gp(-1), gp(-1) - gp(-3)
        p = ("expansion, above trend" if ch >= 0 else "slowing, past the peak") if g >= 0 else ("recovery, below trend" if ch >= 0 else "contraction, or growth below trend")
        return "Phase estimate from output gap", p, L("GDPC1")[0], f"gap {sg(g)}%, {sg(ch)} in two quarters; estimate only"
    def cfnai(): t, v = L("CFNAIMA3"); return "Activity index (CFNAI, 3 months)", sg(v, 2), t, "below -0.70 often means recession" if v > -.7 else "in recession territory"
    def rec(): t, v = L("USREC"); return "Official recession flag (NBER)", "yes" if v else "no", t, "declared many months late"

    def trade():
        t = L("BOPGSTB")[0]; b = d.total("BOPGSTB", 12) / 1e6; prev = sum(v for _, v in d.raw["BOPGSTB"][-24:-12]) / 1e6
        return "Trade balance, 12-month sum", f"{b:+.2f}T USD", t, f"{prev:+.2f}T a year earlier"
    def ca():
        t = L("IEABC")[0]; b = d.total("IEABC", 4) / 1e3
        return "Current account, 4 quarters", f"{b / L('GDP')[1] * 100:+.1f}% of GDP", t, "matched by net money coming in" if b < 0 else "matched by net money going out"
    def usd(): t, v = L("DTWEXBGS"); return "Broad dollar index", f"{v:.1f}", t, f"{sg((v / d.ago('DTWEXBGS', 3) - 1) * 100, 1, '%')} in 3 months"

    def ip(): return "Industrial production, yearly", sg(d.yoy("INDPRO"), 1, "%"), L("INDPRO")[0], "coincident"
    def sales(): return "Real retail sales, yearly", sg(d.yoy("RRSFS"), 1, "%"), L("RRSFS")[0], "coincident"
    def permit(): return "Building permits, yearly", sg(d.yoy("PERMIT"), 1, "%"), L("PERMIT")[0], "leading"
    def c3m(): t, v = L("T10Y3M"); return "10-year minus 3-month yield", sg(v, 2, " points"), t, "leading, " + ("inverted" if v < 0 else "not inverted")

    return [("1 GDP", [gdp_g, gdp_y, gap, cons]),
            ("2 Inflation", [infl("CPIAUCSL", "CPI, yearly"), infl("CPILFESL", "Core CPI, yearly"), core3, infl("PCEPI", "PCE, yearly (Fed goal 2%)"), infl("PCEPILFE", "Core PCE, yearly"), be]),
            ("3 Unemployment", [un, part, pay, icsa, sahm]),
            ("4 Fiscal policy", [deficit, debt, interest]),
            ("5 Monetary policy", [ffr, rffr, ry, curve, liq, m2, nfci]),
            ("6 Aggregate demand and supply", [adas]),
            ("7 Business cycle", [phase, cfnai, rec]),
            ("8 Trade and balance of payments", [trade, ca, usd]),
            ("9 Other indicators", [ip, sales, permit, c3m])]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--topic", default=""); ap.add_argument("--json"); a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(fetch, IDS))
    bad = {s: e for s, v, e in res if v is None}
    if len(bad) == len(IDS):
        sys.exit("Could not reach FRED: " + next(iter(bad.values())))
    d, out = Data({s: v for s, v, _ in res if v}), {}
    print(f"US macro dashboard, run {dt.date.today()}. Source: FRED. Dates are the period each figure covers.")
    for name, fs in topics(d):
        if a.topic.lower() not in name.lower():
            continue
        print("\n" + name); out[name] = []
        for f in fs:
            try:
                m, v, t, note = f()
            except (KeyError, IndexError) as e:
                print(f"  (one reading missing: {e})"); continue
            out[name].append(dict(measure=m, value=v, date=str(t), note=note))
            print(f"  {m:<40}{v:<34}{t}  {note}")
    if d.est:
        print("\nNot published, so estimated from the months around it: " + ", ".join(sorted(d.est)))
    if bad:
        print("\nMissing series: " + ", ".join(f"{s} ({e})" for s, e in bad.items()))
    if a.json:
        json.dump(dict(run=str(dt.date.today()), topics=out, estimated=sorted(d.est), missing=bad), open(a.json, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
