from __future__ import annotations

import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.recognizer import match_all_portraits, score_to_confidence


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/predict_to_csv.py <run_name>")
        return 1

    run_name = sys.argv[1]

    portraits_dir = Path("data/crops") / run_name / "portraits"
    output_file = Path("data/crops") / run_name / "predictions.csv"

    results = match_all_portraits(
        portraits_dir=portraits_dir,
        labeled_dir="data/labeled/hunters",
        top_k=3,
    )

    with output_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "file",
            "predicted_hunter",
            "confidence",
            "alt_2",
            "alt_3",
            "hunter",
            "awaken",
        ])

        for file_name, matches in sorted(results.items()):
            top1 = matches[0] if len(matches) > 0 else None
            top2 = matches[1] if len(matches) > 1 else None
            top3 = matches[2] if len(matches) > 2 else None

            predicted_hunter = top1.hunter if top1 else ""
            confidence = score_to_confidence(top1.score) if top1 else ""
            alt_2 = top2.hunter if top2 else ""
            alt_3 = top3.hunter if top3 else ""

            writer.writerow([
                file_name,
                predicted_hunter,
                confidence,
                alt_2,
                alt_3,
                predicted_hunter,
                "",
            ])

    print(f"Created: {output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
