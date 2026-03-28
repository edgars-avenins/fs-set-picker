from __future__ import annotations

from collections import defaultdict
from pathlib import Path


VALID_BADGES = {"0", "1", "2"}


def normalize_hunter_name(name: str) -> str:
    return "".join(name.strip().split()).lower()


def main() -> int:
    hunters_dir = Path("data/labeled/hunters")
    badges_dir = Path("data/labeled/badges")

    issues = 0

    if not hunters_dir.exists():
        print("Missing data/labeled/hunters")
        return 1

    print("Checking hunter folders...")
    normalized_map = defaultdict(list)

    for hunter_dir in sorted(hunters_dir.iterdir()):
        if not hunter_dir.is_dir():
            continue

        folder_name = hunter_dir.name
        normalized = normalize_hunter_name(folder_name)
        normalized_map[normalized].append(folder_name)

        files = list(hunter_dir.glob("*.png"))
        if not files:
            print(f"[WARN] Empty hunter folder: {folder_name}")
            issues += 1

        if " " in folder_name:
            print(f"[WARN] Folder contains spaces: {folder_name}")
            issues += 1

    for normalized, variants in sorted(normalized_map.items()):
        if len(variants) > 1:
            print(f"[WARN] Possible duplicate hunter folders: {variants}")
            issues += 1

    print()
    print("Checking badge folders...")
    if badges_dir.exists():
        for badge_dir in sorted(badges_dir.iterdir()):
            if not badge_dir.is_dir():
                continue

            if badge_dir.name not in VALID_BADGES:
                print(f"[WARN] Invalid badge folder: {badge_dir.name}")
                issues += 1
    else:
        print("[WARN] Missing data/labeled/badges")
        issues += 1

    print()
    if issues == 0:
        print("Dataset validation passed.")
    else:
        print(f"Dataset validation found {issues} issue(s).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
