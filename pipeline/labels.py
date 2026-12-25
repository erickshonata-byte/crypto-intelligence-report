"""Rebuild data/labels.json from two open copies of Etherscan's address tags: labels.py accounts.csv combinedAllLabels.json"""
import csv, json, re, sys, collections
from pathlib import Path
ex = re.compile(r'^(Binance|Coinbase|Kraken|OKX|OKEx|Bybit|KuCoin|Gate\.io|Bitfinex|HTX|Huobi|Crypto\.com|Gemini|Bitstamp|Deribit|MEXC|Bitget|Upbit|Robinhood)\b', re.I)
mm = re.compile(r'^(Wintermute|Jump Trading|Galaxy Digital|Cumberland|DWF ?Labs|Amber Group|FalconX|GSR|B2C2|Flow Traders|Abraxas|Alameda Research|FTX)\b', re.I)
E, M = {}, {}
def add(a, n):
    a = a.lower(); n = n.strip()
    if re.search(r'token|deployer|proxy|contract|exploiter|gnosis|wbtc|nft|: ?usd|staking|controller', n, re.I): return
    if mm.match(n): M.setdefault(a, n)
    elif (m := ex.match(n)): E.setdefault(a, m[1].replace('OKEx', 'OKX').replace('Huobi', 'HTX'))
for r in csv.reader(open(sys.argv[1], encoding='utf8')):
    if len(r) > 3 and r[1] == '1': add(r[0], r[3])
for a, v in json.load(open(sys.argv[2], encoding='utf8')).items(): add(a, v.get('name') or '')
json.dump(dict(exchanges=E, firms=M, source=["github.com/dawsbot/eth-labels", "github.com/brianleect/etherscan-labels"]), open(Path(__file__).resolve().parent.parent/'data/labels.json', 'w'))
print(len(E), 'exchange wallets', len(M), 'firm wallets', collections.Counter(re.split(r'[:\d]', v)[0].strip() for v in M.values()))
