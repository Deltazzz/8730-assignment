"""Settings for the SmartCentres REIT pipeline: scope, sources and filing metrics."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUTPUT = ROOT / "analysis" / "output"
FILINGS = RAW / "filings"
DEFAULT_DB = f"sqlite:///{(ROOT / 'data' / 'smartreit.db').as_posix()}"

# Fixed window so every run answers the same question. AS_OF is the last complete trading day used.
START = "2016-01-01"
AS_OF = "2026-12-29"
LAST_FULL_MONTH = "2026-11"
PERIOD_START, PERIOD_END = "2026-01-01", "2026-09-30"  # nine months covered by the filings

TARGET = "SRU.UN"
# ticker: (Yahoo symbol, name, kind, segment)
SECURITIES = {
    "SRU.UN": ("SRU-UN.TO", "SmartCentres REIT", "target", "Retail"),
    "REI.UN": ("REI-UN.TO", "RioCan REIT", "peer", "Retail"),
    "CRT.UN": ("CRT-UN.TO", "CT REIT", "peer", "Retail"),
    "FCR.UN": ("FCR-UN.TO", "First Capital REIT", "peer", "Retail"),
    "CHP.UN": ("CHP-UN.TO", "Choice Properties REIT", "peer", "Retail / diversified"),
    "CRR.UN": ("CRR-UN.TO", "Crombie REIT", "peer", "Retail"),
    "PLZ.UN": ("PLZ-UN.TO", "Plaza Retail REIT", "peer", "Retail"),
    "XRE": ("XRE.TO", "iShares S&P/TSX Capped REIT ETF", "sector", "Benchmark"),
    "XIU": ("XIU.TO", "iShares S&P/TSX 60 ETF", "market", "Benchmark"),
}
REITS = [t for t, s in SECURITIES.items() if s[2] in ("target", "peer")]

# Bank of Canada Valet API series
RATE_SERIES = {
    "V39079": ("policy_rate", "Target for the overnight rate", "percent"),
    "BD.CDN.5YR.DQ.YLD": ("goc_5y", "Government of Canada 5-year benchmark yield", "percent"),
    "BD.CDN.10YR.DQ.YLD": ("goc_10y", "Government of Canada 10-year benchmark yield", "percent"),
    "V41690973": ("cpi", "Consumer Price Index, all items, 2002=100", "index"),
}
VALET_URL = "https://www.bankofcanada.ca/valet/observations/{series}/json?start_date={start}&end_date={end}"
WOWA_URL = "https://wowa.ca/reit-canada"
WOWA_DATE = "2021-08-23"  # date printed on the page; checked when scraping

# Annual statement lines taken from Yahoo Finance: our name -> (statement, line)
ANNUAL_ITEMS = {
    "total_revenue": ("income_stmt", "Total Revenue"),
    "interest_expense": ("income_stmt", "Interest Expense"),
    "net_income": ("income_stmt", "Net Income"),
    "total_debt": ("balance_sheet", "Total Debt"),
    "total_assets": ("balance_sheet", "Total Assets"),
    "operating_cash_flow": ("cashflow", "Operating Cash Flow"),
}

FILING_URLS = {
    "SRU.UN": "https://smartcentres.com/wp-content/uploads/2026/11/2026-Q3-MDA.pdf",
    "REI.UN": "https://s29.q4cdn.com/937534249/files/content_files/REI-Q3-2026-Report-to-Unitholders.pdf",
    "CRT.UN": "https://s22.q4cdn.com/762287231/files/content_files/CT-REIT-Q3-2026-Unitholder-Report-High-Quality.pdf",
    "FCR.UN": "https://fcr.ca/wp-content/uploads/2026/11/2026-Q3-Report-FINAL.pdf",
    "CHP.UN": "https://www.choicereit.ca/wp-content/uploads/2026/11/Choice-REIT-Quarterly-Report-Q3-2026_En_AODA.pdf",
    "CRR.UN": "https://investors.crombie.ca/_resources/reports/quarterly/2026/Q3-2026-Quarterly-Report.pdf",
    "PLZ.UN": "https://plaza.ca/wp-content/uploads/2026/11/Q3-2026-Financial-Report.pdf",
}

METRIC_UNITS = {
    "ffo_unit_9m": "CAD/unit", "affo_unit_9m": "CAD/unit", "nav_unit": "CAD/unit",
    "debt_ratio": "percent", "debt_ebitda": "times", "interest_coverage": "times",
    "occupancy": "percent", "spnoi_growth_9m": "percent", "affo_payout_9m_reported": "percent",
    "debt_gross_book": "percent", "avg_interest_rate": "percent", "avg_debt_term": "years", "units_diluted": "units",
}
N = r"\$? ?(\d+\.\d+)"
# Each pattern is matched against one whitespace-normalised PDF line. Group 1 is the value,
# always the current period: nine months for flows, quarter-end for balances. The matched line and page are kept as evidence.
FILING_PATTERNS = {
    "SRU.UN": {
        "ffo_unit_9m": r"^FFO\([^$]*(?:\$\d\.\d+/\$\d\.\d+ ){2}\$\d\.\d+/\$(\d\.\d+)",
        "affo_unit_9m": r"^AFFO\([^$]*(?:\$\d\.\d+/\$\d\.\d+ ){2}\$\d\.\d+/\$(\d\.\d+)",
        "nav_unit": r"^NAV per Unit – diluted.*?" + N,
        "debt_ratio": r"^Debt to Aggregate Assets\S* (\d+\.\d+)",
        "debt_ebitda": r"^Adjusted Debt to Adjusted EBITDA\S* (\d+\.\d+)X",
        "interest_coverage": r"^Interest coverage ratio\S* (\d+\.\d+)X",
        "occupancy": r"^In-place and committed occupancy rate (\d+\.\d+)",
        "spnoi_growth_9m": r"^Change in SPNOI\(\S* (?:\d+\.\d+ % ){2}(\d+\.\d+)",
        "affo_payout_9m_reported": r"^Payout Ratio to AFFO\(\S* (?:\d+\.\d+ % ){2}(\d+\.\d+)",
        "debt_gross_book": r"^Debt to Gross Book Value.*?(\d+\.\d+) %",
        "avg_interest_rate": r"^Weighted average interest rate\S* (\d+\.\d+)",
        "units_diluted": r"^Units outstanding – diluted\S* ([\d,]+)",
        "avg_debt_term": r"^Weighted average term of debt \(in years\) (\d+\.\d+)",
    },
    "REI.UN": {
        "ffo_unit_9m": r"^FFO per unit - diluted (?:\$ ?\(?\d+\.\d+\)? ){3}"+N,
        "affo_unit_9m": r"^AFFO per unit - diluted (?:\$ ?\(?\d+\.\d+\)? ){3}"+N,
        "nav_unit": r"^Net book value per unit " + N,
        "debt_ebitda": r"^Adjusted Spot Debt to Adjusted EBITDA at RioCan.*?\(iii\) (\d+\.\d+)",
        "occupancy": r"^Committed Occupancy (?:\d+\.\d+ % ){5}(\d+\.\d+) %",
        "spnoi_growth_9m": r"^Same Property NOI \(i\).*%.*?(\d+\.\d+) %",
    },
    "CRT.UN": {
        "ffo_unit_9m": r"^FFO per unit - diluted \(non-GAAP\) [\d,]+ (?:\$ ?\d+\.\d+ ){2}\d+\.\d+ % "+N,
        "affo_unit_9m": r"^AFFO per unit - diluted \(non-GAAP\) [\d,]+ (?:\$ ?\d+\.\d+ ){2}\d+\.\d+ % "+N,
        "nav_unit": r"^Net asset value per unit [\d, ]+ " + N,
        "debt_ratio": r"^Indebtedness ratio (\d+\.\d+)",
        "debt_ebitda": r"^Total indebtedness / EBITFV \d (\d+\.\d+)",
        "interest_coverage": r"^Interest coverage ratio [\d,]+ (\d+\.\d+)",
        "occupancy": r"^Occupancy rate [\d, ]+ (\d+\.\d+) %",
        "spnoi_growth_9m": r"^Same property NOI \d .*%.*?(\d+\.\d+) %",
        "affo_payout_9m_reported": r"^AFFO payout ratio [\d,]+ \d+\.\d+ % \d+\.\d+ % \(\d+\.\d+\) % (\d+\.\d+)",
    },
    "FCR.UN": {
        "ffo_unit_9m": r"^FFO per diluted unit (?:\$ \d+\.\d+ ){2}"+N,
        "affo_unit_9m": r"^AFFO per diluted unit (?:\$ \d+\.\d+ ){2}"+N,
        "nav_unit": r"^Net Asset Value per unit \(2\) " + N,
        "debt_ratio": r"^Net debt to total assets \(2\) \(4\) (\d+\.\d+)",
        "debt_ebitda": r"^Net debt to Adjusted EBITDA \(2\) \(4\) (\d+\.\d+)x",
        "interest_coverage": r"^Adjusted EBITDA interest coverage \(1\) (\d+\.\d+)",
        "occupancy": r"^Total portfolio occupancy (\d+\.\d+)",
        "spnoi_growth_9m": r"^Total Same Property NOI Growth \(2\) (?:\d+\.\d+% ){2}(\d+\.\d+)",
        "affo_payout_9m_reported": r"^AFFO payout ratio (?:\d+\.\d+% ){2}(\d+\.\d+)",
    },
    "CHP.UN": {
        "ffo_unit_9m": r"^FFO\(1\) per unit diluted (?:\$ ?\(?\d+\.\d+\)? ){3}"+N,
        "affo_unit_9m": r"^AFFO\(1\) per unit diluted (?:\$ ?\(?\d+\.\d+\)? ){3}"+N,
        "nav_unit": r"^Net Asset Value .*per unit " + N,
        "debt_ratio": r"^Adjusted debt to total assets\S* (\d+\.\d+)",
        "debt_ebitda": r"^Adjusted debt to EBITDAFV\S* (\d+\.\d+)x",
        "interest_coverage": r"^Interest Coverage Ratio\S* (\d+\.\d+) x",
        "occupancy": r"^Occupancy\*\(i\) (\d+\.\d+)",
        "spnoi_growth_9m": r"^Same-Asset NOI, Cash Basis increased by \d+\.\d+% and (\d+\.\d+)%",
        "affo_payout_9m_reported": r"^AFFO\(1\) payout ratio - diluted .*?\) % (\d+\.\d+)",
    },
    "CRR.UN": {
        "ffo_unit_9m": r"^FFO\(\*\) \(1\) per Unit .*? % "+N,
        "affo_unit_9m": r"^AFFO\(\*\) \(1\) per Unit .*? % "+N,
        "debt_ratio": r"^Debt to gross fair value.*?(\d+\.\d+) %",
        "debt_ebitda": r"^Debt to trailing 12 months adjusted EBITDA\S* \(1\) (\d+\.\d+)x",
        "interest_coverage": r"^Interest coverage ratio\S* \(1\) (\d+\.\d+)x",
        "occupancy": r"^Committed occupancy (\d+\.\d+)",
        "spnoi_growth_9m": r"^Commercial same-asset property cash NOI.*%.*\+(\d+\.\d+) %",
        "affo_payout_9m_reported": r"^AFFO\(\*\) \(1\) payout ratio (?:\S+ % ){3}(\d+\.\d+)",
    },
    "PLZ.UN": {
        "ffo_unit_9m": r"^FFO per unit – diluted\(1\) (?:\$ \d+\.\d+ ){2}\d+\.\d+% "+N,
        "affo_unit_9m": r"^AFFO per unit – diluted\(1\) (?:\$ \d+\.\d+ ){2}\d+\.\d+% "+N,
        "debt_ratio": r"^Debt to gross assets \(including right-of-use land leases\)\(1\) (\d+\.\d+)",
        "debt_ebitda": r"^Net debt to adjusted EBITDA \(including right-of-use land leases\)\(1\) (\d+\.\d+)",
        "interest_coverage": r"^Interest coverage ratio\(1\) (\d+\.\d+)x",
        "occupancy": r"^Committed occupancy – including non-consolidated investments\(6\) (\d+\.\d+)",
        "spnoi_growth_9m": r"^Same-asset NOI \$ [\d,]+ \$ [\d,]+ (\d+\.\d+)%",
        "affo_payout_9m_reported": r"^AFFO payout ratio – basic\(1\) (?:\d+\.\d+% ){2}(\d+\.\d+)",
    },
}
