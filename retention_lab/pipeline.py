"""Load the sample CSVs into SQLite and run the SQL in sql/ in file-name order.

    from retention_lab.pipeline import run
    con = run()            # in-memory database with every derived table
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from .generate import (ACTIVATION_DAYS, CUTOFF, SAMPLE_DIR, WINDOW_END_DAYS,
                       WINDOW_START_DAYS, iso)

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"

# The three comparisons used in the README, the memo and the playground fixture.
PAIRS = [
    ("channel_mix", "2026-01", "2026-02"),
    ("product_decline", "2026-03", "2026-04"),
    ("immature_data", "2026-04", "2026-06"),
]


def _read(path: Path) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[1:]


def run(data_dir: Path = SAMPLE_DIR, cutoff_utc: str = iso(CUTOFF), pairs=PAIRS,
        db_path: str = ":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.executescript((SQL_DIR / "00_schema.sql").read_text(encoding="utf-8"))
    con.executemany("INSERT INTO raw_users VALUES (?,?,?,?,?)", _read(data_dir / "users.csv"))
    con.executemany("INSERT INTO raw_events VALUES (?,?,?,?,?)", _read(data_dir / "events.csv"))
    con.execute("INSERT INTO params VALUES (?,?,?,?)",
                (cutoff_utc, ACTIVATION_DAYS, WINDOW_START_DAYS, WINDOW_END_DAYS))
    con.executemany("INSERT INTO comparison_pairs VALUES (?,?,?)", pairs)
    for path in sorted(SQL_DIR.glob("*.sql")):
        if path.name.startswith("00_"):
            continue
        con.executescript(path.read_text(encoding="utf-8"))
    con.commit()
    return con


def table(con: sqlite3.Connection, name: str) -> list[dict]:
    return [dict(r) for r in con.execute(f"SELECT * FROM {name}")]


def segments_for(con: sqlite3.Connection, cohort: str) -> dict:
    """{'organic': (users, returned), 'paid': (...)} for one cohort; returned is None if immature."""
    rows = con.execute(
        "SELECT channel, users, returned FROM cohort_channel_retention "
        "WHERE cohort_month = ? AND channel <> 'all'", (cohort,)).fetchall()
    return {r["channel"]: (r["users"], r["returned"]) for r in rows}
