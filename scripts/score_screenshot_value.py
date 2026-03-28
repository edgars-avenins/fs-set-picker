from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Allow running with: python scripts/score_screenshot_value.py
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class HunterCount:
    hunter_id: str
    count: int


@dataclass
class TileInfo:
    file: str
    hunter_id: str
    confidence: float
    source: str  # "hunter" or "predicted_hunter"


@dataclass
class RunScore:
    run_name: str
    score: float
    total_tiles: int
    unique_hunters: int
    missing_hits: int
    low_hits: int
    okay_hits: int
    strong_hits: int
    low_conf_tiles: int
    invalid_tiles: int
    hunters: list[str]


def count_images_in_dir(path: Path) -> int:
    if not path.exists() or not path.is_dir():
        return 0
    return sum(1 for p in path.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def get_hunter_counts(hunters_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for hunter_id in CANONICAL_HUNTERS:
        counts[hunter_id] = count_images_in_dir(hunters_dir / hunter_id)
    return counts


def parse_confidence(value: str | None) -> float:
    if value is None:
        return 0.0
    value = value.strip()
    if not value:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def pick_hunter_id(row: dict[str, str]) -> tuple[str | None, str]:
    """
    Prefer manually corrected 'hunter' column if present and non-empty.
    Otherwise fall back to 'predicted_hunter'.
    """
    hunter = (row.get("hunter") or "").strip()
    if hunter:
        return hunter, "hunter"

    predicted = (row.get("predicted_hunter") or "").strip()
    if predicted:
        return predicted, "predicted_hunter"

    return None, "none"


def read_predictions_csv(csv_path: Path) -> list[TileInfo]:
    tiles: list[TileInfo] = []

    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            hunter_id, source = pick_hunter_id(row)
            if not hunter_id:
                continue

            confidence = parse_confidence(row.get("confidence"))
            file_name = (row.get("file") or "").strip()

            tiles.append(
                TileInfo(
                    file=file_name,
                    hunter_id=hunter_id,
                    confidence=confidence,
                    source=source,
                )
            )

    return tiles


def find_run_dirs(crops_dir: Path, run_filter: str | None = None) -> list[Path]:
    run_dirs = []
    pattern = re.compile(r"^run_(\d{3})$")

    for path in crops_dir.iterdir():
        if not path.is_dir():
            continue
        if not pattern.match(path.name):
            continue
        if run_filter and path.name < run_filter:
            continue
        run_dirs.append(path)

    run_dirs.sort(key=lambda p: p.name)
    return run_dirs


def score_tile_value(
    hunter_id: str,
    existing_count: int,
    target_min: int,
    good_min: int,
    confidence: float,
    confidence_floor: float,
) -> tuple[float, str]:
    """
    Score one tile based on how useful it is for coverage.

    Higher score = better screenshot value.
    """
    if hunter_id not in CANONICAL_HUNTERS:
        return -5.0, "invalid"

    # Coverage tier score
    if existing_count == 0:
        base = 20.0
        tier = "missing"
    elif existing_count < target_min:
        # Still very valuable
        base = 12.0 + float(target_min - existing_count)
        tier = "low"
    elif existing_count < good_min:
        base = 4.0
        tier = "okay"
    else:
        base = 0.5
        tier = "strong"

    # Confidence multiplier:
    # if you have low-confidence predictions, they still may be useful,
    # but they are less reliable as screenshot targeting evidence.
    if confidence <= 0:
        multiplier = 0.75
    elif confidence < confidence_floor:
        multiplier = 0.70
    elif confidence < 80:
        multiplier = 0.90
    else:
        multiplier = 1.00

    return base * multiplier, tier


def score_run(
    run_dir: Path,
    counts: dict[str, int],
    target_min: int,
    good_min: int,
    confidence_floor: float,
) -> RunScore | None:
    csv_path = run_dir / "predictions.csv"
    if not csv_path.exists():
        return None

    tiles = read_predictions_csv(csv_path)
    if not tiles:
        return RunScore(
            run_name=run_dir.name,
            score=0.0,
            total_tiles=0,
            unique_hunters=0,
            missing_hits=0,
            low_hits=0,
            okay_hits=0,
            strong_hits=0,
            low_conf_tiles=0,
            invalid_tiles=0,
            hunters=[],
        )

    # Deduplicate within a screenshot:
    # if the same hunter appears multiple times in one run, first copy is worth most,
    # later copies are worth much less for coverage.
    seen_per_run: dict[str, int] = {}

    total_score = 0.0
    missing_hits = 0
    low_hits = 0
    okay_hits = 0
    strong_hits = 0
    low_conf_tiles = 0
    invalid_tiles = 0

    unique_hunters_in_order: list[str] = []

    for tile in tiles:
        if tile.hunter_id not in CANONICAL_HUNTERS:
            total_score -= 5.0
            invalid_tiles += 1
            continue

        if tile.confidence < confidence_floor:
            low_conf_tiles += 1

        existing_count = counts.get(tile.hunter_id, 0)
        tile_score, tier = score_tile_value(
            hunter_id=tile.hunter_id,
            existing_count=existing_count,
            target_min=target_min,
            good_min=good_min,
            confidence=tile.confidence,
            confidence_floor=confidence_floor,
        )

        # Duplicate discount inside the same screenshot/run
        duplicate_index = seen_per_run.get(tile.hunter_id, 0)
        if duplicate_index == 0:
            duplicate_multiplier = 1.0
            unique_hunters_in_order.append(tile.hunter_id)
        elif duplicate_index == 1:
            duplicate_multiplier = 0.35
        else:
            duplicate_multiplier = 0.10

        seen_per_run[tile.hunter_id] = duplicate_index + 1
        total_score += tile_score * duplicate_multiplier

        if tier == "missing":
            missing_hits += 1
        elif tier == "low":
            low_hits += 1
        elif tier == "okay":
            okay_hits += 1
        elif tier == "strong":
            strong_hits += 1
        elif tier == "invalid":
            invalid_tiles += 1

    return RunScore(
        run_name=run_dir.name,
        score=round(total_score, 2),
        total_tiles=len(tiles),
        unique_hunters=len(set(unique_hunters_in_order)),
        missing_hits=missing_hits,
        low_hits=low_hits,
        okay_hits=okay_hits,
        strong_hits=strong_hits,
        low_conf_tiles=low_conf_tiles,
        invalid_tiles=invalid_tiles,
        hunters=unique_hunters_in_order,
    )


def print_summary(scores: list[RunScore], top_n: int) -> None:
    if not scores:
        print("No scored runs found.")
        return

    headers = [
        "run",
        "score",
        "tiles",
        "unique",
        "missing",
        "low",
        "okay",
        "strong",
        "low_conf",
        "invalid",
    ]
    widths = {h: len(h) for h in headers}

    rows = []
    for s in scores[:top_n]:
        row = {
            "run": s.run_name,
            "score": f"{s.score:.2f}",
            "tiles": str(s.total_tiles),
            "unique": str(s.unique_hunters),
            "missing": str(s.missing_hits),
            "low": str(s.low_hits),
            "okay": str(s.okay_hits),
            "strong": str(s.strong_hits),
            "low_conf": str(s.low_conf_tiles),
            "invalid": str(s.invalid_tiles),
        }
        rows.append(row)
        for k, v in row.items():
            widths[k] = max(widths[k], len(v))

    def fmt(row: dict[str, str]) -> str:
        return " | ".join(row[h].ljust(widths[h]) for h in headers)

    print()
    print("Screenshot value ranking")
    print("========================")
    print(fmt({h: h for h in headers}))
    print("-+-".join("-" * widths[h] for h in headers))
    for row in rows:
        print(fmt(row))


def print_run_details(scores: list[RunScore], limit: int) -> None:
    print()
    print(f"Top {min(limit, len(scores))} runs worth reviewing")
    print("================================")

    for s in scores[:limit]:
        print()
        print(f"{s.run_name}  score={s.score:.2f}")
        print(
            f"  tiles={s.total_tiles}, unique={s.unique_hunters}, "
            f"missing={s.missing_hits}, low={s.low_hits}, "
            f"okay={s.okay_hits}, strong={s.strong_hits}, "
            f"low_conf={s.low_conf_tiles}, invalid={s.invalid_tiles}"
        )
        print(f"  hunters: {', '.join(s.hunters[:20])}")


def print_target_advice(scores: list[RunScore]) -> None:
    print()
    print("How to use this")
    print("===============")
    print("Review the highest-scoring runs first.")
    print("A run is most worth keeping if it contains missing or under-covered hunters.")
    print("Runs full of already strong-coverage hunters are lower value.")
    print("If a high-scoring run also has many low-confidence tiles, inspect it manually before importing labels.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Score crop runs by how useful they are for closing hunter coverage gaps.")
    parser.add_argument(
        "--crops-dir",
        default="data/crops",
        help="Base crops directory containing run_### folders. Default: data/crops",
    )
    parser.add_argument(
        "--hunters-dir",
        default="data/labeled/hunters",
        help="Labeled hunter portrait dataset directory. Default: data/labeled/hunters",
    )
    parser.add_argument(
        "--from-run",
        default="run_008",
        help="Only score runs >= this name. Default: run_008",
    )
    parser.add_argument(
        "--target-min",
        type=int,
        default=5,
        help="Hunters below this count are still a priority. Default: 5",
    )
    parser.add_argument(
        "--good-min",
        type=int,
        default=10,
        help="Hunters at or above this count are considered well-covered. Default: 10",
    )
    parser.add_argument(
        "--confidence-floor",
        type=float,
        default=60.0,
        help="Predictions below this confidence are treated as less reliable. Default: 60",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=20,
        help="How many runs to show in the ranking table. Default: 20",
    )
    args = parser.parse_args()

    crops_dir = Path(args.crops_dir)
    hunters_dir = Path(args.hunters_dir)

    if not crops_dir.exists():
        print(f"Crops directory does not exist: {crops_dir}")
        return 1

    if not hunters_dir.exists():
        print(f"Hunters directory does not exist: {hunters_dir}")
        return 1

    counts = get_hunter_counts(hunters_dir)
    run_dirs = find_run_dirs(crops_dir, run_filter=args.from_run)

    scores: list[RunScore] = []
    for run_dir in run_dirs:
        result = score_run(
            run_dir=run_dir,
            counts=counts,
            target_min=args.target_min,
            good_min=args.good_min,
            confidence_floor=args.confidence_floor,
        )
        if result is not None:
            scores.append(result)

    scores.sort(key=lambda s: (-s.score, s.run_name))

    print_summary(scores, top_n=args.top_n)
    print_run_details(scores, limit=min(10, args.top_n))
    print_target_advice(scores)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())