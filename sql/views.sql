-- Analysis views. Written for SQLite.

-- One row per security and full month: last trading-day close, index level and distributions paid.
CREATE VIEW v_month_end AS
SELECT m.ticker, m.ym, p.date, p.close, p.total_return_index, m.distributions
FROM (SELECT f.ticker, d.ym, SUM(f.distribution) AS distributions, MAX(f.date) AS last_date
      FROM fact_price_daily f JOIN dim_date d ON d.date = f.date
      GROUP BY f.ticker, d.ym) m
JOIN fact_price_daily p ON p.ticker = m.ticker AND p.date = m.last_date
JOIN dim_date e ON e.date = p.date AND e.is_month_end = 1;

-- SmartCentres yield (latest monthly distribution x 12) less the last 10-year yield of the month.
CREATE VIEW v_target_yield_spread AS
SELECT v.ym, v.date, v.close, v.distributions * 12 AS annual_distribution,
       100 * v.distributions * 12 / v.close AS distribution_yield, r.value AS goc_10y,
       100 * v.distributions * 12 / v.close - r.value AS spread
FROM v_month_end v
JOIN dim_security s ON s.ticker = v.ticker AND s.kind = 'target'
JOIN (SELECT d.ym, MAX(f.date) AS last_date
      FROM fact_rate f JOIN dim_date d ON d.date = f.date
      WHERE f.rate_code = 'goc_10y' GROUP BY d.ym) x ON x.ym = v.ym
JOIN fact_rate r ON r.rate_code = 'goc_10y' AND r.date = x.last_date
WHERE v.distributions > 0;

-- One row per REIT: latest price and distribution with the Q3 2026 filing metrics side by side.
CREATE VIEW v_peer_scorecard_input AS
SELECT s.ticker, s.name, s.kind, p.date AS price_date, p.close,
       (SELECT q.distribution FROM fact_price_daily q
        WHERE q.ticker = s.ticker AND q.distribution > 0 ORDER BY q.date DESC LIMIT 1) AS last_distribution,
       (SELECT SUM(q.distribution) FROM fact_price_daily q
        WHERE q.ticker = s.ticker AND q.date BETWEEN '2026-01-01' AND '2026-09-30') AS distributions_9m,
       MAX(CASE WHEN f.metric = 'ffo_unit_9m' THEN f.value END) AS ffo_unit_9m,
       MAX(CASE WHEN f.metric = 'affo_unit_9m' THEN f.value END) AS affo_unit_9m,
       MAX(CASE WHEN f.metric = 'nav_unit' THEN f.value END) AS nav_unit,
       MAX(CASE WHEN f.metric = 'debt_ratio' THEN f.value END) AS debt_ratio,
       MAX(CASE WHEN f.metric = 'debt_ebitda' THEN f.value END) AS debt_ebitda,
       MAX(CASE WHEN f.metric = 'interest_coverage' THEN f.value END) AS interest_coverage,
       MAX(CASE WHEN f.metric = 'occupancy' THEN f.value END) AS occupancy,
       MAX(CASE WHEN f.metric = 'spnoi_growth_9m' THEN f.value END) AS spnoi_growth_9m
FROM dim_security s
JOIN fact_price_daily p ON p.ticker = s.ticker AND p.date = (SELECT MAX(date) FROM fact_price_daily)
JOIN fact_filing_metric f ON f.ticker = s.ticker
WHERE s.kind IN ('target', 'peer')
GROUP BY s.ticker, s.name, s.kind, p.date, p.close;
