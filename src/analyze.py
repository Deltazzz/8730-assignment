"""Step 4: read the database, compute the investor analysis, and write tables, charts and results.json."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sqlalchemy import create_engine

from . import config as c

BLUE, ORANGE, GRAY, INK, MUTED = "#257de0", "#f47230", "#b8b8b8", "#191919", "#666666"
# metric: (group, higher is better)
SCORE_METRICS = {
    "distribution_yield": ("value", True), "price_to_ffo": ("value", False),
    "affo_payout": ("income safety", False), "distribution_growth_since_2018": ("income safety", True),
    "debt_ebitda": ("balance sheet", False), "interest_coverage": ("balance sheet", True),
    "occupancy": ("operations", True), "spnoi_growth_9m": ("operations", True),
}
PROFILES = {
    "balanced": {"value": 1, "income safety": 1, "balance sheet": 1, "operations": 1},
    "value and yield": {"value": 3, "income safety": 1, "balance sheet": 1, "operations": 1},
    "safety first": {"value": 1, "income safety": 2, "balance sheet": 2, "operations": 1},
}


def cagr(series, years):
    """Annualised growth over the window ending at the last observation."""
    end = series.index[-1]
    start = series[:end - pd.DateOffset(years=years)]
    return (series.iloc[-1] / start.iloc[-1]) ** (1 / years) - 1


def max_drawdown(series):
    return (series / series.cummax() - 1).min()


def ols(y, x):
    """Least squares with an intercept. Returns coefficients, t statistics and R squared."""
    X = np.column_stack([np.ones(len(x)), x])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    cov = resid @ resid / (len(y) - X.shape[1]) * np.linalg.inv(X.T @ X)
    return beta, beta / np.sqrt(np.diag(cov)), 1 - resid @ resid / ((y - y.mean()) ** 2).sum()


def performance(tri, month_tri, rate_month):
    monthly = month_tri.pct_change()
    d10 = rate_month.reindex(monthly.index).diff()
    rows = {}
    for t in tri.columns:
        row = {f"return_{y}y": cagr(tri[t], y) for y in (1, 3, 5, 10)}
        row["volatility"] = monthly[t].std() * np.sqrt(12)
        row["max_drawdown"] = max_drawdown(tri[t])
        if t != "XIU":
            d = pd.concat([monthly[t], monthly["XIU"], d10], axis=1).dropna().to_numpy()
            b, tstat, r2 = ols(d[:, 0], d[:, 1:])
            row.update(beta=b[1], rate_sensitivity=b[2], rate_t=tstat[2], r2=r2, months=len(d))
        rows[t] = row
    return pd.DataFrame(rows).T


def valuation(peers, dist):
    p = peers.set_index("ticker").copy()
    p["distribution_yield"] = 100 * 12 * p["last_distribution"] / p["close"]
    p["price_to_ffo"] = p["close"] / (p["ffo_unit_9m"] * 12 / 9)
    p["price_to_nav"] = p["close"] / p["nav_unit"]
    p["ffo_payout"] = 100 * p["distributions_9m"] / p["ffo_unit_9m"]
    p["affo_payout"] = 100 * p["distributions_9m"] / p["affo_unit_9m"]
    # 2018 is the last year before any peer cut, paid a special, or changed payment frequency.
    old = dist[dist["date"].str[:4] == "2018"].groupby("ticker")["distribution"].sum()
    p["distribution_growth_since_2018"] = 100 * ((12 * p["last_distribution"] / old.reindex(p.index)) ** (1 / 8) - 1)
    return p


def scorecard(val):
    """Average percentile rank (0-100, higher is better) by group, then weighted by profile."""
    ranks = pd.DataFrame({m: (val[m].rank(ascending=up) - 1) / (val[m].count() - 1) * 100
                          for m, (_, up) in SCORE_METRICS.items()})
    groups = pd.DataFrame({g: ranks[[m for m, v in SCORE_METRICS.items() if v[0] == g]].mean(axis=1)
                           for g in PROFILES["balanced"]})
    for name, w in PROFILES.items():
        weights = pd.Series(w)
        groups[name] = groups[weights.index].mul(weights).sum(axis=1) / weights.sum()
    return groups


def spread_scenarios(annual_distribution, y10, spread):
    """Price at which the unit would yield the 10-year rate plus a historical spread."""
    return pd.DataFrame({f"spread_{name}": {f"{y10 + s:.2f}": annual_distribution / ((y10 + s + q) / 100)
                         for s in (-1, -0.5, 0, 0.5, 1)}
                         for name, q in spread.quantile([.25, .5, .75]).rename({.25: "p25", .5: "median", .75: "p75"}).items()})


def refinancing_stress(debt, units, affo_unit, dist_unit, shocks=(0, 0.5, 1.0, 1.5)):
    """AFFO payout if all debt repriced by each shock with no growth in rental income."""
    rows = [(s, debt * s / 100 / units, affo_unit - debt * s / 100 / units) for s in shocks]
    df = pd.DataFrame(rows, columns=["rate_shock_pct", "cost_per_unit", "affo_per_unit"])
    df["affo_payout"] = 100 * dist_unit / df["affo_per_unit"]
    return df


def style(ax, title, ylabel=None):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK, pad=12)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#d0d0d0")
    ax.tick_params(colors=MUTED, length=0, labelsize=9)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=9)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(c.OUTPUT / name, dpi=170, facecolor="white")
    plt.close(fig)


def ranked_bar(ax, s, title, fmt):
    s = s.dropna().sort_values()
    ax.barh(s.index, s, height=0.6, color=[BLUE if t == c.TARGET else GRAY for t in s.index])
    for i, v in enumerate(s):
        ax.text(v + s.max() * 0.015, i, fmt.format(v), va="center", fontsize=9, color=INK)
    style(ax, title)
    ax.set_xticks([])
    ax.set_xlim(0, s.max() * 1.16)


def charts(tri, val, spread, scores, real):
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    ends = {}
    for t, col, label in (("XIU", GRAY, "TSX 60 ETF"), ("XRE", ORANGE, "REIT sector ETF"), (c.TARGET, BLUE, "SmartCentres")):
        ax.plot(tri.index, tri[t], color=col, lw=2 if t == c.TARGET else 1.5)
        ends[t] = (tri[t].iloc[-1], label)
    placed = []
    for t, (y, label) in sorted(ends.items(), key=lambda kv: kv[1][0]):
        y_text = max(y, placed[-1] + 16) if placed else y
        placed.append(y_text)
        ax.annotate(f"{label} {y:.0f}", (tri.index[-1], y), xytext=(tri.index[-1] + pd.Timedelta(days=50), y_text),
                    va="center", fontsize=9, color=INK)
    ax.set_xlim(tri.index[0], tri.index[-1] + pd.Timedelta(days=950))
    ax.set_xticks([pd.Timestamp(f"{y}-01-01") for y in range(2016, 2027, 2)], range(2016, 2027, 2))
    ax.grid(axis="y", color="#ececec", lw=0.8)
    style(ax, "Total return with distributions reinvested (January 4, 2016 = 100)", "Index")
    save(fig, "01_total_return.png")

    fig, axes = plt.subplots(2, 2, figsize=(9, 6.4))
    for ax, (m, title, fmt) in zip(axes.flat, (
            ("distribution_yield", "Distribution yield", "{:.1f}%"), ("price_to_ffo", "Price / annualised FFO", "{:.1f}x"),
            ("affo_payout", "Distributions / AFFO, nine months", "{:.0f}%"), ("debt_ebitda", "Debt / EBITDA (company definitions)", "{:.1f}x"))):
        ranked_bar(ax, val[m], title, fmt)
    save(fig, "02_peer_comparison.png")

    fig, ax = plt.subplots(figsize=(8.5, 4))
    d = pd.to_datetime(spread["date"])
    med = spread["spread"].median()
    ax.plot(d, spread["spread"], color=BLUE, lw=2)
    ax.axhline(med, color=MUTED, lw=1, ls="--")
    ax.text(pd.Timestamp("2020-05-01"), med - 0.45, f"Median {med:.1f} points", fontsize=9, color=MUTED)
    ax.annotate(f"{spread['spread'].iloc[-1]:.1f}", (d.iloc[-1], spread["spread"].iloc[-1]), xytext=(6, 0),
                textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.set_ylim(0)
    ax.grid(axis="y", color="#ececec", lw=0.8)
    style(ax, "SmartCentres yield less 10-year Government of Canada yield", "Percentage points")
    save(fig, "03_yield_spread.png")

    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    ranked_bar(ax, scores["balanced"], "Balanced scorecard (0-100, average percentile rank against peers)", "{:.0f}")
    save(fig, "04_scorecard.png")

    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    ax.plot(pd.to_datetime(real.index + "-01"), real, color=BLUE, lw=2)
    ax.set_ylim(0)
    ax.annotate(f"${real.iloc[-1]:.2f}", (pd.Timestamp(real.index[-1] + "-01"), real.iloc[-1]), xytext=(6, 0),
                textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.grid(axis="y", color="#ececec", lw=0.8)
    style(ax, "Annualised SmartCentres distribution in latest-month dollars", "CAD per unit")
    save(fig, "05_real_distribution.png")


def run(db_url):
    c.OUTPUT.mkdir(parents=True, exist_ok=True)
    engine = create_engine(db_url)
    q = lambda sql: pd.read_sql(sql, engine)
    px = q("SELECT ticker, date, close, distribution, total_return_index FROM fact_price_daily")
    month = q("SELECT ticker, ym, close, total_return_index FROM v_month_end")
    spread = q("SELECT * FROM v_target_yield_spread ORDER BY ym")
    peers = q("SELECT * FROM v_peer_scorecard_input")
    rates = q("SELECT f.rate_code, f.date, d.ym, f.value FROM fact_rate f JOIN dim_date d ON d.date = f.date")
    annual = q("SELECT ticker, fiscal_year, metric, value FROM fact_annual_financial WHERE fiscal_year >= 2022")
    filing = q("SELECT metric, value FROM fact_filing_metric WHERE ticker = 'SRU.UN'").set_index("metric")["value"]
    snap = q("SELECT ticker, distribution_yield_pct FROM fact_reit_snapshot").set_index("ticker")["distribution_yield_pct"]
    engine.dispose()

    px["date"] = px["date"].astype(str).str[:10]
    tri = px.pivot(index="date", columns="ticker", values="total_return_index")
    tri.index = pd.to_datetime(tri.index)
    month_tri = month.pivot(index="ym", columns="ticker", values="total_return_index")
    rates["date"] = rates["date"].astype(str).str[:10]
    r10 = rates[rates["rate_code"] == "goc_10y"].sort_values("date")
    perf = performance(tri, month_tri, r10.groupby("ym")["value"].last())
    val = valuation(peers, px[px["distribution"] > 0])
    scores = scorecard(val)

    cpi = rates[rates["rate_code"] == "cpi"].set_index("ym")["value"]
    sru_dist = spread.set_index("ym")["annual_distribution"]
    real = (sru_dist * cpi.iloc[-1] / cpi.reindex(sru_dist.index)).dropna()

    fin = annual.pivot_table(index=["ticker", "fiscal_year"], columns="metric", values="value")
    fin["debt_to_assets"] = fin["total_debt"] / fin["total_assets"]
    fin["interest_to_revenue"] = fin["interest_expense"] / fin["total_revenue"]
    fin["ocf_to_interest"] = fin["operating_cash_flow"] / fin["interest_expense"]

    y10 = r10["value"].iloc[-1]
    sru = val.loc[c.TARGET]
    dist12 = 12 * sru["last_distribution"]
    scen = spread_scenarios(dist12, y10, spread["spread"])
    debt = fin.loc[(c.TARGET, 2025), "total_debt"]
    units = filing["units_diluted"]
    stress = refinancing_stress(debt, units, sru["affo_unit_9m"] * 12 / 9, dist12)

    hist = pd.DataFrame({"yield_2021": snap.reindex(val.index), "return_since": {
        t: tri[t].iloc[-1] / tri.loc[c.WOWA_DATE, t] - 1 for t in val.index}}).dropna()
    current_spread = sru["distribution_yield"] - y10
    results = {
        "as_of": c.AS_OF, "price": sru["close"], "yield": sru["distribution_yield"], "goc_10y": y10,
        "spread_now": current_spread, "spread_median": spread["spread"].median(),
        "spread_percentile": 100 * (spread["spread"] < current_spread).mean(),
        "real_distribution_change_pct": 100 * (real.iloc[-1] / real.max() - 1), "real_peak_month": real.idxmax(),
        "price_change_to_nav_pct": 100 * (1 / sru["price_to_nav"] - 1),
        "balanced_rank": int(scores["balanced"].rank(ascending=False)[c.TARGET]),
        "ranks_by_profile": {p: int(scores[p].rank(ascending=False)[c.TARGET]) for p in PROFILES},
        "filing": filing.to_dict(), "units_diluted": units, "total_debt_2025": debt,
    }
    for name, df in {"performance": perf, "valuation": val, "scorecard": scores, "annual_ratios": fin,
                     "price_scenarios": scen, "refinancing_stress": stress, "snapshot_2021_outcome": hist}.items():
        df.to_csv(c.OUTPUT / f"{name}.csv", index=name != "refinancing_stress", float_format="%.6g", lineterminator="\n")
    (c.OUTPUT / "results.json").write_text(json.dumps(results, indent=2, default=float), encoding="utf-8")
    charts(tri, val, spread, scores, real)
    return results
