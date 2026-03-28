from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

import cv2
import numpy as np


@dataclass
class MatchResult:
    hunter: str
    score: float
    source_file: Path


def load_and_prepare_image(path: str | Path, size: tuple[int, int] = (96, 96)) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"Could not read image: {path}")

    image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    return image.astype(np.float32)


def compare_images(img_a: np.ndarray, img_b: np.ndarray) -> float:
    """
    Lower is better.
    Returns mean absolute difference.
    """
    diff = np.abs(img_a - img_b)
    return float(np.mean(diff))


def build_hunter_library(labeled_dir: str | Path) -> List[tuple[str, Path]]:
    labeled_dir = Path(labeled_dir)
    library: List[tuple[str, Path]] = []

    for hunter_dir in sorted(labeled_dir.iterdir()):
        if not hunter_dir.is_dir():
            continue

        hunter_name = hunter_dir.name
        for image_path in sorted(hunter_dir.glob("*.png")):
            library.append((hunter_name, image_path))

    return library


def score_to_confidence(best_score: float) -> float:
    """
    Convert difference score into a rough 0-100 confidence.
    Tuned heuristically for this simple matcher.
    """
    confidence = max(0.0, 100.0 - best_score * 1.2)
    return round(confidence, 1)


def match_hunter(
    portrait_path: str | Path,
    labeled_dir: str | Path = "data/labeled/hunters",
    top_k: int = 3,
) -> List[MatchResult]:
    target = load_and_prepare_image(portrait_path)
    library = build_hunter_library(labeled_dir)

    if not library:
        raise ValueError(f"No labeled hunter images found in {labeled_dir}")

    results: List[MatchResult] = []

    for hunter_name, image_path in library:
        candidate = load_and_prepare_image(image_path)
        score = compare_images(target, candidate)
        results.append(MatchResult(hunter=hunter_name, score=score, source_file=image_path))

    results.sort(key=lambda r: r.score)
    return results[:top_k]


def match_all_portraits(
    portraits_dir: str | Path = "data/crops/portraits",
    labeled_dir: str | Path = "data/labeled/hunters",
    top_k: int = 3,
) -> dict[str, List[MatchResult]]:
    portraits_dir = Path(portraits_dir)
    output: dict[str, List[MatchResult]] = {}

    for portrait_path in sorted(portraits_dir.glob("*.png")):
        output[portrait_path.name] = match_hunter(
            portrait_path=portrait_path,
            labeled_dir=labeled_dir,
            top_k=top_k,
        )

    return output
