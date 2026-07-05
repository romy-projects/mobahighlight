"""
MOBA Clipper — Phase 1 & Phase 2 orchestrator.

Entry point that:
  1. Initialises the DB schema.
  2. Scans RAW_DIR for any unprocessed files.
  3. Processes each file through:
       silence removal → highlight detection (Phase 2) or
                         fixed-window splitting (Phase 1 fallback)
     → archive → DB insert.
  4. Logs everything to logs/YYYY-MM-DD.log.
  5. Wraps each file in try/except so one failure never stops the batch.
"""
import sys
import logging
from pathlib import Path
from datetime import datetime
from typing import List

from config import (
    RAW_DIR, OUTPUT_DIR, ARCHIVE_DIR, LOG_DIR, SUPPORTED_EXTS, GAME_TITLE_HINT,
)
from db.schema import init_db, insert_clip
from core.processor import remove_silence, get_duration, split_and_export, archive_raw


# ── Attempt Phase 2 import ───────────────────────────────────────────────────────
try:
    from core.highlight_detector import detect_and_export
    PHASE_2_AVAILABLE = True
except ImportError as exc:
    PHASE_2_AVAILABLE = False

    def _phase2_not_available(*args, **kwargs):
        """Fallback when Phase 2 deps are not installed."""
        from core.processor import split_and_export
        return split_and_export(*args, **kwargs)

    detect_and_export = _phase2_not_available


# ── Logging setup ────────────────────────────────────────────────────────────────

LOG_DIR.mkdir(parents=True, exist_ok=True)
log_file = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    handlers=[
        logging.FileHandler(str(log_file), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("moba-clipper")


# ── Orchestration ────────────────────────────────────────────────────────────────

def ensure_dirs() -> None:
    """Create all required directories if they don't exist."""
    for d in (RAW_DIR, OUTPUT_DIR, ARCHIVE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def process_file(file_path: Path) -> None:
    """
    Full pipeline for a single file:
      silence removal → highlight detection (or fallback split)
      → archive original → DB insert
    """
    logger.info("=== Starting %s ===", file_path.name)
    original_stem = file_path.stem

    # 1. Remove silence
    logger.info("Step 1/4 — Removing silence via auto-editor ...")
    cleaned = remove_silence(file_path)
    logger.info("  → Cleaned temp file: %s", cleaned.name)

    # 2. Detect highlights & export (Phase 2) or fixed-split (Phase 1 fallback)
    logger.info("Step 2/4 — Analysing for highlights ...")
    duration = get_duration(cleaned)
    logger.info("  → Cleaned duration: %.1f seconds", duration)

    if PHASE_2_AVAILABLE:
        logger.info("  → Phase 2 highlight detection active")
        output_paths = detect_and_export(cleaned, original_stem)
    else:
        logger.info("  → Phase 2 not available (missing deps), using Phase 1 splitting")
        output_paths = split_and_export(cleaned, original_stem, portrait=True)

    logger.info("  → Exported %d clip(s)", len(output_paths))

    # 3. Clean up temp file
    cleaned.unlink(missing_ok=True)

    # 4. Archive the original
    logger.info("Step 3/4 — Archiving original ...")
    archive_raw(file_path)
    logger.info("  → Moved to archive/")

    # 5. Insert DB rows
    logger.info("Step 4/4 — Recording in database ...")
    for out_path in output_paths:
        import uuid
        clip_id = f"{out_path.stem}_{uuid.uuid4().hex[:8]}"
        insert_clip(
            clip_id=clip_id,
            source_file=file_path.name,
            clip_path=str(out_path),
            game_title=GAME_TITLE_HINT,
            status="ready",
        )
        logger.info("  → DB: %s", clip_id)

    logger.info("=== Finished %s — %d clip(s) created ===", file_path.name, len(output_paths))


def scan_and_process() -> None:
    """Scan RAW_DIR and process any supported files found."""
    files: List[Path] = sorted(
        p for p in RAW_DIR.iterdir()
        if p.suffix.lower() in SUPPORTED_EXTS and p.is_file()
    )

    if not files:
        logger.info("No supported files found in %s", RAW_DIR)
        return

    logger.info("Found %d file(s) to process", len(files))

    for file_path in files:
        try:
            process_file(file_path)
        except Exception:
            logger.exception("FATAL — %s failed, skipping to next file", file_path.name)


def main() -> None:
    """Main entry point."""
    phase = "Phase 1 + Phase 2" if PHASE_2_AVAILABLE else "Phase 1 only"
    logger.info("=" * 55)
    logger.info("  MOBA Clipper — %s", phase)
    logger.info("=" * 55)

    if not PHASE_2_AVAILABLE:
        logger.info(
            "  Phase 2 deps not installed. Install with:\n"
            "    pip install opencv-python-headless librosa numpy"
        )

    ensure_dirs()
    init_db()
    scan_and_process()

    logger.info("All done. Output clips are in: %s", OUTPUT_DIR)


if __name__ == "__main__":
    main()