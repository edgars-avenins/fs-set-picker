from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import csv

import cv2
import numpy as np
from PIL import Image, ImageDraw


EXPECTED_SETS = 3
ROWS_PER_SET = 2
TOP_ROW_TILES = 6
BOTTOM_ROW_TILES = 4
TILES_PER_SET = TOP_ROW_TILES + BOTTOM_ROW_TILES


@dataclass
class CropBox:
    left: int
    top: int
    right: int
    bottom: int

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def center_x(self) -> float:
        return (self.left + self.right) / 2

    @property
    def center_y(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass
class TileCrop:
    set_index: int
    tile_index: int
    box: CropBox
    badge_score: float
    badge_valid: bool


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def pil_to_bgr(img: Image.Image) -> np.ndarray:
    arr = np.array(img)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def load_image(image_path: str | Path) -> Image.Image:
    return Image.open(image_path).convert("RGB")


def clamp_box(box: CropBox, width: int, height: int) -> CropBox:
    left = max(0, min(box.left, width - 1))
    top = max(0, min(box.top, height - 1))
    right = max(left + 1, min(box.right, width))
    bottom = max(top + 1, min(box.bottom, height))
    return CropBox(left, top, right, bottom)


def contour_to_box(contour) -> CropBox:
    x, y, w, h = cv2.boundingRect(contour)
    return CropBox(x, y, x + w, y + h)


def iou(a: CropBox, b: CropBox) -> float:
    x1 = max(a.left, b.left)
    y1 = max(a.top, b.top)
    x2 = min(a.right, b.right)
    y2 = min(a.bottom, b.bottom)

    inter_w = max(0, x2 - x1)
    inter_h = max(0, y2 - y1)
    inter = inter_w * inter_h
    if inter == 0:
        return 0.0

    area_a = a.width * a.height
    area_b = b.width * b.height
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def dedupe_boxes(boxes: List[CropBox], overlap_threshold: float = 0.35) -> List[CropBox]:
    # Prefer bigger boxes when overlaps occur
    boxes = sorted(boxes, key=lambda b: (-(b.width * b.height), b.top, b.left))
    kept: List[CropBox] = []

    for box in boxes:
        if any(iou(box, existing) > overlap_threshold for existing in kept):
            continue
        kept.append(box)

    kept.sort(key=lambda b: (b.top, b.left))
    return kept

def is_reasonable_tile(box: CropBox, image_width: int, image_height: int) -> bool:
    w = box.width
    h = box.height

    # Real tiles in your screenshots are roughly square and can be bigger
    # than my previous upper height bound allowed.
    if w < image_width * 0.02 or w > image_width * 0.16:
        return False
    if h < image_height * 0.02 or h > image_height * 0.32:
        return False

    ratio = w / h
    if ratio < 0.70 or ratio > 1.20:
        return False

    return True


def save_mask(mask: np.ndarray, path: Path) -> None:
    Image.fromarray(mask).save(path)


def detect_orange_tile_candidates(image: Image.Image, output_dir: Path) -> List[CropBox]:
    """
    Detect likely tile boxes from orange/gold tile borders.

    Important change:
    - detect a filled orange mask first
    - then convert it into a border/rim mask so contours follow the tile frame
      instead of giant filled blobs
    """
    bgr = pil_to_bgr(image)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    image_height, image_width = bgr.shape[:2]

    # Hunt Royale tile borders skew orange/gold, sometimes slightly red-orange.
    lower_1 = np.array([0, 80, 80], dtype=np.uint8)
    upper_1 = np.array([22, 255, 255], dtype=np.uint8)

    lower_2 = np.array([10, 40, 140], dtype=np.uint8)
    upper_2 = np.array([35, 255, 255], dtype=np.uint8)

    mask_1 = cv2.inRange(hsv, lower_1, upper_1)
    mask_2 = cv2.inRange(hsv, lower_2, upper_2)
    fill_mask = cv2.bitwise_or(mask_1, mask_2)

    kernel3 = np.ones((3, 3), np.uint8)
    kernel5 = np.ones((5, 5), np.uint8)

    fill_mask = cv2.morphologyEx(fill_mask, cv2.MORPH_OPEN, kernel3)
    fill_mask = cv2.morphologyEx(fill_mask, cv2.MORPH_CLOSE, kernel5)

    # Convert filled orange regions into a border mask.
    # This helps separate tiles instead of treating large filled regions as one blob.
    eroded = cv2.erode(fill_mask, kernel5, iterations=1)
    border_mask = cv2.subtract(fill_mask, eroded)

    border_mask = cv2.morphologyEx(border_mask, cv2.MORPH_CLOSE, kernel3)
    border_mask = cv2.dilate(border_mask, kernel3, iterations=1)

    save_mask(fill_mask, output_dir / "debug_mask_orange_fill.png")
    save_mask(border_mask, output_dir / "debug_mask_orange.png")

    contours, _ = cv2.findContours(border_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes: List[CropBox] = []
    rejected: list[tuple[int, int, int, float]] = []

    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 60:
            continue

        box = contour_to_box(contour)
        ratio = box.width / box.height if box.height else 999.0

        if not is_reasonable_tile(box, image_width, image_height):
            rejected.append((box.width, box.height, int(area), ratio))
            continue

        pad_x = int(box.width * 0.04)
        pad_y = int(box.height * 0.05)

        padded = CropBox(
            box.left - pad_x,
            box.top - pad_y,
            box.right + pad_x,
            box.bottom + pad_y,
        )
        boxes.append(clamp_box(padded, image_width, image_height))

    boxes = dedupe_boxes(boxes, overlap_threshold=0.35)

    print(f"orange contours found: {len(contours)}")
    print(f"candidate boxes accepted: {len(boxes)}")
    if rejected:
        preview = ", ".join(
            f"{w}x{h}/a{a}/r{r:.2f}" for w, h, a, r in rejected[:10]
        )
        print(f"rejected contour boxes (first 10): {preview}")

    return boxes


def group_into_rows(boxes: List[CropBox]) -> List[List[CropBox]]:
    if not boxes:
        return []

    boxes = sorted(boxes, key=lambda b: (b.center_y, b.center_x))
    rows: List[List[CropBox]] = []

    for box in boxes:
        placed = False

        for row in rows:
            row_center_y = sum(b.center_y for b in row) / len(row)
            avg_h = sum(b.height for b in row) / len(row)

            if abs(box.center_y - row_center_y) <= avg_h * 0.60:
                row.append(box)
                placed = True
                break

        if not placed:
            rows.append([box])

    for row in rows:
        row.sort(key=lambda b: b.center_x)

    rows.sort(key=lambda row: min(b.top for b in row))

    # Drop tiny/noisy rows
    rows = [row for row in rows if len(row) >= 3]
    return rows


def median_box_size(boxes: List[CropBox]) -> tuple[int, int]:
    widths = [b.width for b in boxes]
    heights = [b.height for b in boxes]
    return int(np.median(widths)), int(np.median(heights))


def normalize_row_to_fixed_boxes(
    row: List[CropBox],
    target_count: int,
    expected_width: int,
    expected_height: int,
    image_width: int,
    image_height: int,
) -> Optional[List[CropBox]]:
    """
    Normalize a detected row to an exact number of boxes.

    Important:
    - top row should normalize to 6
    - bottom row should normalize to 4

    Strategy:
    - if already exact, keep it
    - otherwise estimate target centers from the existing row span
    - assign nearest detected boxes
    - synthesize only genuinely missing positions
    """
    if len(row) < max(2, target_count - 2):
        return None

    row = sorted(row, key=lambda b: b.center_x)

    if len(row) == target_count:
        return [clamp_box(b, image_width, image_height) for b in row]

    min_x = min(b.center_x for b in row)
    max_x = max(b.center_x for b in row)

    if max_x <= min_x:
        return None

    target_centers = np.linspace(min_x, max_x, target_count)
    assigned: List[Optional[CropBox]] = [None] * target_count

    for box in row:
        distances = [abs(box.center_x - tc) for tc in target_centers]
        idx = int(np.argmin(distances))

        current = assigned[idx]
        if current is None:
            assigned[idx] = box
        else:
            if abs(box.center_x - target_centers[idx]) < abs(current.center_x - target_centers[idx]):
                assigned[idx] = box

    row_center_y = sum(b.center_y for b in row) / len(row)

    normalized: List[CropBox] = []
    for idx, maybe_box in enumerate(assigned):
        if maybe_box is not None:
            normalized.append(clamp_box(maybe_box, image_width, image_height))
            continue

        cx = target_centers[idx]
        left = int(round(cx - expected_width / 2))
        top = int(round(row_center_y - expected_height / 2))
        right = left + expected_width
        bottom = top + expected_height

        synth = clamp_box(CropBox(left, top, right, bottom), image_width, image_height)
        normalized.append(synth)

    normalized.sort(key=lambda b: b.center_x)
    return normalized


def pair_rows_into_sets(rows: List[List[CropBox]]) -> List[List[List[CropBox]]]:
    """
    Pair consecutive rows that are close vertically into sets.
    """
    if len(rows) < 2:
        return []

    rows = sorted(rows, key=lambda row: min(b.top for b in row))
    sets: List[List[List[CropBox]]] = []

    i = 0
    while i < len(rows) - 1:
        r1 = rows[i]
        r2 = rows[i + 1]

        r1_top = min(b.top for b in r1)
        r2_top = min(b.top for b in r2)
        avg_h = np.median([b.height for b in r1 + r2])

        vertical_gap = r2_top - r1_top
        if avg_h * 0.60 <= vertical_gap <= avg_h * 2.30:
            sets.append([r1, r2])
            i += 2
        else:
            i += 1

    return sets[:EXPECTED_SETS]


def crop_portrait_from_tile(tile_image: Image.Image) -> Image.Image:
    w, h = tile_image.size

    # Keep most of the tile, but remove the right/bottom where the awaken badge sits.
    left = int(w * 0.03)
    top = int(h * 0.02)
    right = int(w * 0.90)
    bottom = int(h * 0.79)

    return tile_image.crop((left, top, right, bottom))


def crop_badge_from_tile(tile_image: Image.Image) -> Image.Image:
    w, h = tile_image.size

    # Bottom-right awaken badge
    left = int(w * 0.64)
    top = int(h * 0.58)
    right = int(w * 0.98)
    bottom = int(h * 0.98)

    return tile_image.crop((left, top, right, bottom))


def badge_presence_score(tile_image: Image.Image) -> float:
    """
    Returns a simple confidence-like score that the badge region contains visible badge content.
    Since your current rule is "all hunters are Awaken 1+", absence here is a crop warning.
    """
    badge_img = crop_badge_from_tile(tile_image)
    bgr = pil_to_bgr(badge_img)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    # Count non-dark / somewhat saturated pixels
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]

    interesting = ((sat > 40) & (val > 70)).astype(np.uint8)
    score = float(np.mean(interesting))
    return score


def badge_is_valid(tile_image: Image.Image, threshold: float = 0.10) -> tuple[bool, float]:
    score = badge_presence_score(tile_image)
    return score >= threshold, score


def build_tiles_from_sets(
    sets: List[List[List[CropBox]]],
    image_width: int,
    image_height: int,
) -> List[CropBox]:
    """
    Convert row pairs into a flat ordered list of tile boxes.

    Actual Hunt Royale set layout:
    - top row = 6 tiles
    - bottom row = 4 tiles

    Final ordering per set:
    - top row left->right = tiles 1..6
    - bottom row left->right = tiles 7..10
    """
    all_detected_boxes = [b for set_rows in sets for row in set_rows for b in row]
    if not all_detected_boxes:
        return []

    expected_width, expected_height = median_box_size(all_detected_boxes)
    ordered_boxes: List[CropBox] = []

    for set_rows in sets:
        top_row, bottom_row = set_rows

        top_norm = normalize_row_to_fixed_boxes(
            top_row,
            target_count=TOP_ROW_TILES,
            expected_width=expected_width,
            expected_height=expected_height,
            image_width=image_width,
            image_height=image_height,
        )
        bottom_norm = normalize_row_to_fixed_boxes(
            bottom_row,
            target_count=BOTTOM_ROW_TILES,
            expected_width=expected_width,
            expected_height=expected_height,
            image_width=image_width,
            image_height=image_height,
        )

        if top_norm is None or bottom_norm is None:
            continue

        ordered_boxes.extend(top_norm)
        ordered_boxes.extend(bottom_norm)

    return ordered_boxes


def detect_tiles(
    image: Image.Image,
    output_dir: Path,
) -> List[TileCrop]:
    image_width, image_height = image.size

    candidate_boxes = detect_orange_tile_candidates(image, output_dir=output_dir)
    rows = group_into_rows(candidate_boxes)
    raw_sets = pair_rows_into_sets(rows)
    ordered_boxes = build_tiles_from_sets(raw_sets, image_width=image_width, image_height=image_height)

    tiles: List[TileCrop] = []
    for idx, box in enumerate(ordered_boxes):
        set_index = (idx // TILES_PER_SET) + 1
        tile_index = (idx % TILES_PER_SET) + 1

        tile_img = image.crop(box.as_tuple())
        badge_valid, badge_score = badge_is_valid(tile_img)

        tiles.append(
            TileCrop(
                set_index=set_index,
                tile_index=tile_index,
                box=box,
                badge_score=badge_score,
                badge_valid=badge_valid,
            )
        )

    print(f"candidate boxes: {len(candidate_boxes)}")
    print(f"rows: {[len(r) for r in rows]}")
    print(f"sets found: {len(raw_sets)}")
    print(f"tiles built: {len(tiles)}")
    print(f"badge-valid tiles: {sum(1 for t in tiles if t.badge_valid)}/{len(tiles)}")

    return tiles


def save_manifest_csv(output_dir: Path, tiles: List[TileCrop]) -> Path:
    manifest_path = output_dir.parent / "crop_manifest.csv"

    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "set_index",
                "tile_index",
                "left",
                "top",
                "right",
                "bottom",
                "width",
                "height",
                "badge_score",
                "badge_valid",
            ]
        )

        for tile in tiles:
            writer.writerow(
                [
                    tile.set_index,
                    tile.tile_index,
                    tile.box.left,
                    tile.box.top,
                    tile.box.right,
                    tile.box.bottom,
                    tile.box.width,
                    tile.box.height,
                    f"{tile.badge_score:.4f}",
                    int(tile.badge_valid),
                ]
            )

    return manifest_path


