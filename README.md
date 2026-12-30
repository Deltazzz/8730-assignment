# SmartCentres REIT data pipeline

Collects market, interest-rate and company-filing data, cleans and validates it, loads a SQLite database, and compares SmartCentres REIT (TSX: SRU.UN) with six Canadian retail REITs.

## Set up and run

Tested with Python 3.15. In PowerShell, from this folder:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt
.venv\Scripts\python run_pipeline.py
.venv\Scripts\python -m pytest -q
```

The run uses the saved data in `data/raw/`. Add `--refresh` to download it again; results may then differ slightly if a source has revised its data.

## Database

The run creates `data/smartreit.db`. Open it with DB Browser for SQLite, or connect Power BI or Tableau through a SQLite ODBC driver. No login is needed. The schema is in `sql/schema_sqlite.sql` and the analysis views are in `sql/views.sql`.

## Layout

| Path | Contents |
|---|---|
| `run_pipeline.py` | Runs the four steps |
| `src/config.py` | Securities, dates, sources and filing patterns |
| `src/acquire.py` | Downloads five datasets into `data/raw/` |
| `src/prepare.py` | Cleans, corrects and validates into `data/processed/` |
| `src/load.py` | Creates and loads the database |
| `src/analyze.py` | Writes tables and charts to `analysis/output/` |
| `sql/` | Schema and views |
| `tests/` | Automated tests |

## Data sources

Bank of Canada Valet API, Yahoo Finance (through yfinance), WOWA.ca, and the Q3 2026 reports of seven REITs. `data/raw/manifest.json` records when each file was retrieved. `data/raw/filing_metrics.csv` gives the web address, PDF page and source line for every filing figure.
