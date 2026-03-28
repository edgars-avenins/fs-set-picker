from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.cropper import save_tile_crops


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: python scripts/run_cropper.py <image_path> <run_name>")
        print("Example: python scripts/run_cropper.py data/screenshots/test2.jpg run_002")
        return 1

    image_path = Path(sys.argv[1])
    run_name = sys.argv[2]

    if not image_path.exists():
        print(f"Image not found: {image_path}")
        return 1

    output_dir = Path("data/crops") / run_name / "full_tiles"
    saved = save_tile_crops(image_path=image_path, output_dir=output_dir, save_debug_overlay=True)

    print("Saved files:")
    for path in saved:
        print(f" - {path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())