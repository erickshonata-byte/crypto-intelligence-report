"""Download every public data feed used by the report into data/raw. No API keys needed."""
import json, sys, time, gzip, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"; RAW.mkdir(parents=True, exist_ok=True)
NOW = int(time.time() * 1000)
STATUS = {}

def get(url, data=None, tries=3, timeout=30):
    for i in range(tries):
        try:
            h = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}
            if data is not None: h["Content-Type"] = "application/json"
            if "stlouisfed" in url: h["User-Agent"] = "curl/8.0"
            r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout)
            b = r.read()
            return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:
            err = e; time.sleep(1.5 * (i + 1))
    raise err

def save(name, url, data=None):
    try:
        b = get(url, data); (RAW / name).write_bytes(b); STATUS[name] = {"ok": True, "bytes": len(b), "url": url}
    except Exception as e:
        STATUS[name] = {"ok": False, "error": str(e)[:120], "url": url, "stale_copy": (RAW / name).exists()}

def seq(jobs, pause):
    for j in jobs: save(*j); time.sleep(pause)

def paged_cm(asset, metrics, name, start="2010-07-01"):
    out = []; url = (f"https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets={asset}&metrics={metrics}"
           f"&frequency=1d&start_time={start}&page_size=10000&ignore_unsupported_errors=true&ignore_forbidden_errors=true")
    try:
        while url:
            d = json.loads(get(url)); out += d["data"]; url = d.get("next_page_url")
        (RAW / name).write_text(json.dumps(out)); STATUS[name] = {"ok": True, "rows": len(out), "url": "community-api.coinmetrics.io"}
    except Exception as e: STATUS[name] = {"ok": False, "error": str(e)[:120]}

FRED = "T10Y2Y T10Y3M DGS10 DGS2 DGS3MO DGS30 DFII10 T10YIE WALCL RRPONTSYD WTREGEN M2SL BAMLH0A0HYM2 CPIAUCSL PCEPILFE UNRATE PAYEMS ICSA DFEDTARU DTWEXBGS SP500 NASDAQCOM VIXCLS NFCI USREC WRESBAL GDP GDPC1 GDPPOT A191RL1Q225SBEA PCEC96 CPILFESL PCEPI CIVPART SAHMREALTIME MTSDS133FMS GFDEGDQ188S A091RC1Q027SBEA BOPGSTB IEABC INDPRO RRSFS PERMIT CFNAIMA3".split()
YAHOO = {"dxy": "DX-Y.NYB", "gold": "GC=F", "spx": "^GSPC", "ndx": "^NDX", "vix": "^VIX", "mstr": "MSTR", "coin": "COIN", "oil": "CL=F", "ibit": "IBIT"}
BGEO = "sopr sth-sopr sth-mvrv sth-realized-price lth-realized-price realized-price nupl puell-multiple reserve-risk etf-flow-btc supply-profit lth-sopr true-market-mean".split()
RSS = {"cointelegraph": "https://cointelegraph.com/rss", "theblock": "https://www.theblock.co/rss.xml", "decrypt": "https://decrypt.co/feed",
       "fed": "https://www.federalreserve.gov/feeds/press_all.xml",
       "gnews_btc": "https://news.google.com/rss/search?q=bitcoin+when:3d&hl=en-US&gl=US&ceid=US:en",
       "gnews_cq": "https://news.google.com/rss/search?q=cryptoquant+when:10d&hl=en-US&gl=US&ceid=US:en",
       "gnews_tt": "https://news.google.com/rss/search?q=%22token+terminal%22+when:21d&hl=en-US&gl=US&ceid=US:en",
       "gnews_macro": "https://news.google.com/rss/search?q=treasury+yields+federal+reserve+when:4d&hl=en-US&gl=US&ceid=US:en"}
