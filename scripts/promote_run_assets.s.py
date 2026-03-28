from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, UTC
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.hunters import CANONICAL_HUNTERS


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class TileRow:
    file: str
    predicted_hunter: str
    confidence: float
    alt_2: str
    alt_3: str
    hunter: str


@dataclass
class PromotedTile:
    file: str
    hunter: str
    confidence: float
    source_path: str
    dest_path: str


@dataclass
class RunAudit:
    run_name: str
    timestamp_utc: str
    total_tiles: int
    promoted_count: int
    promoted_tiles: list[dict]
    low_confidence_tiles: list[dict]
    suspicious_tiles: list[dict]
    deleted_run: bool
    delete_reason: str
    keep_reason: str
    target_min: int
    promote_confidence: float
    keep_confidence_below: float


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


def read_predictions_csv(csv_path: Path) -> list[TileRow]:
    rows: list[TileRow] = []

    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            file_name = (raw.get("file") or "").strip()
            if not file_name:
                continue

            predicted_hunter = (raw.get("predicted_hunter") or "").strip()
            corrected_hunter = (raw.get("hunter") or "").strip() or predicted_hunter

            rows.append(
                TileRow(
                    file=file_name,
                    predicted_hunter=predicted_hunter,
                    confidence=parse_confidence(raw.get("confidence")),
                    alt_2=(raw.get("alt_2") or "").strip(),
                    alt_3=(raw.get("alt_3") or "").strip(),
                    hunter=corrected_hunter,
                )
            )

    return rows


