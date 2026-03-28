from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable

from app.cropper import save_tile_crops, load_image, detect_tiles


SCREENSHOT_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def find_matching_screenshots(screenshots_dir: Path) -> list[Path]:
    """
    Match files like:
    - test.jpg
    - test.png
    - test1.jpg
    - test2.png
    - ...
    - test10.jpg

    Does NOT match things like:
    - test_1.jpg
    - mytest1.jpg
    - latest_test1.jpg
    """
    pattern = re.compile(r"^test(\d+)?$", re.IGNORECASE)

    matches: list[tuple[int, Path]] = []

    for path in screenshots_dir.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in SCREENSHOT_EXTS:
            continue

        stem = path.stem
        m = pattern.match(stem)
        if not m:
            continue

        number_str = m.group(1)
        sort_num = int(number_str) if number_str is not None else 0
        matches.append((sort_num, path))

    matches.sort(key=lambda x: (x[0], x[1].name.lower()))
    return [path for _, path in matches]


def next_run_dir(base_dir: Path) -> Path:
    """
    Create the next run directory like:
    data/crops/run_001
    data/crops/run_002
    """
    base_dir.mkdir(parents=True, exist_ok=True)

    existing = []
    for path in base_dir.iterdir():
        if not path.is_dir():
            continue
        m = re.match(r"^run_(\d{3})$", path.name)
        if m:
            existing.append(int(m.group(1)))

    next_num = max(existing, default=0) + 1
    run_dir = base_dir / f"run_{next_num:03d}"
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def count_pngs(folder: Path) -> int:
    if not folder.exists():
        return 0
    return sum(1 for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".png")


def summarize_tiles(image_path: Path, full_tiles_dir: Path) -> tuple[int, int, int]:
    """
    Re-run tile detection to get console summary numbers for the batch table.
    Returns:
      candidate_like_tile_count, tiles_built, badge_valid_count

    Here candidate_like_tile_count is approximated from detect_tiles output length only if needed.
    Since detect_tiles already prints detailed logs, this summary stays lightweight.
    """
    image = load_image(image_path)
    tiles = detect_tiles(image, output_dir=full_tiles_dir)
    tiles_built = len(tiles)
    badge_valid_count = sum(1 for t in tiles if t.badge_valid)
    sets_found = len({t.set_index for t in tiles})
    return sets_found, tiles_built, badge_valid_count


def print_summary(rows: Iterable[dict]) -> None:
    rows = list(rows)
    if not rows:
        print("No matching screenshots found.")
        return

    headers = ["file", "run", "sets", "tiles", "badge_valid", "status"]
    widths = {h: len(h) for h in headers}

    for row in rows:
        for h in headers:
            widths[h] = max(widths[h], len(str(row[h])))

    def fmt(row: dict) -> str:
        return " | ".join(str(row[h]).ljust(widths[h]) for h in headers)

    print()
    print(fmt({h: h for h in headers}))
    print("-+-".join("-" * widths[h] for h in headers))
    for row in rows:
        print(fmt(row))


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch run Hunt Royale cropper on test/test1/test2... screenshots.")
    parser.add_argument(
        "--screenshots-dir",
        default="data/screenshots",
        help="Directory containing screenshots. Default: data/screenshots",
    )
    parser.add_argument(
        "--crops-dir",
        default="data/crops",
        help="Base output directory for crop runs. Default: data/crops",
    )
    args = parser.parse_args()

    screenshots_dir = Path(args.screenshots_dir)
    crops_dir = Path(args.crops_dir)

    if not screenshots_dir.exists():
        print(f"Screenshots directory does not exist: {screenshots_dir}")
        return 1

    matches = find_matching_screenshots(screenshots_dir)

    if not matches:
        print("No screenshots matched names like test, test1, test2 ... test10")
        return 1

    print("Matched screenshots:")
    for path in matches:
        print(f" - {path.name}")

    summary_rows: list[dict] = []

    for image_path in matches:
        run_dir = next_run_dir(crops_dir)
        full_tiles_dir = run_dir / "full_tiles"

        print()
        print(f"Processing {image_path.name} -> {run_dir.name}")

        try:
            saved = save_tile_crops(
                image_path=image_path,
                output_dir=full_tiles_dir,
                save_debug_overlay=True,
            )

            sets_found, tiles_built, badge_valid_count = summarize_tiles(
                image_path=image_path,
                full_tiles_dir=full_tiles_dir,
            )

            expected_tiles = sets_found * 10
            status = "OK" if tiles_built == expected_tiles and badge_valid_count == tiles_built else "CHECK"

            summary_rows.append(
                {
                    "file": image_path.name,
                    "run": run_dir.name,
                    "sets": sets_found,
                    "tiles": tiles_built,
                    "badge_valid": f"{badge_valid_count}/{tiles_built}",
                    "status": status,
                }
            )

            print("Saved files:")
            for path in saved:
                print(f" - {path}")

        except Exception as exc:
            summary_rows.append(
                {
                    "file": image_path.name,
                    "run": run_dir.name,
                    "sets": "-",
                    "tiles": "-",
                    "badge_valid": "-",
                    "status": f"ERROR: {exc}",
                }
            )
            print(f"ERROR while processing {image_path.name}: {exc}")

    print_summary(summary_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())