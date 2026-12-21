import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import analyze  # noqa: E402


def _raw(rows):
    cols = ["accident_date", "c2_date", "c3_date", "assembly_date", "ancr_date",
            "controverted_date", "first_hearing_date", "atty_rep_ind", "hearing_count",
            "ime4_count", "claim_injury_type", "carrier_type", "wcio_nature_of_injury_code",
            "wcio_pob_code", "industry_code", "age_at_injury", "district_name"]
    base = dict(c3_date=None, assembly_date=None, ancr_date=None, controverted_date=None,
                first_hearing_date=None, atty_rep_ind="N", hearing_count="0", ime4_count="0",
                claim_injury_type="2. NON-COMP", carrier_type="1A. PRIVATE",
                wcio_nature_of_injury_code="52", wcio_pob_code="42", industry_code="44",
                age_at_injury="40", district_name="NYC")
    out = []
    for r in rows:
        x = dict(base)
        x.update(r)
        out.append(x)
    return pd.DataFrame(out, columns=cols).astype(object)


def test_lag_and_late_flag():
    df = _raw([
        {"accident_date": "2019-01-01T00:00:00.000", "c2_date": "2019-01-19T00:00:00.000"},
        {"accident_date": "2019-01-01T00:00:00.000", "c2_date": "2019-01-20T00:00:00.000"},
        {"accident_date": "2019-01-10T00:00:00.000", "c2_date": "2019-01-05T00:00:00.000"},
    ])
    d, n = analyze.prepare(df)
    assert n == 3
    assert len(d) == 2  # negative lag dropped
    assert list(d.lag) == [18, 19]
    assert list(d.late) == [0, 1]


def test_c3_first_and_outcomes():
    df = _raw([
        {"accident_date": "2019-01-01", "c2_date": "2019-03-01", "c3_date": "2019-02-01",
         "atty_rep_ind": "Y", "controverted_date": "2019-04-01", "hearing_count": "2",
         "claim_injury_type": "4. TEMPORARY"},
    ])
    d, _ = analyze.prepare(df)
    r = d.iloc[0]
    assert r.c3_first == 1 and r.atty == 1 and r.controverted == 1
    assert r.hearing == 1 and r.lost_time == 1 and r.ime4 == 0


def test_adjusted_gap_removes_case_mix():
    # Cell A: high attorney rate, mostly late. Cell B: low rate, mostly on time.
    # Within each cell late and on-time rates are equal, so the adjusted gap is 0
    # even though the raw gap is large.
    rows = []
    for cell, rate, n_late, n_on in [("A", 0.8, 80, 20), ("B", 0.1, 20, 80)]:
        for late, n in [(1, n_late), (0, n_on)]:
            k = int(round(rate * n))
            for i in range(n):
                rows.append({"cell": cell, "late": late, "atty": int(i < k)})
    d = pd.DataFrame(rows)
    raw = d[d.late == 1].atty.mean() - d[d.late == 0].atty.mean()
    est, ci, nlate, ncells = analyze.adjusted_gap(d, "atty", np.random.default_rng(0))
    assert raw > 0.4
    assert abs(est) < 1e-9
    assert ncells == 2 and nlate == 100
    assert ci[0] <= est <= ci[1]


def test_no_identifiers_in_fetch_columns():
    import fetch
    banned = {"claim_identifier", "zip_code", "birth_year", "gender", "carrier_name"}
    assert banned.isdisjoint(fetch.COLS)
