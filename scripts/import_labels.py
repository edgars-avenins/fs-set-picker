from __future__ import annotations

import csv
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS


VALID_BADGES = {"0", "1", "2"}


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/import_labels.py <run_name>")
        return 1

    run_name = sys.argv[1]

    labels_file = Path("data/crops") / run_name / "predictions.csv"
    portraits_dir = Path("data/crops") / run_name / "portraits"
    badges_dir = Path("data/crops") / run_name / "badges"

    labeled_hunters_dir = Path("data/labeled/hunters")
    labeled_badges_dir = Path("data/labeled/badges")

    if not labels_file.exists():
        print(f"Missing labels file: {labels_file}")
        return 1

    canonical_set = set(CANONICAL_HUNTERS)
    imported = 0
    skipped = 0

    with labels_file.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        for row in reader:
            file_name = (row.get("file") or "").strip()
            hunter_name = (row.get("hunter") or "").strip()
            awaken = (row.get("awaken") or "").strip()

            if not file_name:
                skipped += 1
                continue

            if not hunter_name or hunter_name not in canonical_set or awaken not in VALID_BADGES:
                print(f"Skipping incomplete/invalid row: {file_name}")
                skipped += 1
                continue

            portrait_path = portraits_dir / file_name
            badge_path = badges_dir / file_name

            if not portrait_path.exists():
                print(f"Missing portrait file: {portrait_path}")
                skipped += 1
                continue

            hunter_out_dir = labeled_hunters_dir / hunter_name
            badge_out_dir = labeled_badges_dir / awaken

            hunter_out_dir.mkdir(parents=True, exist_ok=True)
            badge_out_dir.mkdir(parents=True, exist_ok=True)

            stem = Path(file_name).stem
            suffix = Path(file_name).suffix
            hunter_out_path = hunter_out_dir / f"{run_name}__{stem}{suffix}"

            i = 2
            while hunter_out_path.exists():
                hunter_out_path = hunter_out_dir / f"{run_name}__{stem}__{i}{suffix}"
                i += 1

            shutil.copy2(portrait_path, hunter_out_path)

            if badge_path.exists():
                badge_out_path = badge_out_dir / hunter_out_path.name
                shutil.copy2(badge_path, badge_out_path)

            imported += 1

    print(f"Imported: {imported}")
    print(f"Skipped: {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
