"""Step 1: download raw data from five sources and record where each file came from."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from pypdf import PdfReader

from . import config as c

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; student-research-pipeline)"}


def fetch(url):
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    return r


def yahoo_prices():
    end = (pd.Timestamp(c.AS_OF) + timedelta(days=1)).strftime("%Y-%m-%d")  # end is exclusive
    frames = []
    for ticker, (symbol, *_) in c.SECURITIES.items():
        h = yf.Ticker(symbol).history(start=c.START, end=end, auto_adjust=False)
        if h.empty:
            raise RuntimeError(f"No prices returned for {symbol}")
        h = h.reset_index()
        frames.append(pd.DataFrame({
            "ticker": ticker, "date": h["Date"].dt.strftime("%Y-%m-%d"), "close_yahoo": h["Close"],
            "volume": h["Volume"], "distribution": h["Dividends"], "split_ratio": h["Stock Splits"]}))
    return pd.concat(frames)


def yahoo_annual():
    rows = []
    for ticker in c.REITS:
        y = yf.Ticker(c.SECURITIES[ticker][0])
        for metric, (statement, line) in c.ANNUAL_ITEMS.items():
            table = getattr(y, statement)
            if line not in table.index:
                continue
            for period, value in table.loc[line].items():
                rows.append((ticker, period.strftime("%Y-%m-%d"), metric, value))
    return pd.DataFrame(rows, columns=["ticker", "period_end", "metric", "value"])


def boc_rates():
    rows = []
    for series in c.RATE_SERIES:
        data = fetch(c.VALET_URL.format(series=series, start=c.START, end=c.AS_OF)).json()
        rows += [(series, o["d"], o[series].get("v")) for o in data["observations"] if series in o]
    return pd.DataFrame(rows, columns=["series", "date", "value"])


def wowa_table():
    """Scrape the REIT comparison table. Values stay as printed text; cleaning happens later."""
    soup = BeautifulSoup(fetch(c.WOWA_URL).text, "html.parser")
    text = soup.get_text(" ")
    stamp = re.search(r"Data as of ([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if not stamp or pd.Timestamp(stamp.group(1)) != pd.Timestamp(c.WOWA_DATE):
        raise RuntimeError("WOWA table date changed. Review WOWA_DATE before using it.")
    rows = []
    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ").split()) for td in tr.find_all("td")]
        if len(cells) == 6 and re.search(r"[.-]UN", cells[1]):
            rows.append(cells)
    if len(rows) < 20:
        raise RuntimeError("WOWA table layout changed.")
    return pd.DataFrame(rows, columns=["name", "ticker", "segment", "price", "market_cap", "yield"])


def extract_metrics(ticker, pages):
    """First matching line per metric, with page number and text kept as evidence."""
    rows = []
    for metric, pattern in c.FILING_PATTERNS[ticker].items():
        hit = None
        for page_no, text in enumerate(pages, 1):
            for line in text.split("\n"):
                line = " ".join(line.split())
                m = re.search(pattern, line)
                if m:
                    hit = (ticker, c.PERIOD_END, metric, m.group(1).replace(",", ""), page_no, line[:240], c.FILING_URLS[ticker])
                    break
            if hit:
                break
        if not hit:
            raise RuntimeError(f"{ticker}: metric {metric} not found in filing")
        rows.append(hit)
    return rows


def filing_metrics():
    c.FILINGS.mkdir(parents=True, exist_ok=True)
    rows = []
    for ticker, url in c.FILING_URLS.items():
        path = c.FILINGS / f"{ticker.replace('.', '_')}_2026Q3.pdf"
        if not path.exists():
            path.write_bytes(fetch(url).content)
        rows += extract_metrics(ticker, [p.extract_text() for p in PdfReader(path).pages])
    return pd.DataFrame(rows, columns=["ticker", "period_end", "metric", "value", "pdf_page", "evidence", "source_url"])


SOURCES = {
    "prices.csv": (yahoo_prices, "Yahoo Finance via yfinance", "https://pypi.org/project/yfinance/"),
    "annual_financials.csv": (yahoo_annual, "Yahoo Finance via yfinance", "https://pypi.org/project/yfinance/"),
    "boc_rates.csv": (boc_rates, "Bank of Canada Valet API", "https://www.bankofcanada.ca/valet/docs"),
    "wowa_reits.csv": (wowa_table, "WOWA.ca web page (scraped)", c.WOWA_URL),
    "filing_metrics.csv": (filing_metrics, "REIT Q3 2026 reports (PDF)", "see source_url column"),
}


def run():
    c.RAW.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, (func, source, url) in SOURCES.items():
        df = func()
        path = c.RAW / name
        df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
        manifest.append({"file": name, "source": source, "url": url, "rows": len(df),
                         "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        print(f"  {name}: {len(df):,} rows")
    (c.RAW / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
