from __future__ import annotations

import shutil
from pathlib import Path

VALID_BADGES = {"0", "1", "2"}


def normalize_hunter_name(name: str) -> str:
    return "".join(name.strip().split())


def main() -> int:
    portraits_dir = Path("data/crops/portraits")
    badges_dir = Path("data/crops/badges")

    labeled_hunters_dir = Path("data/labeled/hunters")
    labeled_badges_dir = Path("data/labeled/badges")

    portrait_files = sorted(portraits_dir.glob("*.png"))

    if not portrait_files:
        print("No portrait crops found in data/crops/portraits")
        return 1

    for portrait_path in portrait_files:
        badge_path = badges_dir / portrait_path.name

        print()
        print("=" * 60)
        print(f"Crop: {portrait_path.name}")
        print(f"Portrait: {portrait_path}")
        print(f"Badge:    {badge_path}")

        # Open files in Windows default viewer from WSL
        try:
            import subprocess
            subprocess.Popen(["explorer.exe", str(portrait_path).replace("/", "\\")])
            if badge_path.exists():
                subprocess.Popen(["explorer.exe", str(badge_path).replace("/", "\\")])
        except Exception:
            pass

        hunter_name = input("Hunter name (e.g. Thor, Ancient One, Tiki Tiki) [blank to skip, q to quit]: ").strip()
        if hunter_name.lower() == "q":
            print("Stopping.")
            return 0
        if not hunter_name:
            print("Skipped.")
            continue

        badge_level = input("Awaken level [0, 1, 2]: ").strip()
        if badge_level not in VALID_BADGES:
            print("Invalid awaken level, skipped.")
            continue

        hunter_key = normalize_hunter_name(hunter_name)
        hunter_out_dir = labeled_hunters_dir / hunter_key
        badge_out_dir = labeled_badges_dir / badge_level

        hunter_out_dir.mkdir(parents=True, exist_ok=True)
        badge_out_dir.mkdir(parents=True, exist_ok=True)

        # Keep original crop filename so we know source tile
        hunter_out_path = hunter_out_dir / portrait_path.name
        shutil.copy2(portrait_path, hunter_out_path)

        if badge_path.exists():
            badge_out_path = badge_out_dir / badge_path.name
            shutil.copy2(badge_path, badge_out_path)

        print(f"Saved hunter crop -> {hunter_out_path}")
        if badge_path.exists():
            print(f"Saved badge crop  -> {badge_out_path}")

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
