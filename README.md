# Copperline

Copperline is an Electron desktop app for comparing stocks with NVIDIA, AMD, and SPY as the starting view. Choose companies from the built-in Top 100 list, save favorites, compare returns and risk measures, read recent headlines, and explore price moves with Scout, the animated turtle companion. Prices and headlines come from Yahoo Finance through yfinance. Copperline is for learning and is not financial advice.

## Run the desktop app

1. Install Node.js 20 or newer.
2. Open a terminal in the `electron` folder.
3. Install dependencies and launch Copperline:

   ```sh
   npm install
   npm start
   ```

Keep an internet connection available for Yahoo Finance data. The app uses the latest available trading-day close, so weekends and market holidays are handled naturally. Data is cached for five minutes. If data cannot be loaded, Copperline shows a message and you can retry with Refresh.

## Use Copperline

Each panel shows the latest close, daily move, period returns, a price chart with 50-day and 200-day averages, a plain-English explanation, and recent headlines when available. Use the range buttons to change the analysis period. Auto refresh can be enabled for five-minute updates. Export report saves a text report and a CSV of calculated metrics to a location you choose.

Use **Add / change** on either panel to open the searchable company picker. Search by company name or ticker, or turn on **Show favorites only**. Press the star on a panel to save or remove that company from favorites. Use **Swap** to switch the panels. Copperline remembers your selected companies and favorites between launches.

Click a day on either stock chart to open Scout with details for that date, trend clues, and nearby headlines when available. Scout answers using prices and headline titles already loaded by Copperline; it does not read full articles or establish that a headline caused a price move.

Use **Top 100 companies** to search the CompaniesMarketCap snapshot and open a company chart. Prices load when you open a company. Some symbols may not be supported by Yahoo Finance and will show an unavailable message. Company ranks are a snapshot; prices load separately.

Click the Copperline logo in the top-left corner to view the logo artwork larger.

## Build a desktop release

Create releases on native platform runners so the bundled Python data service matches the target operating system. The Python service is packaged inside the Electron app and is not a separate user-facing version.

- macOS: install Python 3.12, install the packages in the repository's `requirements.txt` plus PyInstaller, then run `npm ci`, `npm run build:python`, and `npm run dist:mac` from `electron`.
- Windows: install Python 3.12, install the packages in the repository's `requirements.txt` plus PyInstaller, then run `npm ci`, `npm run build:python:win`, and `npm run dist:win` from `electron`.

Installers and ZIP archives are written to `electron/release`. GitHub Actions can build Apple Silicon macOS, Intel macOS, and Windows x64 releases when manually dispatched, when a `v*` tag is pushed, or when the `codex/copperline-electron` branch is pushed. The workflow launches each packaged app and checks core dashboard controls, bundled images, and Scout service communication before uploading artifacts.
