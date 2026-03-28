from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.recognizer import match_all_portraits, score_to_confidence


def main() -> int:
    results = match_all_portraits(
        portraits_dir="data/crops/portraits",
        labeled_dir="data/labeled/hunters",
        top_k=3,
    )

    for file_name, matches in results.items():
        print()
        print("=" * 72)
        print(file_name)

        for idx, match in enumerate(matches, start=1):
            confidence = score_to_confidence(match.score)
            print(
                f"{idx}. hunter={match.hunter:<20} "
                f"score={match.score:6.2f} "
                f"confidence={confidence:5.1f}% "
                f"source={match.source_file.name}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
