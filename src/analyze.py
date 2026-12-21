"""Employer reporting lag vs. what happens to the claim, NY assembled WC claims.

Exposure: days from accident to the Board's receipt of the employer's report
(C-2 date). "Late" means more than 18 days, the Board's outer reporting window
for a carrier that learns of the injury on day one.

Outcomes: attorney represented, controverted (disputed), any hearing, any
IME-4 (independent medical exam report), lost-time severity.

Writes results/headline.json and CSV tables. Only aggregates are written.
"""
import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "results"
LATE_DAYS = 18
MIN_CELL = 1  # a cell needs at least one late and one on-time claim to count
BOOT = 300
SEED = 7

BUCKETS = [(-1, 7, "0-7"), (7, 18, "8-18"), (18, 30, "19-30"), (30, 90, "31-90"),
           (90, 365, "91-365"), (365, 1095, "366-1095")]
OUTCOMES = ["atty", "controverted", "hearing", "ime4", "lost_time"]


def load():
    p = ROOT / "data" / "cohort.parquet"
    df = pd.read_parquet(p) if p.exists() else pd.read_csv(ROOT / "data" / "cohort.csv.gz", dtype=str)
    return df


def prepare(df):
    d = pd.DataFrame()
    for c in ["accident_date", "c2_date", "c3_date", "assembly_date", "ancr_date",
              "controverted_date", "first_hearing_date"]:
        d[c] = pd.to_datetime(df[c].str[:10], errors="coerce")
    d["lag"] = (d.c2_date - d.accident_date).dt.days
    d["acc_year"] = d.accident_date.dt.year
    d["atty"] = (df.atty_rep_ind == "Y").astype(int)
    d["controverted"] = d.controverted_date.notna().astype(int)
    d["hearing"] = (pd.to_numeric(df.hearing_count, errors="coerce").fillna(0) > 0).astype(int)
    d["ime4"] = (pd.to_numeric(df.ime4_count, errors="coerce").fillna(0) > 0).astype(int)
    sev = df.claim_injury_type.str[:1]
    d["lost_time"] = sev.isin(list("45678")).astype(int)
    d["c3_first"] = (d.c3_date.notna() & (d.c3_date < d.c2_date)).astype(int)
    d["days_to_ancr"] = (d.ancr_date - d.accident_date).dt.days
    age = pd.to_numeric(df.age_at_injury, errors="coerce")
    d["age_band"] = pd.cut(age, [0, 24, 34, 44, 54, 64, 120], labels=False)
    d["cell"] = (df.wcio_nature_of_injury_code.fillna("NA") + "|" + df.wcio_pob_code.fillna("NA")
                 + "|" + df.industry_code.fillna("NA") + "|" + d.age_band.astype(str)
                 + "|" + d.acc_year.astype(str) + "|" + df.carrier_type.fillna("NA"))
    d["carrier_type"] = df.carrier_type.fillna("NA")
    d["district"] = df.district_name.fillna("NA")
    n_in = len(d)
    keep = d.lag.between(0, 1095) & d.age_band.notna()
    d = d[keep].copy()
    d["late"] = (d.lag > LATE_DAYS).astype(int)
    d["bucket"] = pd.cut(d.lag, [b[0] for b in BUCKETS] + [BUCKETS[-1][1]],
                         labels=[b[2] for b in BUCKETS])
    return d, n_in


def adjusted_gap(d, outcome, rng=None):
    """Within-cell late minus on-time rate, weighted by late claims per cell."""
    g = d.groupby(["cell", "late"])[outcome].agg(["sum", "count"]).unstack("late")
    g = g.dropna()
    g = g[(g[("count", 0)] >= MIN_CELL) & (g[("count", 1)] >= MIN_CELL)]
    s1, n1 = g[("sum", 1)].to_numpy(), g[("count", 1)].to_numpy()
    s0, n0 = g[("sum", 0)].to_numpy(), g[("count", 0)].to_numpy()
    diff = s1 / n1 - s0 / n0
    est = float(np.average(diff, weights=n1))
    ci = None
    if rng is not None:
        k = len(diff)
        boots = []
        for _ in range(BOOT):
            idx = rng.integers(0, k, k)
            boots.append(np.average(diff[idx], weights=n1[idx]))
        ci = [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]
    return est, ci, int(n1.sum()), int(len(diff))


def _clean(v):
    """Turn -0.0 into 0.0 so printed tables do not show a minus sign on zero."""
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, float) and v == 0:
        return 0.0
    return v