def write_debug_overlay(
    image: Image.Image,
    output_path: Path,
    candidate_boxes: List[CropBox],
    tiles: List[TileCrop],
) -> None:
    debug_img = image.copy()
    draw = ImageDraw.Draw(debug_img)

    # Candidate boxes in cyan
    for box in candidate_boxes:
        draw.rectangle(box.as_tuple(), outline="cyan", width=2)

    # Final tile boxes in green/red depending on badge validation
    for tile in tiles:
        color = "lime" if tile.badge_valid else "red"
        draw.rectangle(tile.box.as_tuple(), outline=color, width=3)
        label = f"S{tile.set_index}T{tile.tile_index} B:{tile.badge_score:.2f}"
        draw.text((tile.box.left + 4, tile.box.top + 4), label, fill="yellow")

    debug_img.save(output_path)


def save_tile_crops(
    image_path: str | Path,
    output_dir: str | Path,
    save_debug_overlay: bool = True,
) -> list[Path]:
    image_path = Path(image_path)
    output_dir = Path(output_dir)

    full_tiles_dir = output_dir
    portraits_dir = output_dir.parent / "portraits"
    badges_dir = output_dir.parent / "badges"

    ensure_dir(full_tiles_dir)
    ensure_dir(portraits_dir)
    ensure_dir(badges_dir)

    image = load_image(image_path)

    # Re-run candidate detection separately so overlay can show both candidate and final tiles
    candidate_boxes = detect_orange_tile_candidates(image, output_dir=full_tiles_dir)
    tiles = detect_tiles(image, output_dir=full_tiles_dir)

    saved_paths: list[Path] = []

    for tile in tiles:
        tile_img = image.crop(tile.box.as_tuple())
        base_name = f"set{tile.set_index}_tile{tile.tile_index}.png"

        full_tile_path = full_tiles_dir / base_name
        tile_img.save(full_tile_path)
        saved_paths.append(full_tile_path)

        portrait_img = crop_portrait_from_tile(tile_img)
        portrait_path = portraits_dir / base_name
        portrait_img.save(portrait_path)
        saved_paths.append(portrait_path)

        badge_img = crop_badge_from_tile(tile_img)
        badge_path = badges_dir / base_name
        badge_img.save(badge_path)
        saved_paths.append(badge_path)

    manifest_path = save_manifest_csv(full_tiles_dir, tiles)
    saved_paths.append(manifest_path)

    if save_debug_overlay:
        debug_path = full_tiles_dir / "debug_overlay.png"
        write_debug_overlay(
            image=image,
            output_path=debug_path,
            candidate_boxes=candidate_boxes,
            tiles=tiles,
        )
        saved_paths.append(debug_path)

    return saved_paths