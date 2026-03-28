from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

# Allow running with: python scripts/dataset_coverage_report.py
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class HunterCoverage:
    hunter_id: str
    count: int


def count_images_in_dir(path: Path) -> int:
    if not path.exists() or not path.is_dir():
        return 0
    return sum(1 for p in path.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def get_hunter_coverages(base_dir: Path) -> list[HunterCoverage]:
    coverages: list[HunterCoverage] = []

    for hunter_id in CANONICAL_HUNTERS:
        hunter_dir = base_dir / hunter_id
        count = count_images_in_dir(hunter_dir)
        coverages.append(HunterCoverage(hunter_id=hunter_id, count=count))

    coverages.sort(key=lambda x: (x.count, x.hunter_id.lower()))
    return coverages


def summarize_badges(base_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for badge_level in ("1", "2"):
        counts[badge_level] = count_images_in_dir(base_dir / badge_level)
    return counts


def print_group(title: str, hunters: list[HunterCoverage]) -> None:
    print()
    print(title)
    print("-" * len(title))
    if not hunters:
        print("  (none)")
        return

    for item in hunters:
        print(f"  {item.hunter_id}: {item.count}")


def print_targeting_advice(
    missing: list[HunterCoverage],
    low: list[HunterCoverage],
    target_min: int,
) -> None:
    print()
    print("Targeted collection plan")
    print("------------------------")

    if not missing and not low:
        print(f"You have at least {target_min} samples for every canonical hunter.")
        print("You can shift effort toward recognizer evaluation and Discord integration.")
        return

    if missing:
        print("Highest priority: completely missing hunters")
        for item in missing:
            needed = target_min - item.count
            print(f"  {item.hunter_id}: need at least {needed} screenshot crop(s) to hit {target_min}")

    if low:
        print()
        print("Second priority: under-covered hunters")
        for item in low:
            needed = target_min - item.count
            print(f"  {item.hunter_id}: add about {needed} more crop(s) to hit {target_min}")

    print()
    print("How to target your next screenshots:")
    print("  1. Prefer screenshots that contain multiple missing/low hunters at once.")
    print("  2. Avoid screenshots full of already well-covered hunters unless they also close gaps.")
    print("  3. If a screenshot contains zero priority hunters, it is lower value.")
    print("  4. Once every hunter hits the target minimum, switch from coverage collection to confusion testing.")


def print_ranked_targets(missing: list[HunterCoverage], low: list[HunterCoverage], limit: int = 20) -> None:
    ranked = missing + low
    ranked = sorted(ranked, key=lambda x: (x.count, x.hunter_id.lower()))

    print()
    print(f"Top {min(limit, len(ranked))} collection targets")
    print("--------------------------------")
    if not ranked:
        print("  (none)")
        return

    for item in ranked[:limit]:
        print(f"  {item.hunter_id}: {item.count}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Report labeled hunter coverage and target next screenshots intentionally.")
    parser.add_argument(
        "--hunters-dir",
        default="data/labeled/hunters",
        help="Directory containing labeled hunter portrait folders. Default: data/labeled/hunters",
    )
    parser.add_argument(
        "--badges-dir",
        default="data/labeled/badges",
        help="Directory containing labeled badge folders. Default: data/labeled/badges",
    )
    parser.add_argument(
        "--target-min",
        type=int,
        default=5,
        help="Minimum desired samples per hunter before it stops being a priority. Default: 5",
    )
    parser.add_argument(
        "--good-min",
        type=int,
        default=10,
        help="A hunter with this many samples is considered comfortably covered. Default: 10",
    )
    args = parser.parse_args()

    hunters_dir = Path(args.hunters_dir)
    badges_dir = Path(args.badges_dir)

    coverages = get_hunter_coverages(hunters_dir)
    total_hunters = len(coverages)
    total_images = sum(x.count for x in coverages)

    missing = [x for x in coverages if x.count == 0]
    low = [x for x in coverages if 0 < x.count < args.target_min]
    okay = [x for x in coverages if args.target_min <= x.count < args.good_min]
    strong = [x for x in coverages if x.count >= args.good_min]

    badge_counts = summarize_badges(badges_dir)

    print("Hunter dataset coverage report")
    print("=============================")
    print(f"Canonical hunters: {total_hunters}")
    print(f"Total labeled portrait crops: {total_images}")
    print(f"Missing hunters: {len(missing)}")
    print(f"Below target minimum (< {args.target_min}): {len(low)}")
    print(f"Okay coverage ({args.target_min} to {args.good_min - 1}): {len(okay)}")
    print(f"Strong coverage (>= {args.good_min}): {len(strong)}")

    print()
    print("Badge dataset summary")
    print("---------------------")
    print(f"Awaken 1: {badge_counts.get('1', 0)}")
    print(f"Awaken 2: {badge_counts.get('2', 0)}")

    print_group("Missing hunters", missing)
    print_group(f"Under-covered hunters (< {args.target_min})", low)
    print_group(f"Okay coverage ({args.target_min} to {args.good_min - 1})", okay[:50])
    print_group(f"Strong coverage (>= {args.good_min})", strong[:50])

    print_ranked_targets(missing, low, limit=25)
    print_targeting_advice(missing, low, target_min=args.target_min)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())