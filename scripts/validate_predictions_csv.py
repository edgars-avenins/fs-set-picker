from __future__ import annotations

import csv
import sys
from difflib import get_close_matches
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS, normalize_to_canonical


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/validate_predictions_csv.py <run_name>")
        return 1

    run_name = sys.argv[1]
    csv_path = Path("data/crops") / run_name / "predictions.csv"

    if not csv_path.exists():
        print(f"Missing file: {csv_path}")
        return 1

    canonical_set = set(CANONICAL_HUNTERS)

    issues = 0
    checked = 0

    with csv_path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        required_columns = {"file", "hunter", "awaken"}
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            print(f"Missing required columns: {sorted(missing_columns)}")
            return 1

        for row_num, row in enumerate(reader, start=2):
            file_name = (row.get("file") or "").strip()
            hunter = (row.get("hunter") or "").strip()
            awaken = (row.get("awaken") or "").strip()

            if not file_name:
                continue

            checked += 1

            if not hunter:
                print(f"[WARN] Row {row_num} ({file_name}): hunter is blank")
                issues += 1
            elif hunter not in canonical_set:
                normalized = normalize_to_canonical(hunter)
                suggestions = get_close_matches(normalized, CANONICAL_HUNTERS, n=3, cutoff=0.55)
                print(f"[WARN] Row {row_num} ({file_name}): unknown hunter '{hunter}'")
                if suggestions:
                    print(f"       Did you mean: {', '.join(suggestions)}")
                issues += 1

            if awaken not in {"0", "1", "2"}:
                print(f"[WARN] Row {row_num} ({file_name}): invalid awaken '{awaken}' (expected 0, 1, or 2)")
                issues += 1

    print()
    print(f"Checked rows: {checked}")

    if issues == 0:
        print("predictions.csv validation passed.")
        return 0

    print(f"Found {issues} issue(s). Fix predictions.csv before import.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
