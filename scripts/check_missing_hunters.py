from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS, DISPLAY_NAME_BY_CANONICAL


VALID_BADGES = ["0", "1", "2"]


def main() -> int:
    hunters_dir = Path("data/labeled/hunters")
    badges_dir = Path("data/labeled/badges")

    if not hunters_dir.exists():
        print("Missing folder: data/labeled/hunters")
        return 1

    expected = set(CANONICAL_HUNTERS)

    # Portrait counts by hunter folder
    portrait_counts: dict[str, int] = {}
    unexpected_hunter_folders: list[str] = []

    for child in sorted(hunters_dir.iterdir()):
        if not child.is_dir():
            continue

        folder_name = child.name
        png_count = len(list(child.glob("*.png")))

        if folder_name in expected:
            portrait_counts[folder_name] = png_count
        else:
            unexpected_hunter_folders.append(folder_name)

    # Badge counts by hunter, inferred from imported filenames:
    # run_002__set1_tile4.png -> file exists inside badge folder too
    # We map badge files back to hunter by checking which hunter folder contains same filename.
    badge_counts: dict[str, dict[str, int]] = {
        hunter: {badge: 0 for badge in VALID_BADGES}
        for hunter in CANONICAL_HUNTERS
    }

    # Build reverse index: filename -> hunter
    filename_to_hunter: dict[str, str] = {}
    for hunter in CANONICAL_HUNTERS:
        hunter_dir = hunters_dir / hunter
        if not hunter_dir.exists():
            continue
        for img in hunter_dir.glob("*.png"):
            filename_to_hunter[img.name] = hunter

    unexpected_badge_folders: list[str] = []
    if badges_dir.exists():
        for badge in sorted(badges_dir.iterdir()):
            if not badge.is_dir():
                continue

            badge_name = badge.name
            if badge_name not in VALID_BADGES:
                unexpected_badge_folders.append(badge_name)
                continue

            for img in badge.glob("*.png"):
                hunter = filename_to_hunter.get(img.name)
                if hunter:
                    badge_counts[hunter][badge_name] += 1
    else:
        print("[WARN] Missing folder: data/labeled/badges")

    present_keys = sorted(k for k in CANONICAL_HUNTERS if portrait_counts.get(k, 0) > 0)
    missing_keys = sorted(k for k in CANONICAL_HUNTERS if portrait_counts.get(k, 0) == 0)

    print(f"Total hunters expected: {len(CANONICAL_HUNTERS)}")
    print(f"Present: {len(present_keys)}")
    print(f"Missing: {len(missing_keys)}")
    print()

    print("Hunter coverage:")
    for key in CANONICAL_HUNTERS:
        portraits = portrait_counts.get(key, 0)
        b0 = badge_counts[key]["0"]
        b1 = badge_counts[key]["1"]
        b2 = badge_counts[key]["2"]
        display = DISPLAY_NAME_BY_CANONICAL.get(key, key)

        print(
            f" - {display} [{key}] | portraits={portraits} | "
            f"badge0={b0} badge1={b1} badge2={b2}"
        )

    print()

    if missing_keys:
        print("Missing hunters (no portrait samples):")
        for key in missing_keys:
            print(f" - {DISPLAY_NAME_BY_CANONICAL.get(key, key)} [{key}]")
        print()

    missing_badge_0 = [k for k in CANONICAL_HUNTERS if badge_counts[k]["0"] == 0]
    missing_badge_1 = [k for k in CANONICAL_HUNTERS if badge_counts[k]["1"] == 0]
    missing_badge_2 = [k for k in CANONICAL_HUNTERS if badge_counts[k]["2"] == 0]

    print("Missing badge coverage:")
    print(f" - Missing badge0 samples: {len(missing_badge_0)}")
    for key in missing_badge_0:
        print(f"   - {DISPLAY_NAME_BY_CANONICAL.get(key, key)} [{key}]")
    print()

    print(f" - Missing badge1 samples: {len(missing_badge_1)}")
    for key in missing_badge_1:
        print(f"   - {DISPLAY_NAME_BY_CANONICAL.get(key, key)} [{key}]")
    print()

    print(f" - Missing badge2 samples: {len(missing_badge_2)}")
    for key in missing_badge_2:
        print(f"   - {DISPLAY_NAME_BY_CANONICAL.get(key, key)} [{key}]")
    print()

    if unexpected_hunter_folders:
        print("Unexpected hunter folder names:")
        for folder in unexpected_hunter_folders:
            print(f" - {folder}")
        print()

    if unexpected_badge_folders:
        print("Unexpected badge folder names:")
        for folder in unexpected_badge_folders:
            print(f" - {folder}")
        print()

    # Summary buckets for portraits
    portrait_buckets = {
        "0 portraits": [],
        "1 portrait": [],
        "2 portraits": [],
        "3+ portraits": [],
    }

    for key in CANONICAL_HUNTERS:
        count = portrait_counts.get(key, 0)
        display_name = DISPLAY_NAME_BY_CANONICAL.get(key, key)
        if count == 0:
            portrait_buckets["0 portraits"].append(display_name)
        elif count == 1:
            portrait_buckets["1 portrait"].append(display_name)
        elif count == 2:
            portrait_buckets["2 portraits"].append(display_name)
        else:
            portrait_buckets["3+ portraits"].append(display_name)

    print("Portrait coverage summary:")
    for label, names in portrait_buckets.items():
        print(f" - {label}: {len(names)}")
    print()

    # Summary buckets for badges
    badge_complete = []
    badge_partial = []
    badge_none = []

    for key in CANONICAL_HUNTERS:
        b0 = badge_counts[key]["0"]
        b1 = badge_counts[key]["1"]
        b2 = badge_counts[key]["2"]

        have = sum(1 for x in [b0, b1, b2] if x > 0)
        display_name = DISPLAY_NAME_BY_CANONICAL.get(key, key)

        if have == 0:
            badge_none.append(display_name)
        elif have == 3:
            badge_complete.append(display_name)
        else:
            badge_partial.append(display_name)

    print("Badge coverage summary:")
    print(f" - No badge coverage at all: {len(badge_none)}")
    print(f" - Partial badge coverage:   {len(badge_partial)}")
    print(f" - Full badge coverage:      {len(badge_complete)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
