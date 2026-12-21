"""Fails if any headline number in the README differs from results/headline.json."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _readme_table():
    text = (ROOT / "README.md").read_text()
    sec = text.split("### Headline numbers", 1)[1].split("\n### ", 1)[0]
    rows = {}
    for line in sec.splitlines():
        m = re.match(r"\|\s*([a-z0-9_]+)\s*\|\s*([^|]+?)\s*\|", line)
        if m and m.group(1) != "key":
            rows[m.group(1)] = m.group(2)
    return rows


def _norm(v):
    if isinstance(v, list):
        return "[" + ", ".join(_norm(x) for x in v) + "]"
    if isinstance(v, float) and v.is_integer():
        return str(v)
    return str(v)


def test_readme_matches_results():
    h = json.loads((ROOT / "results" / "headline.json").read_text())
    rows = _readme_table()
    assert len(rows) >= 15, "headline table looks empty"
    for k, v in rows.items():
        assert k in h, f"README key {k} not in headline.json"
        assert v == _norm(h[k]), f"{k}: README {v} vs results {_norm(h[k])}"


def test_bucket_table_matches_csv():
    import csv
    text = (ROOT / "README.md").read_text()
    sec = text.split("### Outcomes by reporting lag", 1)[1].split("\n### ", 1)[0]
    readme = {}
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 7 and re.match(r"^\d", cells[0]):
            readme[cells[0]] = cells[1:7]
    with open(ROOT / "results" / "outcomes_by_lag_bucket.csv") as f:
        rows = list(csv.DictReader(f))
    assert len(readme) == len(rows)
    for r in rows:
        want = [r["n"]] + [f"{float(r[o]) * 100:.1f}%" for o in
                           ["atty", "controverted", "hearing", "ime4", "lost_time"]]
        assert readme[r["bucket"]] == want, (r["bucket"], readme[r["bucket"]], want)
