"""Load the memelaunch graduation dataset (CSV.gz) with the standard library only."""
import csv
import gzip
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET = os.path.join(HERE, "data", "memelaunch_v1.csv.gz")

TEXT_COLS = {"mint", "symbol", "name", "launchpad", "pool", "dev_wallet", "token_program",
             "organic_label", "grad_time_utc", "outcome_1h", "outcome_24h"}


def _num(v):
    if v is None or v == "" or v.lower() == "nan":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def load(path=DATASET):
    rows = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({k: (v if k in TEXT_COLS else _num(v)) for k, v in r.items()})
    return rows
