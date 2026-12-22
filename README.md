# Copperline (NVDA and AMD)

Copperline is a small Windows desktop dashboard for comparing two companies. It starts with NVIDIA and AMD, and each central tracker can be changed to a company from the Top 100 list. It also compares both stocks with SPY, an ETF that follows the S&P 500. Prices and headlines come from Yahoo Finance through yfinance. The app is for learning and is not financial advice.

## Start the app

1. Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/windows/). During setup, select **Add Python to PATH**.
2. Keep an internet connection available for Yahoo Finance data.
3. Double-click **run.bat** in this folder. It installs the listed packages if needed and opens the dashboard.

The first start may take a little longer while packages install. If Windows asks which app should open the batch file, choose Command Prompt. The app uses the last available trading-day close, so weekends and market holidays are handled naturally. Data is cached for five minutes. If Yahoo Finance has no data or the internet is unavailable, a friendly message appears and you can retry with Refresh.

## Using the dashboard

Each panel shows the latest close, its daily move, return periods, a price chart with 50-day and 200-day averages, a plain-English explanation, and recent headlines when available. Use the range buttons to change the analysis period. Auto refresh can be enabled for five-minute updates. Export report saves a text report and a CSV of calculated metrics to a folder you choose.

Use **Add / change** on either panel to open the searchable company picker. Search by company name or ticker, or turn on **Show favorites only**. Press the star on a panel to save or remove that company from favorites. Use **Swap** between the panels to switch their positions. Copperline remembers your two selected companies and favorites for the next launch, and loads new histories in the background.

Click the Copperline logo in the top-left corner to open a larger view of the logo artwork.

Hover over a day on either stock chart to see its close and daily move. Click a day to open Scout, the animated turtle companion, with details for that date, trend clues, and nearby headlines when available. Scout's chatbox answers from the prices and headline titles already loaded by Copperline; it does not read full articles or prove that a headline caused a move.

Use **Top 100 companies** to search the CompaniesMarketCap snapshot and open a company for its own price chart. Copperline loads just the company you open, which keeps the catalogue responsive. Some entries in the source list or exchange symbols may not be supported by Yahoo Finance; those show a friendly unavailable message. The catalogue ranks are a snapshot, while prices load separately from Yahoo Finance.

## Run the calculation tests

Open Command Prompt in this folder and run:

```text
py -3 -m pytest
```

If `py` is not available, use `python -m pytest`.

## Optional single-file app

PyInstaller can bundle the app after installing the requirements:

```text
py -3 -m pip install pyinstaller
py -3 -m PyInstaller --onefile --windowed --name Copperline --add-data "assets/turtle_companion.gif;assets" --add-data "assets/copperline_logo.png;assets" main.py
```

The executable will be in the `dist` folder. Python and required packages must still be available while building it.

## Electron desktop build (Windows and macOS)

The Electron version keeps the Python data and analysis service bundled with the desktop UI. Build each platform on its native runner so PyInstaller produces the correct service executable:

- macOS: create a Python 3.12 virtual environment, install `requirements.txt` and `pyinstaller`, run `npm ci` in `electron`, then run `npm run build:python` and `npm run dist:mac`.
- Windows: create a Python 3.12 virtual environment, install `requirements.txt` and `pyinstaller`, run `npm ci` in `electron`, then run `npm run build:python:win` and `npm run dist:win`.

Installers and ZIP archives are written to `electron/release`. The GitHub Actions workflow in `.github/workflows/desktop-build.yml` builds Apple Silicon macOS, Intel macOS, and Windows x64 artifacts on native runners when dispatched manually, when a `v*` tag is pushed, or when the `codex/copperline-electron` branch is pushed. Each runner launches its packaged app and checks the catalogue, favorites, search, range controls, bundled images, and Scout service IPC before uploading artifacts.
