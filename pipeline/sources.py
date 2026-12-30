"""Source directory and extra readings, built from files already downloaded."""
import json, re, pandas as pd
from pathlib import Path
from lab import J, fred, yahoo, bgeo
ROOT = Path(__file__).resolve().parent.parent
# name, link, what it supplies, file pattern in data/status.json
FEEDS = [
 ("FRED, St. Louis Fed", "https://fred.stlouisfed.org", "Treasury yields, curve, real yields, GDP, inflation, jobs, federal budget, trade, Fed balance sheet, money supply, credit spreads", r"^(fred_|ev_v_|ev_c)"),
 ("Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "Dates of interest rate decisions", r"^ev_fomc"),
 ("Coin Metrics Community", "https://coinmetrics.io/community-network-data/", "Bitcoin price since 2010, MVRV, active addresses, hash rate, exchange flows; ETH MVRV", r"^cm_"),
 ("bitcoin-data.com (BGeometrics)", "https://bitcoin-data.com", "SOPR, NUPL, holder cost bases, Puell, reserve risk, supply in profit", r"^bg_"),
 ("Binance spot and futures", "https://www.binance.com", "Prices, funding, open interest and long/short ratios for coins, tokenized shares and commodities", r"^(k_|vk_|tk_|tf_|oi_|ls_|btc_|premium|fticker)"),
 ("Coinbase Exchange", "https://exchange.coinbase.com", "Daily Bitcoin price in dollars, for the Coinbase premium", r"^spot_pair"),
 ("Deribit", "https://www.deribit.com", "Options prices, implied volatility, futures premium", r"^(deribit|dvol)"),
 ("CoinGecko", "https://www.coingecko.com", "Market values, circulating supply, dominance, trending coins", r"^(cg_|sup_)"),
 ("DefiLlama", "https://defillama.com", "Protocol fees and revenue, value locked, DEX volume, stablecoins, token unlock schedules", r"^(llama_|rev_|ev_u_)"),
 ("cryptoetf.today", "https://cryptoetf.today/en/bitcoin-etf-flows", "US spot ETF flows by day", r"^etf_"),
 ("CFTC Commitments of Traders", "https://publicreporting.cftc.gov", "CME Bitcoin futures positions by trader type", r"^cftc"),
 ("Polymarket", "https://polymarket.com", "Market odds for Bitcoin prices and Fed decisions", r"^polymarket"),
 ("Yahoo Finance", "https://finance.yahoo.com", "Dollar index, gold, oil, stocks, VIX, crypto shares", r"^y_"),
 ("Alternative.me", "https://alternative.me/crypto/fear-and-greed-index/", "Fear and Greed index", r"^fng"),
 ("mempool.space", "https://mempool.space", "Mining difficulty and network fees", r"^mempool"),
 ("Faireconomy calendar", "https://www.forexfactory.com/calendar", "Economic events for the current week", r"^cal_"),
 ("Token Terminal explorer", "https://tokenterminal.com/explorer", "Tokenized asset totals (public page only)", r"^tokenterminal"),
 ("Cointelegraph, The Block, Decrypt", "https://cointelegraph.com", "News feeds", r"^rss_(coin|theb|decr)"),
 ("Federal Reserve press releases", "https://www.federalreserve.gov/newsevents.htm", "Official announcements", r"^rss_fed"),
 ("Google News", "https://news.google.com", "Headlines on Bitcoin, macro, CryptoQuant and Token Terminal", r"^rss_gnews"),
]
BLOCKED = [
 ("Arkham Intelligence", "https://arkm.com/api", "Bot check on the site; the API and Claude connector need an API plan or trial", "Public Ethereum nodes and open wallet labels"),
 ("Nansen", "https://www.nansen.ai", "Claude connector available but not connected", "Public Ethereum nodes"),
 ("CryptoQuant data", "https://cryptoquant.com", "Bot check on the site; I did not try to get around it", "Coin Metrics and bitcoin-data.com"),
 ("Token Terminal API", "https://tokenterminal.com", "Needs an API key", "DefiLlama revenue"),
 ("Farside ETF flows", "https://farside.co.uk/btc/", "Bot check on the site", "cryptoetf.today"),
 ("DefiLlama token unlocks", "https://defillama.com/unlocks/calendar", "API is a paid plan ($300 a month)", "Dates from news and public trackers"),
 ("CoinDesk news feed", "https://www.coindesk.com", "Returned a security check instead of the feed", "Other news feeds"),
 ("Bitcoin Magazine feed", "https://bitcoinmagazine.com", "Refused automated access", "Other news feeds"),
 ("bitcoin-data.com, latest 7 days", "https://bitcoin-data.com", "Several metrics are delayed a week without a subscription", "Readings to 18 December"),
 ("bitcoin-data.com exchange reserve", "https://bitcoin-data.com", "Access refused", "Coin Metrics exchange supply"),
 ("US Treasury yield file", "https://home.treasury.gov", "Works, but FRED already covers the same yields", "FRED"),
 ("Bybit, OKX", "https://www.okx.com", "Both work; Binance already covers the same measures", "Binance"),
 ("X (Twitter) live feed", "https://x.com", "No feed connected; posts were found by web search", "Selected posts"),
]
A = lambda t, u, n="": [t, u, n]
READ = {
 "Used in the report": [ A("Cryptowisser: chip bill and Bitcoin", "https://www.cryptowisser.com/news/bitcoin-falls-below-48500-as-chip-export-bill-hits-asian-tech-stocks/"), A("The Block: Coinbase theft", "https://www.theblock.co/news/business/2026-12-26-coinbase-loses-86-million-more-than-last-quarters-operating-income-to-christmas-day-hack-onchain-data-457852"), A("CryptoQuant docs: bull-bear indicator", "https://docs.cryptoquant.com/v2/community/bitcoin-bull-bear-indicator"), A("CryptoQuant docs: metric definitions", "https://docs.cryptoquant.com/indicator-api/crypto.md"), A("Glassnode week 27, 2024: cost basis framework", "https://research.glassnode.com/the-week-onchain-week-27-2024/"), A("Token Terminal docs: metrics", "https://docs.tokenterminal.com/docs/metrics-1"),
  A("eth-labels: open wallet labels", "https://github.com/dawsbot/eth-labels"), A("etherscan-labels: open wallet labels", "https://github.com/brianleect/etherscan-labels"), A("MEV Blocker: public Ethereum node", "https://mevblocker.io"), A("PublicNode: public Ethereum node", "https://ethereum-rpc.publicnode.com"),
  A("TokenPost: FTX SOL to Wintermute", "https://www.tokenpost.com/news/investing/80997"), A("Crypto Economy: Wintermute ETH transfers", "https://crypto-economy.com/wintermute-transfers-160m-in-eth-as-ethereum-faces-key-resistance/"), A("The Block: tokenized assets in 2026", "https://theblock.co/newsletters/tokenization-briefing/2026-12-17-bitcoin-fell-32-tokenized-assets-grew-65-455688"), A("KuCoin: SKY emissions vote", "https://www.kucoin.com/news/flash/sky-token-rises-10-after-governance-vote-slows-staking-emissions-and-expands-usds-lending"), A("DEXTools: PUMP unlocks", "https://www.dextools.io/news/pump-fun-10b-pump-unlock-thin-solana-meme-market-june-2026"),
  A("Glassnode week 49: A Crisis of Faith", "https://research.glassnode.com/the-week-onchain-week-49-2026/"), A("Glassnode week 50: The Price of Money", "https://research.glassnode.com/the-week-onchain-week-50-2026/"), A("Glassnode week 51: Holiday Range", "https://research.glassnode.com/the-week-onchain-week-51-2026/"),
  A("Fed calendar and minutes dates", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"), A("Fed minutes, 8–9 December 2026", "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm"), A("investingLive: reaction to the Fed minutes", "https://investinglive.com/central-banks/fed-minutes-almost-all-participants-see-further-rate-hikes-as-appropriate/"), A("Raisin: December Fed decision", "https://www.raisin.com/en-us/news/fed-december-2026-rate-decision-2027-dot-plot-savings/"),
  A("Cointelegraph: trade truce rally", "https://cointelegraph.com/markets/bitcoin-asian-stocks-christmas-cheer-us-china-trade-truce"), A("Cointelegraph via TradingView: BIP-360 timeline", "https://www.tradingview.com/news/cointelegraph:30729863f094b:0-bitcoin-may-take-7-years-to-upgrade-to-post-quantum-bip-360-co-author/"),
  A("BeInCrypto: levels from Wintermute and Ali Martinez", "https://beincrypto.com/bitcoin-price-santa-rally-50000"), A("crypto.news: CryptoQuant on short-term holders", "https://crypto.news/why-is-bitcoin-price-up-today-anthropic-quantum/"),
  A("FXStreet: Bitfinex forecast", "https://www.fxstreet.com/cryptocurrencies/news/bitcoin-could-test-39-000-before-recovering-to-60-000-in-2027-bitfinex-202612150407"), A("Entry: Galaxy and Bernstein views", "https://entry.fi/blog/bitcoin-price-prediction-2027-bull-base-and-bear-scenarios-from-analysts"), A("Binance Square: CoinShares view", "https://www.binance.com/en/square/post/397807496296455"), A("CoinCodex: Ki Young Ju view", "https://coincodex.com/article/97274/bitcoin-price-prediction-2027/"),
  A("Investrade: week calendar", "https://investrade.com/weekly-event-calendar-12-27-2026-12-31-2026/"), A("LiteFinance: week calendar", "https://www.litefinance.org/blog/analysts-opinions/weekly-economic-calendar-for-28122026-03012027/"), A("Altcoin Buzz: options expiry", "https://www.altcoinbuzz.io/deribit-s-9-3b-bitcoin-options-expire-with-max-pain-at-60k"),
  A("TokenPost: HYPE team distribution", "https://www.tokenpost.com/news/business/81766"), A("DefiLlama: ENA unlock", "https://defillama.com/unlocks/ethena"), A("Yahoo Finance: Strategy purchases", "https://finance.yahoo.com/markets/crypto/articles/strategy-continues-buying-bitcoin-heading-142800884.html")],
 "Posts on X": [
  A("PlanB on realized price", "https://x.com/100trillionUSD/status/2128815226082517469"), A("Benjamin Cowen on balanced price", "https://x.com/benjamincowen/status/2128426995314803175"), A("Ki Young Ju on old coins moving", "https://x.com/ki_young_ju/status/2129450559799202099"), A("Ki Young Ju on the cryptography scare", "https://x.com/ki_young_ju/status/2128942821730329081"), A("Ki Young Ju on retail trading", "https://x.com/ki_young_ju/status/2130350480828276851"),
  A("Glassnode on fading spot buying", "https://x.com/glassnode/status/2131842254134198391"), A("Glassnode on the $52K sell wall", "https://x.com/glassnode/status/2130730027603861639"), A("Santiment on extreme fear", "https://x.com/SantimentData/status/2123814465015566434"), A("Alex Thorn on the 50-week average", "https://x.com/intangiblecoins/status/2119605439914475676"), A("Bitcoin.com News on liquidations", "https://x.com/BitcoinNews/status/2129600047125807615"), A("Cointelegraph on short liquidations", "https://x.com/Cointelegraph/status/2125998442384113993"), A("That Martini Guy on $50K", "https://x.com/MartiniGuyYT/status/2130674489184989259")],
 "Found in search, not checked in full": [
  A("CoinMarketCap: 24 December news", "https://coinmarketcap.com/academy/article/crypto-news-today-dec-24-2026"), A("TokenPost: ETF inflows", "https://tokenpost.com/news/investing/82202"), A("Coinpaper: annual ETF outflows", "https://coinpaper.com/41235/bitcoin-news-btc-rallies-5-despite-7-7-billion-in-annual-etf-outflows"), A("FinanceFeeds: Christmas Eve price", "https://financefeeds.com/bitcoin-price-today-near-49000-on-christmas-eve-with-19-8-million-back-into-etfs/"), A("Bitcoin Foundation: expiry preview", "https://bitcoinfoundation.org/news/analysis/bitcoins-christmas-comeback-50-000-within-reach-as-9-5-billion-options-expiry-looms/"),
  A("CryptoSlate: price level history", "https://cryptoslate.com/bitcoin-just-hit-a-price-level-where-previous-bear-markets-lasted-for-months/"), A("Crypto Daily: Glassnode target", "https://cryptodaily.co.uk/2026/12/glassnode-puts-a-36k-to-39k-target-on-bitcoin-for-the-coming-weeks"), A("Crypto Briefing: analyst consensus", "https://cryptobriefing.com/bitcoin-analyst-consensus-falls-54-bullish/"), A("CryptoNews.net: buyers near $43K", "https://cryptonews.net/news/bitcoin/33896551/"), A("AMBCrypto: 2027 rebound case", "https://ambcrypto.com/why-analysts-are-seeing-bitcoins-fall-to-45k-as-the-perfect-setup-to-2027s-rebound/"),
  A("Bondsavvy: Fed dot plot", "https://www.bondsavvy.com/fixed-income-investments-blog/fed-dot-plot"), A("Longbridge: reading the dot plot", "https://longbridge.com/en/academy/us-stocks/blog/how-to-read-the-fed-dot-plot-what-the-december-rate-decision-chart-shows-101829"), A("Il Sole 24 Ore: 24 December markets", "https://en.ilsole24ore.com/art/stock-market-latest-news-and-indices-thursday-24-december-2026-AJYHP9vC"), A("BOE Report: truce lifts stocks", "https://boereport.com/2026/12/24/us-china-trade-truce-lends-christmas-lift-to-stocks/"), A("Briefing.com: economic calendar", "https://www.briefing.com/calendars/economic?Filter=Week3"),
  A("Castle Labs: Hyperliquid revenue", "https://castlelabs.io/research/hyperliquid"), A("Castle Labs: revenue rankings", "https://castlelabs.io/research/crypto-revenue-rankings"), A("Castle Labs: options and futures", "https://castlelabs.io/research/bitcoin-options"), A("Token Terminal: fees by project", "https://tokenterminal.com/explorer/metrics/fees"), A("Crypto Briefing: Aave lending share", "https://cryptobriefing.com/aave-captures-72-percent-onchain-lending-revenue/"),
  A("CryptoRank: token unlocks", "https://cryptorank.io/token-unlock"), A("Tokenomist: ENA unlocks", "https://tokenomist.ai/ethena"), A("MrNasDog: January unlocks", "https://mrnasdog.com/token-unlocks/january-2027"), A("BTC Pulse: December unlocks", "https://btc-pulse.com/market/token-unlocks-december-2026/"), A("Hyperliquid Guide: HYPE unlocks", "https://hyperliquidguide.com/economic-calendar/token-unlocks"),
  A("Yahoo Finance: Arthur Hayes buys altcoins", "https://finance.yahoo.com/markets/crypto/articles/arthur-hayes-loads-uni-hype-083934789.html"), A("Cryptonews: HYPE and ENA bounce", "https://cryptonews.com/news/hype-ena-rally-zec-lags-crypto-bounce/"), A("PostQuantum: Bitcoin migration roadmap", "https://postquantum.com/quantum-threat-crypto/fixing-bitcoin-pqc-migration/"), A("Spark: BIP-360 explained", "https://www.spark.money/research/bitcoin-bip-360-quantum-resistant-address-format"), A("The Block: Strategy holdings", "https://www.theblock.co/news/business/2026-11-30-michael-saylor-strategy-buys-more-bitcoin-holdings-remain-underwater-447662")]}

def ago(s, d): s = s.dropna(); return s.loc[:s.index[-1]-pd.Timedelta(days=d)].iloc[-1]
def build():
    st = json.loads((ROOT/"data/status.json").read_text())["feeds"]; F = []
    for n, u, w, rx in FEEDS:
        m = {k: v for k, v in st.items() if re.match(rx, k)}; F.append([n, u, w, sum(v["ok"] for v in m.values()), len(m)])
    X = []
    def add(g, n, v, c, src, d): X.append([g, n, v, c, src, str(d)[:10]])
    pct = lambda s, d, p=1: f"{(s.dropna().iloc[-1]/ago(s, d)-1)*100:+.{p}f}%"
    m2 = fred("M2SL"); add("Liquidity", "US money supply (M2)", f"${m2.iloc[-1]/1e3:.1f}T", pct(m2, 365)+" in a year", "FRED", m2.index[-1])
    w = fred("WALCL"); add("Liquidity", "Fed balance sheet", f"${w.iloc[-1]/1e6:.2f}T", pct(w, 90)+" in 90 days", "FRED", w.index[-1])
    b = fred("WRESBAL"); add("Liquidity", "Bank reserves", f"${b.iloc[-1]/1e6:.2f}T", pct(b, 90)+" in 90 days", "FRED", b.index[-1])
    t = fred("WTREGEN"); add("Liquidity", "Treasury cash account", f"${t.iloc[-1]/1e3:.0f}B", pct(t, 90)+" in 90 days", "FRED", t.index[-1])
    r = fred("RRPONTSYD"); add("Liquidity", "Fed reverse repo", f"${r.iloc[-1]:.1f}B", "Close to empty", "FRED", r.index[-1])
    c = fred("ICSA"); add("Economy", "Weekly jobless claims", f"{c.iloc[-1]/1e3:.0f}K", f"{(c.iloc[-1]-ago(c, 90))/1e3:+.0f}K in 90 days", "FRED", c.index[-1])
    y = fred("PAYEMS"); add("Economy", "Jobs added, latest month", f"{y.iloc[-1]-y.iloc[-2]:+.0f}K", f"3-month average {(y.iloc[-1]-y.iloc[-4])/3:+.0f}K", "FRED", y.index[-1])
    q = fred("T10YIE"); add("Economy", "10-year expected inflation", f"{q.iloc[-1]:.2f}%", f"{q.iloc[-1]-ago(q, 90):+.2f} points in 90 days", "FRED", q.index[-1])
    for k, n in (("mstr", "Strategy (MSTR) shares"), ("coin", "Coinbase (COIN) shares"), ("ibit", "BlackRock Bitcoin ETF (IBIT)")):
        s = yahoo(k); add("Crypto stocks", n, f"${s.iloc[-1]:.2f}", pct(s, 365, 0)+" in a year", "Yahoo Finance", s.index[-1])
    add("Crypto stocks", "Strategy Bitcoin holdings", "855,000 BTC", "Average cost about $75,340", "Yahoo Finance article", "2026-12-21")
    e = pd.DataFrame(J("cm_eth.json")); s = pd.Series(pd.to_numeric(e.CapMVRVCur, errors="coerce").values, pd.to_datetime(e.time).dt.tz_localize(None)).dropna(); add("On-chain", "Ethereum MVRV", f"{s.iloc[-1]:.2f}", f"Lower on {(s < s.iloc[-1]).mean()*100:.0f}% of days since 2016", "Coin Metrics", s.index[-1])
    for f, k, n in (("sth-sopr", "sthSopr", "Recent buyers' SOPR"), ("puell-multiple", "puellMultiple", "Puell multiple (bitcoin-data.com)"), ("reserve-risk", "reserveRisk", "Reserve risk")):
        s = bgeo(f, k); h = s.loc["2013":]; add("On-chain", n, f"{s.iloc[-1]:.5f}" if s.iloc[-1] < .01 else f"{s.iloc[-1]:.2f}", "Lower on "+(f"{(h < h.iloc[-1]).mean()*100:.0f}%" if (h < h.iloc[-1]).mean() >= .01 else "under 1%")+" of days since December 2022", "bitcoin-data.com", s.index[-1])
    f = J("mempool_fees.json"); now = json.loads((ROOT/"data/report.json").read_text())["generated"][:10]; add("On-chain", "Fast transaction fee", f"{f['fastestFee']} sat/vB", "Low demand for block space", "mempool.space", now)
    v = J("llama_tvl.json"); s = pd.Series([x["tvl"] for x in v], pd.to_datetime([x["date"] for x in v], unit="s")); add("DeFi", "Value locked in DeFi", f"${s.iloc[-1]/1e9:.0f}B", pct(s, 30)+" in 30 days", "DefiLlama", s.index[-1])
    for g, n in (("llama_dex.json", "DEX trading volume, 30 days"), ("llama_rev.json", "All protocol revenue, 30 days")):
        d = J(g); p = d.get("change_1m"); add("DeFi", n, f"${d['total30d']/1e9:.1f}B", f"{p:+.1f}% on the month before" if p is not None else "", "DefiLlama", now)
    tr = J("cg_trending.json")["coins"][:6]; add("Attention", "Trending searches", ", ".join(x["item"]["symbol"].upper() for x in tr), "Attention, not quality", "CoinGecko", now)
    hk = next((e for e in J("polymarket_fed.json")["events"] if e["title"] == "How many Fed rate hikes in 2027?"), None)
    if hk: o = {m["groupItemTitle"]: float(json.loads(m["outcomePrices"])[0]) for m in hk["markets"]}; k = max(o, key=o.get); add("Market odds", "Fed hikes in 2027, most likely", k, f"{o[k]*100:.0f}% chance", "Polymarket", now)
    return dict(feeds=F, blocked=BLOCKED, read=READ, extra=X)
if __name__ == "__main__":
    d = build(); print(*d["extra"], *[x[:1]+x[3:] for x in d["feeds"]], sep="\n")
