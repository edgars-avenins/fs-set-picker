from __future__ import annotations

import csv
from pathlib import Path


def main() -> int:
    portraits_dir = Path("data/crops/portraits")
    out_file = Path("data/labels.csv")

    portrait_files = sorted(portraits_dir.glob("*.png"))
    if not portrait_files:
        print("No portrait crops found in data/crops/portraits")
        return 1

    out_file.parent.mkdir(parents=True, exist_ok=True)

    with out_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "hunter", "awaken"])
        for path in portrait_files:
            writer.writerow([path.name, "", ""])

    print(f"Created template: {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