def count_images_in_dir(path: Path) -> int:
    if not path.exists() or not path.is_dir():
        return 0
    return sum(1 for p in path.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def get_hunter_counts(labeled_hunters_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for hunter_id in CANONICAL_HUNTERS:
        counts[hunter_id] = count_images_in_dir(labeled_hunters_dir / hunter_id)
    return counts


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def next_dataset_filename(hunter_dir: Path, run_name: str, source_file: str) -> Path:
    """
    Create a stable destination filename inside the labeled hunter folder.
    Example:
      run_023_set2_tile8.png
    """
    stem = Path(source_file).stem
    suffix = Path(source_file).suffix or ".png"
    candidate = hunter_dir / f"{run_name}_{stem}{suffix}"

    if not candidate.exists():
        return candidate

    i = 2
    while True:
        candidate = hunter_dir / f"{run_name}_{stem}_{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def is_suspicious_tile(row: TileRow, suspicious_hunters: set[str], suspicious_confidence: float) -> bool:
    if row.hunter in suspicious_hunters:
        return True
    if row.confidence < suspicious_confidence:
        return True
    return False


def promote_run(
    run_dir: Path,
    labeled_hunters_dir: Path,
    audit_dir: Path,
    target_min: int,
    promote_confidence: float,
    keep_confidence_below: float,
    suspicious_hunters: set[str],
    dry_run: bool,
    delete_run: bool,
) -> RunAudit:
    run_name = run_dir.name
    predictions_csv = run_dir / "predictions.csv"
    portraits_dir = run_dir / "portraits"

    if not predictions_csv.exists():
        raise FileNotFoundError(f"predictions.csv not found: {predictions_csv}")
    if not portraits_dir.exists():
        raise FileNotFoundError(f"portraits directory not found: {portraits_dir}")

    rows = read_predictions_csv(predictions_csv)
    counts = get_hunter_counts(labeled_hunters_dir)

    promoted_tiles: list[PromotedTile] = []
    low_confidence_tiles: list[dict] = []
    suspicious_tiles: list[dict] = []

    # Prevent duplicate promotion of same hunter many times from same run
    promoted_hunters_this_run: set[str] = set()

    for row in rows:
        if row.hunter not in CANONICAL_HUNTERS:
            suspicious_tiles.append(
                {
                    "file": row.file,
                    "reason": "unknown_hunter",
                    "hunter": row.hunter,
                    "predicted_hunter": row.predicted_hunter,
                    "confidence": row.confidence,
                }
            )
            continue

        if row.confidence < keep_confidence_below:
            low_confidence_tiles.append(
                {
                    "file": row.file,
                    "hunter": row.hunter,
                    "predicted_hunter": row.predicted_hunter,
                    "confidence": row.confidence,
                    "alt_2": row.alt_2,
                    "alt_3": row.alt_3,
                }
            )

        if is_suspicious_tile(row, suspicious_hunters=suspicious_hunters, suspicious_confidence=keep_confidence_below):
            suspicious_tiles.append(
                {
                    "file": row.file,
                    "reason": "suspicious_hunter_or_low_confidence",
                    "hunter": row.hunter,
                    "predicted_hunter": row.predicted_hunter,
                    "confidence": row.confidence,
                }
            )

        # Promotion rules:
        # - confidence high enough
        # - hunter still under target_min
        # - only promote one crop per hunter from the same run by default
        # - portrait file must exist
        current_count = counts.get(row.hunter, 0)
        if current_count >= target_min:
            continue
        if row.confidence < promote_confidence:
            continue
        if row.hunter in promoted_hunters_this_run:
            continue

        source_path = portraits_dir / row.file
        if not source_path.exists():
            suspicious_tiles.append(
                {
                    "file": row.file,
                    "reason": "missing_portrait_file",
                    "hunter": row.hunter,
                    "predicted_hunter": row.predicted_hunter,
                    "confidence": row.confidence,
                }
            )
            continue

        hunter_dir = labeled_hunters_dir / row.hunter
        ensure_dir(hunter_dir)
        dest_path = next_dataset_filename(hunter_dir, run_name=run_name, source_file=row.file)

        promoted_tiles.append(
            PromotedTile(
                file=row.file,
                hunter=row.hunter,
                confidence=row.confidence,
                source_path=str(source_path),
                dest_path=str(dest_path),
            )
        )

        if not dry_run:
            shutil.copy2(source_path, dest_path)

        counts[row.hunter] = current_count + 1
        promoted_hunters_this_run.add(row.hunter)

        should_keep_run = False
    keep_reason = ""
    delete_reason = ""

    if low_confidence_tiles:
        should_keep_run = True
        keep_reason = "low_confidence_tiles_present"
    elif suspicious_tiles:
        should_keep_run = True
        keep_reason = "suspicious_tiles_present"
    else:
        should_keep_run = False
        delete_reason = "no_low_confidence_no_suspicious_tiles"
    deleted_run = False

    ensure_dir(audit_dir)
    audit_path = audit_dir / f"{run_name}.json"

    audit = RunAudit(
        run_name=run_name,
        timestamp_utc=datetime.now(UTC).isoformat(),
        total_tiles=len(rows),
        promoted_count=len(promoted_tiles),
        promoted_tiles=[asdict(x) for x in promoted_tiles],
        low_confidence_tiles=low_confidence_tiles,
        suspicious_tiles=suspicious_tiles,
        deleted_run=False,
        delete_reason=delete_reason,
        keep_reason=keep_reason,
        target_min=target_min,
        promote_confidence=promote_confidence,
        keep_confidence_below=keep_confidence_below,
    )

    if not dry_run:
        with audit_path.open("w", encoding="utf-8") as f:
            json.dump(asdict(audit), f, indent=2)

    if delete_run and not should_keep_run and not dry_run:
        shutil.rmtree(run_dir)
        deleted_run = True

        audit.deleted_run = True
        with audit_path.open("w", encoding="utf-8") as f:
            json.dump(asdict(audit), f, indent=2)

    return RunAudit(
        run_name=run_name,
        timestamp_utc=audit.timestamp_utc,
        total_tiles=len(rows),
        promoted_count=len(promoted_tiles),
        promoted_tiles=[asdict(x) for x in promoted_tiles],
        low_confidence_tiles=low_confidence_tiles,
        suspicious_tiles=suspicious_tiles,
        deleted_run=deleted_run,
        delete_reason=delete_reason,
        keep_reason=keep_reason,
        target_min=target_min,
        promote_confidence=promote_confidence,
        keep_confidence_below=keep_confidence_below,
    )


def print_audit_summary(audit: RunAudit) -> None:
    print()
    print(f"Run: {audit.run_name}")
    print(f"Total tiles: {audit.total_tiles}")
    print(f"Promoted: {audit.promoted_count}")
    print(f"Low confidence tiles: {len(audit.low_confidence_tiles)}")
    print(f"Suspicious tiles: {len(audit.suspicious_tiles)}")

    if audit.promoted_tiles:
        print("Promoted files:")
        for item in audit.promoted_tiles:
            print(f" - {item['file']} -> {item['hunter']}")

    if audit.deleted_run:
        print("Run deleted: yes")
        print(f"Delete reason: {audit.delete_reason}")
    else:
        print("Run deleted: no")
        if audit.keep_reason:
            print(f"Keep reason: {audit.keep_reason}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Promote useful portrait crops from a run into the labeled hunter dataset, write audit, and optionally clean up."
    )
    parser.add_argument(
        "run_name",
        help="Run folder name, e.g. run_023",
    )
    parser.add_argument(
        "--crops-dir",
        default="data/crops",
        help="Base crops directory. Default: data/crops",
    )
    parser.add_argument(
        "--labeled-hunters-dir",
        default="data/labeled/hunters",
        help="Labeled hunters directory. Default: data/labeled/hunters",
    )
    parser.add_argument(
        "--audit-dir",
        default="data/audit/promotions",
        help="Where to write audit JSON files. Default: data/audit/promotions",
    )
    parser.add_argument(
        "--target-min",
        type=int,
        default=10,
        help="Promote only if this hunter currently has fewer than this many labeled samples. Default: 10",
    )
    parser.add_argument(
        "--promote-confidence",
        type=float,
        default=80.0,
        help="Minimum confidence required for auto-promotion. Default: 80",
    )
    parser.add_argument(
        "--keep-confidence-below",
        type=float,
        default=75.0,
        help="Keep the run if any tile is below this confidence. Default: 75",
    )
    parser.add_argument(
        "--suspicious-hunters",
        default="Carnivorous",
        help="Comma-separated hunter names that should force keeping the run for review. Default: Carnivorous",
    )
    parser.add_argument(
        "--delete-run",
        action="store_true",
        help="Actually delete the run if it does not need to be kept.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would happen without copying or deleting anything.",
    )
    args = parser.parse_args()

    run_dir = Path(args.crops_dir) / args.run_name
    labeled_hunters_dir = Path(args.labeled_hunters_dir)
    audit_dir = Path(args.audit_dir)

    suspicious_hunters = {
        x.strip() for x in args.suspicious_hunters.split(",") if x.strip()
    }

    audit = promote_run(
        run_dir=run_dir,
        labeled_hunters_dir=labeled_hunters_dir,
        audit_dir=audit_dir,
        target_min=args.target_min,
        promote_confidence=args.promote_confidence,
        keep_confidence_below=args.keep_confidence_below,
        suspicious_hunters=suspicious_hunters,
        dry_run=args.dry_run,
        delete_run=args.delete_run,
    )

    print_audit_summary(audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())