# comp-care-clock

When an employer's injury report reaches the New York Workers' Compensation Board late, what happens to the claim? This repo answers that for 1.34 million assembled New York workers' comp claims with accidents in 2017 to 2019 and 2021 to 2022, using the Board's public claim-level dataset.

It is an independent side project built around the problem [Evergrove](https://www.ycombinator.com/companies/evergrove) works on. It is not affiliated with Evergrove and uses public data only.

## What Evergrove does

Evergrove (YC Summer 2026, New York City) builds voice agents for workers' compensation care coordination. Its YC page says its agents work for large work comp managed care organizations and specialist PT networks, and that the companies managing an injured worker's care still rely on short-staffed contact centers and phone, fax, and email. It says every delay along the path of care means slower rehab, lower provider throughput, and higher cost for the insurer or employer. Its site calls it "The AI Contact Center for Workers' Compensation".

Sources are the [YC company page](https://www.ycombinator.com/companies/evergrove) and [evergrovelabs.com](https://www.evergrovelabs.com/).

## The problem

The first handoff in a work comp claim is the employer telling the insurer, and the insurer telling the Board. The Board's [employer fact sheet](https://www.wcb.ny.gov/content/main/TheBoard/EMP-TimelyReporting.pdf) says insurers must report an injury to the Board on or before the 18th day after it happened, or within 10 days after the employer learns of it, whichever is later. It also says timely reporting "has been shown to reduce the costs of a claim".

This repo puts a number on that for New York. It measures how often the employer report is late, and how late claims differ in disputes, hearings, attorneys, and independent medical exams. Then it checks how much of the gap survives once you compare like with like, and how much is the claim already being in a fight before the report arrived.

## Data

[Assembled Workers' Compensation Claims: Beginning 2000](https://data.ny.gov/d/jshw-gkgu), published by the New York State Workers' Compensation Board on data.ny.gov (5.66 million rows when pulled). Field definitions come from the Board's data dictionary attached to that page. The ones used here:

- **C-2 date** is the date the Board received the Employer's Report of Work-Related Injury/Illness or an equivalent filing, including electronic eClaims filings.
- **C-3 date** is the date the worker's claim form (C-3) was received.
- **Controverted date** marks the start of the controverted claim process, which begins when both a notice of controversy and a qualifying medical report have arrived.
- **ANCR date** is when accident, notice, and causal relationship were found and the claim was established.
- **IME-4 count** is the number of Independent Medical Examination reports received.
- **Attorney/Representative** says whether the claimant is represented.

The dataset only holds *assembled* claims. The Board assembles a claim when the worker lost more than a week of work, the injury may be permanent, the claim is disputed, or the worker filed a C-3. Minor medical-only injuries that never get assembled are not here.

Use is under the [OPEN-NY Terms of Use](https://data.ny.gov/download/77gx-ii52/application%2Fpdf), which allow reuse without attribution or pre-approval. This repo commits only aggregate tables. Raw rows are downloaded into `data/`, which is gitignored, and the download never asks for claim number, zip code, birth year, gender, or carrier name.

## What I built

A Python pipeline in `src/`.

1. `fetch.py` pulls the cohort from the Socrata API in 60 accident-month chunks. The filters are accident years 2017, 2018, 2019, 2021, and 2022, not flagged COVID-19, workers' compensation claim type, not cancelled, and with a C-2 date. 2020 is skipped because of COVID, and 2023 on is skipped because those claims have not had time to play out. It writes `results/fetch_manifest.json` with the sha256 of every chunk.
2. `analyze.py` computes the reporting lag (C-2 date minus accident date), keeps lags from 0 to 1,095 days, and calls a claim **late** if the lag is over 18 days. It then writes the tables below.
3. The **adjusted gap** compares late and on-time claims inside the same cell of nature of injury × body part × industry × 10-year age band × accident year × carrier type (85,150 cells). Each cell's late minus on-time difference is weighted by its number of late claims. The 95% interval comes from 300 bootstrap resamples of cells.
4. Two checks on the adjusted gap. The **employer-first** check drops claims where the worker's C-3 reached the Board before the employer report, since in those claims the late report can be a reaction to the worker filing. The **lost-time only** check keeps only claims whose final type is temporary, permanent, or death benefits.

## How to run

```bash
/opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh                                  # fetch (about 10 minutes), analyze, tests
.venv/bin/python -m pytest -q tests       # tests only, after one run
```

## Results

### Headline numbers

| key | value | what it means |
|---|---|---|
| n_cohort | 1336390 | assembled claims in the cohort |
| share_late | 0.283 | share where the employer report reached the Board more than 18 days after the accident |
| median_lag_days | 9.0 | median days from accident to employer report |
| share_late_nyc_district | 0.332 | late share in the Board's NYC district |
| share_late_other_districts | 0.238 | late share in every other district combined |
| share_late_2019 | 0.264 | late share, 2019 accidents |
| share_late_2022 | 0.302 | late share, 2022 accidents |
| rate_ontime_controverted | 0.025 | controverted rate, on-time reports |
| rate_late_controverted | 0.134 | controverted rate, late reports |
| adj_gap_controverted | 0.078 | late minus on-time, same injury, body part, industry, age, year, and carrier type |
| adj_gap_controverted_ci95 | [0.076, 0.081] | bootstrap 95% interval |
| rate_ontime_atty | 0.194 | attorney rate, on-time reports |
| rate_late_atty | 0.368 | attorney rate, late reports |
| adj_gap_atty | 0.105 | adjusted gap in attorney rate |
| adj_gap_hearing | 0.082 | adjusted gap in share with any hearing |
| adj_gap_ime4 | 0.053 | adjusted gap in share with any IME report |
| adj_gap_lost_time | 0.016 | adjusted gap in share ending as a lost-time claim |
| adj_share_late_matched | 0.847 | share of late claims that had an on-time match in their cell |
| median_days_accident_to_ancr_ontime | 212.0 | median days from accident to the claim being established, on-time reports |
| median_days_accident_to_ancr_late | 297.0 | same, late reports |
| share_c3_first_ontime | 0.028 | share of on-time claims where the worker's C-3 arrived first |
| share_c3_first_late | 0.279 | same, late claims |
| atty_rate_c3_first | 0.788 | attorney rate when the worker's C-3 arrived first |
| atty_rate_empfirst | 0.183 | attorney rate when the employer report arrived first |
| empfirst_adj_gap_atty | 0.0 | adjusted attorney gap, employer-first claims only |
| empfirst_adj_gap_atty_ci95 | [-0.002, 0.002] | bootstrap 95% interval |
| empfirst_rate_ontime_controverted | 0.022 | controverted rate, employer-first, on time |
| empfirst_rate_late_controverted | 0.059 | controverted rate, employer-first, late |
| empfirst_adj_gap_controverted | 0.027 | adjusted controverted gap, employer-first claims only |
| empfirst_adj_gap_controverted_ci95 | [0.026, 0.028] | bootstrap 95% interval |
| losttime_adj_gap_atty | 0.123 | adjusted attorney gap, lost-time claims only |

### Outcomes by reporting lag

| lag days | claims | attorney | controverted | any hearing | any IME | lost time |
|---|---|---|---|---|---|---|
| 0-7 | 605035 | 17.6% | 1.9% | 16.9% | 15.1% | 24.5% |
| 8-18 | 352651 | 22.6% | 3.5% | 21.7% | 19.1% | 29.0% |
| 19-30 | 125210 | 31.1% | 6.9% | 28.1% | 24.5% | 32.6% |
| 31-90 | 160325 | 36.9% | 12.4% | 32.7% | 27.1% | 32.6% |
| 91-365 | 78233 | 43.1% | 22.2% | 38.5% | 28.2% | 32.2% |
| 366-1095 | 14936 | 50.3% | 31.9% | 46.1% | 25.8% | 30.5% |

Other tables are in `results/`. They cover lateness by accident year, by Board district, and by carrier type (private carrier, State Insurance Fund, self-insured public, self-insured private).

### What it says

1. **Late reports are common, and more so in New York City.** 28.3% of employer reports reached the Board more than 18 days after the injury. In the Board's NYC district it was 33.2%, against 23.8% in the rest of the state. It got worse from 26.4% for 2019 accidents to 30.2% for 2022.
2. **Disputes climb with every week of delay.** The controverted rate goes from 1.9% when the report lands within a week to 12.4% at one to three months and 22.2% past three months. Comparing late and on-time claims with the same injury, body part, industry, age band, year, and carrier type still leaves a 7.8 point gap (95% interval 7.6 to 8.1). Late claims also take a median 297 days to be established, against 212.
3. **Much of the attorney gap is the order of filings.** In 27.9% of late claims the worker's own C-3 reached the Board before the employer report, against 2.8% of on-time claims, and 78.8% of those worker-first claims have an attorney. Among claims where the employer report came first, the adjusted attorney gap is zero (95% interval -0.2 to 0.2 points). So for attorneys, a late report mostly marks a claim the worker was already pushing on their own. The dispute gap does not vanish the same way. Among employer-first claims, late reports are still controverted at 5.9% against 2.2%, and the adjusted gap is 2.7 points.
4. **Severity does not explain it.** The adjusted gap in ending as a lost-time claim is only 1.6 points, and the attorney gap among lost-time claims alone is 12.3 points.

For a care coordination product, point 3 is the useful split. The employer-first slice is the group where faster first reporting is in the employer's and carrier's hands, and it still shows a lasting gap in disputes.

## Limits

- This is an observational association. Cell matching removes differences in injury, body part, industry, age, year, and carrier type, but not things the data does not record, like how clear-cut the accident was or whether the employer doubted it from day one. An employer who doubts a claim may both report late and dispute it.
- The employer-first split conditions on filing order, which is itself affected by how long the employer waited. Treat it as a decomposition, not a clean experiment.
- The C-2 date is when the Board received the report. The dataset has no date for when the employer told the carrier, so carrier-side delay and employer-side delay can't be separated.
- Only assembled claims are included, so the results describe the claims the Board actually works on, not every workplace injury.
- 15.3% of late claims had no on-time claim in the same cell and drop out of the adjusted numbers.
- Claim status is as of the pull date. A few 2021 and 2022 claims may still pick up hearings or attorneys.

## Tests

`tests/test_logic.py` checks the lag and late flag, the outcome flags, that the adjusted gap is zero when a raw gap is pure case mix, and that the fetch never requests identifying columns. `tests/test_readme_numbers.py` fails if any number in the two tables above differs from `results/headline.json` or `results/outcomes_by_lag_bucket.csv`.

## License

MIT for the code. The data belongs to the New York State Workers' Compensation Board and is used under the OPEN-NY Terms of Use.