L = "https://api.llama.fi"
MISC = [
 ("fng.json", "https://api.alternative.me/fng/?limit=0"),
 ("llama_fees.json", f"{L}/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"),
 ("llama_rev.json", f"{L}/overview/fees?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true&dataType=dailyRevenue"),
 ("llama_dex.json", f"{L}/overview/dexs?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true"),
 ("llama_tvl.json", f"{L}/v2/historicalChainTvl"), ("llama_protocols.json", f"{L}/protocols"),
 ("llama_stable.json", "https://stablecoins.llama.fi/stablecoincharts/all"),
 ("mempool_diff.json", "https://mempool.space/api/v1/difficulty-adjustment"),
 ("mempool_fees.json", "https://mempool.space/api/v1/fees/recommended"),
 ("dvol.json", f"https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&start_timestamp={NOW-900*86400000}&end_timestamp={NOW}&resolution=1D"),
 ("deribit_opts.json", "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option"),
 ("deribit_fut.json", "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=future"),
 ("cftc.json", "https://publicreporting.cftc.gov/resource/gpe5-46if.json?$limit=160&cftc_contract_market_code=133741&$order=report_date_as_yyyy_mm_dd%20DESC"),
 ("polymarket.json", "https://gamma-api.polymarket.com/public-search?q=bitcoin&limit_per_type=30&events_status=active"),
 ("polymarket_fed.json", "https://gamma-api.polymarket.com/public-search?q=fed%20rate&limit_per_type=20&events_status=active"),
 ("cal_this.json", "https://nfs.faireconomy.media/ff_calendar_thisweek.json"),
 ("etf_page.html", "https://cryptoetf.today"), ("etf_btc.html", "https://cryptoetf.today/en/bitcoin-etf-flows"), ("tokenterminal.html", "https://tokenterminal.com/explorer"),
 ("premium.json", "https://fapi.binance.com/fapi/v1/premiumIndex"), ("fticker.json", "https://fapi.binance.com/fapi/v1/ticker/24hr"),
 ("btc_1w.json", "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1w&limit=1000"),
 ("btc_4h.json", "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=4h&limit=1000"),
 ("btc_funding.json", "https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1000"),
]
CG = [("cg_global.json", "https://api.coingecko.com/api/v3/global"),
      ("cg_markets.json", "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=150&price_change_percentage=7d,30d,1y"),
      ("cg_trending.json", "https://api.coingecko.com/api/v3/search/trending")]

# token: (CoinGecko id, DefiLlama revenue key, DefiLlama history slug, Binance perp)
VAL = {"HYPE": ("hyperliquid", "parent#hyperliquid", "hyperliquid", "HYPEUSDT"), "PUMP": ("pump-fun", "parent#pump", "pump", "PUMPUSDT"), "AAVE": ("aave", "parent#aave", "aave", "AAVEUSDT"),
 "SKY": ("sky", "parent#maker", "sky", "SKYUSDT"), "AERO": ("aerodrome-finance", "parent#aero-protocol", "aerodrome", "AEROUSDT"), "UNI": ("uniswap", "parent#uniswap", "uniswap", "UNIUSDT"),
 "JUP": ("jupiter-exchange-solana", "parent#jupiter", "jupiter", "JUPUSDT"), "LINK": ("chainlink", "parent#chainlink", "chainlink", "LINKUSDT"), "LIT": ("lighter", "parent#lighter", "lighter", "LITUSDT"),
 "CAKE": ("pancakeswap-token", "parent#pancakeswap", "pancakeswap", "CAKEUSDT"), "LDO": ("lido-dao", "parent#lido", "lido", "LDOUSDT"), "GMX": ("gmx", "parent#gmx", "gmx", "GMXUSDT"),
 "ETHFI": ("ether-fi", "parent#ether-fi", "ether.fi", "ETHFIUSDT"), "ENA": ("ethena", "parent#ethena", "ethena", "ENAUSDT"), "PENDLE": ("pendle", "pendle", "pendle", "PENDLEUSDT"),
 "RAY": ("raydium", "parent#raydium", "raydium", "RAYDIUMUSDT"), "CRV": ("curve-dao-token", "parent#curve-finance", "curve-finance", "CRVUSDT"), "MORPHO": ("morpho", "parent#morpho", "morpho", "MORPHOUSDT"),
 "ONDO": ("ondo-finance", "parent#ondo-finance", "ondo-finance", "ONDOUSDT"), "COW": ("cow-protocol", "cowswap", "cowswap", "COWUSDT"), "JTO": ("jito-governance-token", "parent#jito", "jito", "JTOUSDT"), "DYDX": ("dydx-chain", "parent#dydx", "dydx", "DYDXUSDT"),
 "COMP": ("compound-governance-token", "parent#compound-finance", "compound-finance", "COMPUSDT"), "ETH": ("ethereum", "ethereum", "ethereum", "ETHUSDT"), "TRX": ("tron", "tron", "tron", "TRXUSDT"), "SOL": ("solana", "solana", "solana", "SOLUSDT"), "NEAR": ("near", "parent#near-protocol", "near", "NEARUSDT"), "BNB": ("binancecoin", "bsc", "bsc", "BNBUSDT"), "AVAX": ("avalanche-2", "avalanche", "avalanche", "AVAXUSDT")}
