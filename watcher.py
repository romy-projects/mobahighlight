"""
Watchdog-based instant trigger for MOBA Clipper.

Monitors RAW_DIR for new files and processes them as soon as they appear,
with a 5-second IO buffer to let the recorder finish writing.
"""
import time
import logging
from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from config import RAW_DIR, SUPPORTED_EXTS
from main import process_file, ensure_dirs, init_db, logger


class RecordingHandler(FileSystemEventHandler):
    """Fires when a new file appears in the watched directory."""

    def on_created(self, event):
        if event.is_directory:
            return

        src_path = Path(event.src_path)
        if src_path.suffix.lower() not in SUPPORTED_EXTS:
            return

        logger.info("New file detected: %s", src_path.name)

        # IO buffer: let the recorder finish writing before touching the file
        time.sleep(5)

        # Double-check the file still exists and has non-zero size
        if not src_path.exists() or src_path.stat().st_size == 0:
            logger.warning("  → File vanished or is empty, skipping: %s", src_path.name)
            return

        try:
            process_file(src_path)
        except Exception:
            logger.exception("FATAL — %s failed, watcher continuing", src_path.name)


def start_watcher() -> None:
    """Start the watchdog observer on RAW_DIR."""
    ensure_dirs()
    init_db()

    event_handler = RecordingHandler()
    observer = Observer()
    observer.schedule(event_handler, str(RAW_DIR), recursive=False)
    observer.start()

    logger.info("Watcher active — monitoring %s", RAW_DIR)
    logger.info("Press Ctrl+C to stop.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        logger.info("Watcher stopped by user.")

    observer.join()


if __name__ == "__main__":
    start_watcher()