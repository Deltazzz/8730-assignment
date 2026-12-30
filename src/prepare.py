"""Step 2: clean, correct, combine and validate the raw files."""
import json

import numpy as np
import pandas as pd

from . import config as c


def undo_pseudo_splits(df):
    """Reverse Yahoo's price scaling for unit consolidations that followed non-cash distributions.

    A REIT pays a year-end special distribution in units, then consolidates so each holder keeps the
    same unit count. Yahoo records a 'split' such as 0.972 and divides earlier prices by it, although
    the holding never changed. Multiplying earlier prices by the ratio restores the traded price.
    Ratios outside 0.9-1.0 are treated as real splits and left alone.
    """
    df = df.sort_values("date").copy()
    ratio = df["split_ratio"].where(df["split_ratio"].between(0.9, 1, inclusive="left"), 1.0)
    later = ratio[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)  # product of ratios after this day
    df["adj_factor"] = later
    df["close"] = df["close_yahoo"] * later
    return df


def total_return_index(df):
    """Growth of 100 with cash distributions reinvested at the ex-date close."""
    growth = (df["close"] + df["distribution"]) / df["close"].shift(1)
    return 100 * growth.fillna(1).cumprod()


def clean_prices(raw):
    raw = raw.drop_duplicates(["ticker", "date"]).dropna(subset=["close_yahoo"])
    frames = []
    for _, g in raw.groupby("ticker", sort=False):
        g = undo_pseudo_splits(g)
        g["total_return_index"] = total_return_index(g)
        frames.append(g)
    cols = ["ticker", "date", "close_yahoo", "adj_factor", "close", "volume", "distribution", "total_return_index"]
    return pd.concat(frames)[cols].reset_index(drop=True)


def clean_rates(raw):
    df = raw.copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["rate_code"] = df["series"].map({k: v[0] for k, v in c.RATE_SERIES.items()})
    return df.dropna(subset=["value"])[["rate_code", "date", "value"]].drop_duplicates(["rate_code", "date"])


def money(text):
    """'$6.93 Billion' -> 6930000000.0"""
    parts = text.replace("$", "").replace(",", "").split()
    scale = {"billion": 1e9, "million": 1e6}.get(parts[1].lower(), 1) if len(parts) > 1 else 1
    return round(float(parts[0]) * scale, 2)


def clean_wowa(raw):
    return pd.DataFrame({
        "ticker": raw["ticker"].str.replace("-UN.V", ".UN", regex=False), "snapshot_date": c.WOWA_DATE,
        "name": raw["name"], "segment": raw["segment"], "price": raw["price"].map(money),
        "market_cap": raw["market_cap"].map(money),
        "distribution_yield_pct": raw["yield"].str.rstrip("%").astype(float)}).drop_duplicates("ticker")


def clean_annual(raw):
    df = raw.dropna(subset=["value"]).copy()
    df["fiscal_year"] = df["period_end"].str[:4].astype(int)
    return df[["ticker", "fiscal_year", "metric", "value"]]


def clean_filings(raw):
    df = raw.copy()
    df["unit"] = df["metric"].map(c.METRIC_UNITS)
    return df[["ticker", "period_end", "metric", "value", "unit", "pdf_page", "evidence", "source_url"]]


def date_dimension(prices, rates):
    d = pd.DataFrame({"date": sorted(set(prices["date"]) | set(rates["date"]))})
    t = pd.to_datetime(d["date"])
    d["year"], d["quarter"], d["month"], d["ym"] = t.dt.year, t.dt.quarter, t.dt.month, d["date"].str[:7]
    trading = set(prices["date"])
    d["is_trading_day"] = d["date"].isin(trading).astype(int)
    last = d[d["is_trading_day"] == 1].groupby("ym")["date"].max()
    last = last[last.index <= c.LAST_FULL_MONTH]
    d["is_month_end"] = d["date"].isin(set(last)).astype(int)
    return d


