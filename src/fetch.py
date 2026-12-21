"""Download the analysis cohort from NY open data (data.ny.gov, dataset jshw-gkgu).

Only the columns the analysis needs are pulled. No claim identifier, zip code,
birth year, gender, or carrier name. Raw rows go to data/ (gitignored). The
query and the sha256 of every page are written to results/fetch_manifest.json.
"""
import hashlib
import io
import json
import pathlib
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = "https://data.ny.gov/resource/jshw-gkgu.csv"
COLS = [
    "accident_date", "c2_date", "c3_date", "assembly_date", "ancr_date",
    "controverted_date", "first_hearing_date", "atty_rep_ind", "hearing_count",
    "ime4_count", "claim_injury_type", "carrier_type", "wcio_nature_of_injury_code",
    "wcio_pob_code", "industry_code", "age_at_injury", "district_name",
]
YEARS = [2017, 2018, 2019, 2021, 2022]  # 2020 skipped (COVID year), 2023+ not yet mature
FILTER = (
    "covid_19_indicator = 'N' "
    "and claim_type = 'WORKERS COMPENSATION CLAIM' "
    "and claim_injury_type != '1. CANCELLED' "
    "and c2_date is not null"
)


def chunks():
    """Accident-month windows. Paging with $offset over one big query is slow on
    Socrata, so each month is its own query."""
    out = []
    for y in YEARS:
        for m in range(1, 13):
            a = f"{y}-{m:02d}-01"
            b = f"{y + (m == 12)}-{(m % 12) + 1:02d}-01"
            out.append((a, b))
    return out


def get_chunk(a, b):
    where = f"accident_date >= '{a}' and accident_date < '{b}' and " + FILTER
    params = {"$select": ",".join(COLS), "$where": where, "$limit": 100_000}
    for attempt in range(5):
        try:
            r = requests.get(BASE, params=params, timeout=300)
            if r.ok:
                break
        except requests.RequestException:
            pass
        time.sleep(5 * (attempt + 1))
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text), dtype=str)
    assert len(df) < 100_000, "month chunk hit the row limit"
    return df, {"from": a, "to": b, "rows": len(df),
                "sha256": hashlib.sha256(r.content).hexdigest()}


def main():
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "results").mkdir(exist_ok=True)
    frames, pages = [], []
    with ThreadPoolExecutor(6) as ex:
        for df, meta in ex.map(lambda ab: get_chunk(*ab), chunks()):
            print(meta["from"], meta["rows"], flush=True)
            frames.append(df)
            pages.append(meta)
    out = pd.concat(frames, ignore_index=True)
    if _has_pyarrow():
        out.to_parquet(ROOT / "data" / "cohort.parquet")
    else:
        out.to_csv(ROOT / "data" / "cohort.csv.gz", index=False)
    manifest = {
        "source": "https://data.ny.gov/d/jshw-gkgu",
        "endpoint": BASE,
        "select": COLS,
        "accident_years": YEARS,
        "filter": FILTER,
        "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_rows": len(out),
        "chunks": pages,
    }
    (ROOT / "results" / "fetch_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("rows", len(out))


def _has_pyarrow():
    try:
        import pyarrow  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    main()