def main():
    RES.mkdir(exist_ok=True)
    d, n_in = prepare(load())
    rng = np.random.default_rng(SEED)
    h = {"n_rows_fetched": n_in, "n_cohort": int(len(d)),
         "late_threshold_days": LATE_DAYS,
         "share_late": round(float(d.late.mean()), 3),
         "median_lag_days": float(d.lag.median()),
         "share_c3_before_c2": round(float(d.c3_first.mean()), 3)}

    by_bucket = d.groupby("bucket", observed=True)[OUTCOMES].mean().round(4)
    by_bucket.insert(0, "n", d.groupby("bucket", observed=True).size())
    by_bucket.to_csv(RES / "outcomes_by_lag_bucket.csv")

    for o in OUTCOMES:
        raw = d.loc[d.late == 1, o].mean() - d.loc[d.late == 0, o].mean()
        h[f"rate_ontime_{o}"] = round(float(d.loc[d.late == 0, o].mean()), 3)
        h[f"rate_late_{o}"] = round(float(d.loc[d.late == 1, o].mean()), 3)
        h[f"raw_gap_{o}"] = round(float(raw), 3)
        est, ci, nlate, ncells = adjusted_gap(d, o, rng)
        h[f"adj_gap_{o}"] = round(est, 3)
        h[f"adj_gap_{o}_ci95"] = [round(ci[0], 3), round(ci[1], 3)]
    h["adj_late_claims_matched"] = nlate
    h["adj_cells_used"] = ncells
    h["adj_share_late_matched"] = round(nlate / int(d.late.sum()), 3)

    # Sensitivity: employer-first claims only (worker's C-3 did not arrive before
    # the employer report), so lateness is not a response to the worker filing.
    e = d[d.c3_first == 0]
    h["empfirst_n"] = int(len(e))
    h["share_c3_first_ontime"] = round(float(d.loc[d.late == 0, "c3_first"].mean()), 3)
    h["share_c3_first_late"] = round(float(d.loc[d.late == 1, "c3_first"].mean()), 3)
    c3f = d[d.c3_first == 1]
    h["atty_rate_c3_first"] = round(float(c3f.atty.mean()), 3)
    h["atty_rate_empfirst"] = round(float(e.atty.mean()), 3)
    h["empfirst_rate_ontime_controverted"] = round(float(e.loc[e.late == 0, "controverted"].mean()), 3)
    h["empfirst_rate_late_controverted"] = round(float(e.loc[e.late == 1, "controverted"].mean()), 3)
    for o in ["atty", "controverted"]:
        est, ci, _, _ = adjusted_gap(e, o, rng)
        h[f"empfirst_adj_gap_{o}"] = round(est, 3)
        h[f"empfirst_adj_gap_{o}_ci95"] = [round(ci[0], 3), round(ci[1], 3)]

    # Lost-time only (same severity tier)
    lt = d[d.lost_time == 1]
    h["losttime_n"] = int(len(lt))
    est, ci, _, _ = adjusted_gap(lt, "atty", rng)
    h["losttime_adj_gap_atty"] = round(est, 3)
    h["losttime_adj_gap_atty_ci95"] = [round(ci[0], 3), round(ci[1], 3)]

    # Time to establishment (ANCR) from accident, among established claims
    est_ = d[d.days_to_ancr.notna() & (d.days_to_ancr >= 0)]
    h["median_days_accident_to_ancr_ontime"] = float(est_.loc[est_.late == 0, "days_to_ancr"].median())
    h["median_days_accident_to_ancr_late"] = float(est_.loc[est_.late == 1, "days_to_ancr"].median())

    yr = d.groupby("acc_year").agg(n=("late", "size"), share_late=("late", "mean"),
                                   median_lag=("lag", "median")).round(3)
    yr.to_csv(RES / "lateness_by_year.csv")
    ct = d.groupby("carrier_type").agg(n=("late", "size"), share_late=("late", "mean"),
                                       median_lag=("lag", "median"),
                                       atty=("atty", "mean")).round(3)
    ct.to_csv(RES / "lateness_by_carrier_type.csv")
    dist = d.groupby("district").agg(n=("late", "size"), share_late=("late", "mean"),
                                     median_lag=("lag", "median")).round(3)
    dist.to_csv(RES / "lateness_by_district.csv")
    h["share_late_nyc_district"] = round(float(d.loc[d.district == "NYC", "late"].mean()), 3)
    h["share_late_other_districts"] = round(float(d.loc[d.district != "NYC", "late"].mean()), 3)
    h["share_late_2019"] = round(float(d.loc[d.acc_year == 2019, "late"].mean()), 3)
    h["share_late_2022"] = round(float(d.loc[d.acc_year == 2022, "late"].mean()), 3)

    h = {k: _clean(v) for k, v in h.items()}
    (RES / "headline.json").write_text(json.dumps(h, indent=2))
    print(json.dumps(h, indent=2))
    print(by_bucket)


if __name__ == "__main__":
    main()