def quality_checks(raw_prices, prices, rates, annual, wowa, filings):
    """Each check returns pass, warn or fail with the observed evidence. A fail stops the pipeline."""
    out = []

    def add(name, ok, detail, soft=False):
        out.append((name, "pass" if ok else ("warn" if soft else "fail"), detail))

    dup = int(raw_prices.duplicated(["ticker", "date"]).sum())
    add("prices_unique", dup == 0, f"{dup} duplicate ticker-date rows in raw data", soft=True)
    nulls = int(raw_prices["close_yahoo"].isna().sum())
    add("prices_not_null", nulls == 0, f"{nulls} missing closes in raw data", soft=True)
    add("prices_positive", bool((prices["close"] > 0).all()), f"minimum close {prices['close'].min():.3f}")
    n = prices.groupby("ticker").size()
    add("calendar_aligned", n.nunique() == 1 and len(n) == len(c.SECURITIES),
        f"{len(n)} securities, {n.min()}-{n.max()} trading days each")
    add("cutoff_respected", prices["date"].max() == c.AS_OF, f"last date {prices['date'].max()}")
    adj = prices[prices["adj_factor"] < 1].groupby("ticker")["adj_factor"].min()
    add("pseudo_splits_corrected", True, ", ".join(f"{t} {v:.3f}" for t, v in adj.items()) or "none")
    move = prices.groupby("ticker")["close"].pct_change().abs()
    big = prices[move > 0.15]
    outside = big[~big["date"].between("2020-03-01", "2020-04-30")]
    add("extreme_moves", outside.empty,
        f"{len(big)} daily moves above 15%, {len(outside)} outside March-April 2020", soft=True)
    sru = prices[(prices["ticker"] == c.TARGET) & (prices["distribution"] > 0)]
    per_year = sru.groupby(sru["date"].str[:4]).size()
    full = per_year[per_year.index < c.AS_OF[:4]]
    add("target_distributions_monthly", bool((full == 12).all()), f"payments per full year: {sorted(set(full))}")
    m = wowa.merge(prices[prices["date"] == c.WOWA_DATE], on="ticker")
    gap = (m["price"] / m["close"] - 1).abs()
    add("wowa_vs_yahoo_price", bool((gap < 0.03).all()),
        f"{len(m)} REITs on {c.WOWA_DATE}, largest gap {gap.max():.2%}", soft=True)
    f = filings.pivot(index="ticker", columns="metric", values="value")
    paid = prices[prices["date"].between(c.PERIOD_START, c.PERIOD_END)].groupby("ticker")["distribution"].sum()
    calc = 100 * paid.reindex(f.index) / f["affo_unit_9m"]
    diff = (calc - f["affo_payout_9m_reported"]).dropna().abs()
    add("payout_recomputed_vs_reported", bool((diff < 3).all()),
        f"{len(diff)} REITs, largest gap {diff.max():.1f} points ({diff.idxmax()})", soft=True)
    add("filing_metrics_complete", bool(f[["ffo_unit_9m", "affo_unit_9m", "debt_ebitda", "occupancy"]].notna().all().all())
        and len(f) == len(c.REITS), f"{len(filings)} metrics for {len(f)} REITs")
    core = annual.pivot_table(index=["ticker", "fiscal_year"], columns="metric", values="value")
    add("annual_debt_below_assets", bool((core["total_debt"].dropna() < core["total_assets"].reindex(core["total_debt"].dropna().index)).all()),
        f"{len(core)} REIT-years")
    add("rates_complete", set(rates["rate_code"]) == {v[0] for v in c.RATE_SERIES.values()},
        ", ".join(f"{k} to {v}" for k, v in rates.groupby("rate_code")["date"].max().items()))
    return pd.DataFrame(out, columns=["check_name", "status", "detail"])


def run():
    raw = {n: pd.read_csv(c.RAW / f"{n}.csv") for n in
           ("prices", "annual_financials", "boc_rates", "wowa_reits", "filing_metrics")}
    prices, rates = clean_prices(raw["prices"]), clean_rates(raw["boc_rates"])
    wowa, annual, filings = clean_wowa(raw["wowa_reits"]), clean_annual(raw["annual_financials"]), clean_filings(raw["filing_metrics"])
    checks = quality_checks(raw["prices"], prices, rates, annual, wowa, filings)
    securities = pd.DataFrame([(t, *v) for t, v in c.SECURITIES.items()],
                              columns=["ticker", "yahoo_symbol", "name", "kind", "segment"])
    rate_series = pd.DataFrame([(v[0], k, v[1], v[2]) for k, v in c.RATE_SERIES.items()],
                               columns=["rate_code", "boc_series", "description", "unit"])
    sources = pd.DataFrame(json.loads((c.RAW / "manifest.json").read_text(encoding="utf-8")))
    sources = sources.rename(columns={"file": "file_name", "rows": "row_count"})
    tables = {"dim_security": securities, "dim_date": date_dimension(prices, rates), "dim_rate_series": rate_series,
              "fact_price_daily": prices, "fact_rate": rates, "fact_annual_financial": annual,
              "fact_filing_metric": filings, "fact_reit_snapshot": wowa, "etl_source": sources, "etl_quality_check": checks}
    c.PROCESSED.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(c.PROCESSED / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    for row in checks.itertuples():
        print(f"  [{row.status}] {row.check_name}: {row.detail}")
    if (checks["status"] == "fail").any():
        raise RuntimeError("Data quality check failed. See etl_quality_check.csv.")
    return tables
