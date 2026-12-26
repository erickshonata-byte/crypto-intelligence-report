# Crypto Intelligence Report

Website: https://erickshonata-byte.github.io/crypto-intelligence-report/

Weekly Bitcoin and crypto research from public data. Open `index.html` to read it on your computer. It works offline.
Each section has its own page, and the pages share the files in `assets/`.

To refresh the numbers, double-click `Update report.bat` (about 8 minutes, needs Python with pandas and numpy).
It updates prices, charts, forecasts, odds and tables. It does not rewrite the commentary, trade levels, calendar or news,
which are dated 25 December 2026 and live in `pipeline/template.html`. The report shows a notice when they are out of date.

- `pipeline/fetch.py` downloads the public data (no API keys)
- `pipeline/lab.py` tests which signals have predicted Bitcoin
- `pipeline/analyze.py` runs the forecast and trade odds
- `pipeline/alpha.py` measures what moves crypto and ranks tokens by value
- `pipeline/wallets.py` tracks trading-firm wallets on Ethereum and keeps a history in `data/wallet_history.json`
- `pipeline/labels.py` rebuilds the wallet labels, only needed if you want newer ones
- `pipeline/sources.py` holds the source directory and extra readings
- `pipeline/cycle.py` tests the four-year cycle against the US yield curve
- `pipeline/signals.py` rebuilds and tests signals in the style of CryptoQuant, Glassnode and Token Terminal
- `pipeline/focus.py` updates LIT, PONS and MORPHO, and checks whether LIT launch wallets have moved
- `pipeline/build.py` creates all the pages from `pipeline/template.html`
- `data/status.json` lists which feeds worked on the last run

Updating on your computer does not change the website until you commit and push the new files.

Wallet labels in `data/labels.json` are derived from [eth-labels](https://github.com/dawsbot/eth-labels) and
[etherscan-labels](https://github.com/brianleect/etherscan-labels), both MIT licensed. Market data belongs to its providers.

General research, not personal financial advice.