SUP = "SKY PUMP HYPE AAVE GMX CAKE AERO COW ETHFI CRV JUP LDO UNI LINK LIT RAY JTO ENA".split()
def spot_daily():
    """Daily BTC closes on Coinbase (dollars) and Binance (USDT), for the Coinbase premium."""
    try:
        day = 86400; now = int(time.time())//day*day; cb = {}; bn = {}; t = 1546300800
        while t < now:
            for x in json.loads(get(f"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity={day}&start={t}&end={t+299*day}")): cb[x[0]] = x[4]
            t += 300*day; time.sleep(.3)
        t = 1546300800
        while t < now:
            for x in json.loads(get(f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=1000&startTime={t*1000}")): bn[x[0]//1000] = float(x[4])
            t += 1000*day
        o = [[k, cb[k], bn[k]] for k in sorted(cb) if k in bn and k < now]; (RAW/"spot_pair.json").write_text(json.dumps(o)); STATUS["spot_pair.json"] = {"ok": True, "rows": len(o), "url": "https://api.exchange.coinbase.com"}
    except Exception as e: STATUS["spot_pair.json"] = {"ok": False, "error": str(e)[:120], "stale_copy": (RAW/"spot_pair.json").exists()}

def supply():
    """One year of circulating supply (market value / price) for the ranked tokens. CoinGecko limits free calls, so this is slow."""
    for k in SUP:
        for wait in (0, 25):
            time.sleep(wait); save(f"sup_{k}.json", f"https://api.coingecko.com/api/v3/coins/{VAL[k][0]}/market_chart?vs_currency=usd&days=365&interval=daily")
            if STATUS[f"sup_{k}.json"]["ok"]: break
        time.sleep(5)

def alpha(ex):
    """Inputs for the valuation, TradFi-token and driver sections."""
    f = [ex.submit(save, "llama_holders.json", f"{L}/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyHoldersRevenue"),
         ex.submit(seq, [("cg_alpha.json", "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&per_page=100&price_change_percentage=7d,30d,1y&ids="+",".join(v[0] for v in VAL.values())+",pax-gold,tether-gold"),
                         ("cg_stock.json", "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&category=tokenized-stock&order=market_cap_desc&per_page=100&price_change_percentage=7d,30d"),
                         ("cg_rwa.json", "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&category=real-world-assets-rwa&order=market_cap_desc&per_page=60&price_change_percentage=7d,30d,1y")], 6)]
    f += [ex.submit(spot_daily), ex.submit(lambda q=f[1]: (q.result(), supply()))]
    for k, v in VAL.items():
        f.append(ex.submit(save, f"rev_{k}.json", f"{L}/summary/fees/{v[2]}?dataType=dailyRevenue"))
        f.append(ex.submit(save, f"vk_{k}.json", f"https://fapi.binance.com/fapi/v1/klines?symbol={v[3]}&interval=1d&limit=1000"))
    try:
        info = json.loads(get("https://fapi.binance.com/fapi/v1/exchangeInfo")); vol = {x["symbol"]: float(x["quoteVolume"]) for x in json.loads((RAW/"fticker.json").read_bytes())}
        t = [dict(s=s["symbol"], type=s["underlyingType"], sub=s.get("underlyingSubType")) for s in info["symbols"] if s["status"] == "TRADING" and s["contractType"] == "TRADIFI_PERPETUAL" and s["symbol"].endswith("USDT")]
        t = sorted(t, key=lambda x: -vol.get(x["s"], 0))[:60]; (RAW/"tradfi.json").write_text(json.dumps(t))
        for x in t:
            f.append(ex.submit(save, f"tk_{x['s']}.json", f"https://fapi.binance.com/fapi/v1/klines?symbol={x['s']}&interval=1d&limit=500"))
            f.append(ex.submit(save, f"tf_{x['s']}.json", f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={x['s']}&limit=90"))
    except Exception as e: STATUS["tradfi"] = {"ok": False, "error": str(e)[:200]}
    for x in f: x.result()

def main():
    ex = ThreadPoolExecutor(12); f = []
    for s in FRED: f.append(ex.submit(save, f"fred_{s}.csv", f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}"))
    for k, s in YAHOO.items(): f.append(ex.submit(save, f"y_{k}.json", f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=10y&interval=1d"))
    for k, u in RSS.items(): f.append(ex.submit(save, f"rss_{k}.xml", u))
    for j in MISC: f.append(ex.submit(save, *j))
    f.append(ex.submit(seq, CG, 4))
    f.append(ex.submit(seq, [(f"bg_{m}.json", f"https://bitcoin-data.com/v1/{m}") for m in BGEO], 1))
    f.append(ex.submit(paged_cm, "btc", "PriceUSD,CapMVRVCur,CapMrktCurUSD,AdrActCnt,TxCnt,HashRate,FlowInExNtv,FlowOutExNtv,SplyExNtv,IssTotUSD,SplyCur", "cm_btc.json"))
    f.append(ex.submit(paged_cm, "eth", "PriceUSD,CapMVRVCur", "cm_eth.json", "2016-01-01"))
    for x in f: x.result()
    # perp universe: 45 most traded crypto USDT perps
    try:
        prem = {p["symbol"] for p in json.loads((RAW/"premium.json").read_bytes())}
        info = json.loads(get("https://fapi.binance.com/fapi/v1/exchangeInfo"))
        ok = {s["symbol"] for s in info["symbols"] if s["status"] == "TRADING" and s["contractType"] == "PERPETUAL" and s.get("underlyingType") == "COIN"}
        t = [x for x in json.loads((RAW/"fticker.json").read_bytes()) if x["symbol"].endswith("USDT") and x["symbol"] in prem & ok]
        t.sort(key=lambda x: -float(x["quoteVolume"])); uni = [x["symbol"] for x in t[:45]]
        (RAW/"universe.json").write_text(json.dumps(uni)); g = []
        for s in uni:
            g.append(ex.submit(save, f"k_{s}.json", f"https://fapi.binance.com/fapi/v1/klines?symbol={s}&interval=1d&limit=500"))
            g.append(ex.submit(save, f"oi_{s}.json", f"https://fapi.binance.com/futures/data/openInterestHist?symbol={s}&period=1d&limit=30"))
            g.append(ex.submit(save, f"ls_{s}.json", f"https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol={s}&period=1d&limit=30"))
        for x in g: x.result()
    except Exception as e: STATUS["universe"] = {"ok": False, "error": str(e)[:200]}
    alpha(ex)
    (ROOT/"data"/"status.json").write_text(json.dumps({"fetched_at": NOW, "feeds": STATUS}, indent=1))
    bad = {k: v["error"] for k, v in STATUS.items() if not v["ok"]}
    print(f"{len(STATUS)-len(bad)}/{len(STATUS)} feeds ok"); [print("FAIL", k, v) for k, v in bad.items()]
if __name__ == "__main__": main()
