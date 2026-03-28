from __future__ import annotations

import csv
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from app.cropper import save_tile_crops


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class TilePrediction:
    file: str
    set_index: int
    tile_index: int
    predicted_hunter: str
    confidence: float
    alt_2: str
    alt_3: str
    hunter: str
    awaken: str


@dataclass
class AnalysisResult:
    run_dir: Path
    predictions_csv: Path
    tiles: list[TilePrediction]


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def next_run_dir(base_dir: Path) -> Path:
    ensure_dir(base_dir)

    existing: list[int] = []
    pattern = re.compile(r"^run_(\d{3})$")

    for path in base_dir.iterdir():
        if not path.is_dir():
            continue
        match = pattern.match(path.name)
        if match:
            existing.append(int(match.group(1)))

    next_num = max(existing, default=0) + 1
    run_dir = base_dir / f"run_{next_num:03d}"
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def parse_float(value: str | None) -> float:
    if value is None:
        return 0.0
    value = value.strip()
    if not value:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def parse_tile_file_name(file_name: str) -> tuple[int, int]:
    match = re.match(r"^set(\d+)_tile(\d+)\.png$", file_name)
    if not match:
        raise ValueError(f"Unexpected tile file name format: {file_name}")
    return int(match.group(1)), int(match.group(2))


def read_predictions_csv(csv_path: Path) -> list[TilePrediction]:
    tiles: list[TilePrediction] = []

    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            file_name = (row.get("file") or "").strip()
            if not file_name:
                continue

            set_index, tile_index = parse_tile_file_name(file_name)

            predicted_hunter = (row.get("predicted_hunter") or "").strip()
            hunter = (row.get("hunter") or "").strip() or predicted_hunter

            tiles.append(
                TilePrediction(
                    file=file_name,
                    set_index=set_index,
                    tile_index=tile_index,
                    predicted_hunter=predicted_hunter,
                    confidence=parse_float(row.get("confidence")),
                    alt_2=(row.get("alt_2") or "").strip(),
                    alt_3=(row.get("alt_3") or "").strip(),
                    hunter=hunter,
                    awaken=(row.get("awaken") or "").strip(),
                )
            )

    tiles.sort(key=lambda t: (t.set_index, t.tile_index))
    return tiles


def run_prediction_command(
    run_dir: Path,
    screenshot_path: Path,
) -> Path:
    """
    Runs your existing predictor through a configurable command template.

    Required env var:
      HR_PREDICT_COMMAND_TEMPLATE

    Supported placeholders:
      {run_name}
      {run_dir}
      {full_tiles_dir}
      {portraits_dir}
      {badges_dir}
      {predictions_csv}
      {screenshot_path}

    Example for this project:
      export HR_PREDICT_COMMAND_TEMPLATE='PYTHONPATH=. python scripts/predict_to_csv.py {run_name}'
    """
    template = os.environ.get("HR_PREDICT_COMMAND_TEMPLATE", "").strip()
    if not template:
        raise RuntimeError(
            "Missing HR_PREDICT_COMMAND_TEMPLATE environment variable. "
            "Set it to your predict_to_csv.py command."
        )

    full_tiles_dir = run_dir / "full_tiles"
    portraits_dir = run_dir / "portraits"
    badges_dir = run_dir / "badges"
    predictions_csv = run_dir / "predictions.csv"
    run_name = run_dir.name

    command = template.format(
        run_name=run_name,
        run_dir=str(run_dir),
        full_tiles_dir=str(full_tiles_dir),
        portraits_dir=str(portraits_dir),
        badges_dir=str(badges_dir),
        predictions_csv=str(predictions_csv),
        screenshot_path=str(screenshot_path),
    )

    completed = subprocess.run(
        command,
        shell=True,
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )

    if completed.returncode != 0:
        raise RuntimeError(
            "Prediction command failed.\n"
            f"Command: {command}\n\n"
            f"STDOUT:\n{completed.stdout}\n\n"
            f"STDERR:\n{completed.stderr}"
        )

    if not predictions_csv.exists():
        raise RuntimeError(
            f"Prediction command succeeded but predictions.csv was not found at: {predictions_csv}"
        )

    return predictions_csv


def analyze_screenshot(
    screenshot_path: Path,
    crops_base_dir: Path,
) -> AnalysisResult:
    run_dir = next_run_dir(crops_base_dir)
    full_tiles_dir = run_dir / "full_tiles"

    save_tile_crops(
        image_path=screenshot_path,
        output_dir=full_tiles_dir,
        save_debug_overlay=True,
    )

    predictions_csv = run_prediction_command(run_dir=run_dir, screenshot_path=screenshot_path)
    tiles = read_predictions_csv(predictions_csv)

    return AnalysisResult(
        run_dir=run_dir,
        predictions_csv=predictions_csv,
        tiles=tiles,
    )


def group_tiles_by_set(tiles: Iterable[TilePrediction]) -> dict[int, list[TilePrediction]]:
    grouped: dict[int, list[TilePrediction]] = {}
    for tile in tiles:
        grouped.setdefault(tile.set_index, []).append(tile)

    for set_index in grouped:
        grouped[set_index].sort(key=lambda t: t.tile_index)

    return grouped


def format_awaken(awaken: str) -> str:
    awaken = awaken.strip()
    if not awaken:
        return "A?"
    return f"A{awaken}"


def build_result_message(
    result: AnalysisResult,
    low_conf_threshold: float = 75.0,
) -> str:
    grouped = group_tiles_by_set(result.tiles)
    lines: list[str] = []

    for set_index in sorted(grouped):
        lines.append(f"**Set {set_index}**")
        for tile in grouped[set_index]:
            warn = " ⚠️" if tile.confidence < low_conf_threshold else ""
            lines.append(
                f"{tile.tile_index}. {tile.hunter} ({format_awaken(tile.awaken)})"
                f" — {tile.confidence:.1f}%{warn}"
            )
        lines.append("")

    low_conf_tiles = [t for t in result.tiles if t.confidence < low_conf_threshold]
    if low_conf_tiles:
        lines.append("**Needs review**")
        for tile in low_conf_tiles:
            alts = [x for x in [tile.alt_2, tile.alt_3] if x]
            alt_text = f" | alts: {', '.join(alts)}" if alts else ""
            lines.append(
                f"- Set {tile.set_index} Tile {tile.tile_index}: "
                f"{tile.hunter} ({tile.confidence:.1f}%)"
                f"{alt_text}"
            )

    lines.append("")
    lines.append(f"`{result.run_dir.name}`")

    message = "\n".join(lines).strip()

    # Discord hard limit is 2000 chars on content. Keep a margin.
    if len(message) > 1900:
        message = message[:1850] + "\n...\n(truncated)"
    return message