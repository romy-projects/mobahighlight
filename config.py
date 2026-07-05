"""
MOBA Clipper — configuration constants.
All paths & settings in one place so nothing is hard-coded deeper in the pipeline.
"""
from pathlib import Path

# ── Directory paths ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
RAW_DIR = BASE_DIR / "data" / "raw_recordings"
OUTPUT_DIR = BASE_DIR / "data" / "output_clips"
ARCHIVE_DIR = BASE_DIR / "data" / "archive"
TEMPLATES_DIR = BASE_DIR / "templates"
LOG_DIR = BASE_DIR / "logs"
DB_PATH = BASE_DIR / "db" / "clips.db"

# ── Output standardisation ───────────────────────────────────────────────────────
WIDTH = 1080
HEIGHT = 1920
FPS = 30

# ── Splitting logic (Phase 1 fallback) ───────────────────────────────────────────
MAX_SEGMENT_SECONDS = 60
MIN_TAIL_SECONDS = 30      # tails shorter than this get merged into previous part

# ── Phase 2: Highlight event windowing ──────────────────────────────────────────
PRE_ROLL = 10.0             # seconds to capture *before* a detected event
POST_ROLL = 3.0             # seconds to capture *after* a detected event
MIN_CLIP_SECONDS = 15.0     # minimum clip length; events closer than this merge
MAX_HIGHLIGHT_SECONDS = 60.0  # maximum clip length per event window

# ── Phase 2: Audio RMS settings ─────────────────────────────────────────────────
RMS_WINDOW_SECONDS = 0.1    # librosa frame length for RMS
RMS_PERCENTILE = 75         # percentile threshold for "loud" detection
RMS_MIN_DURATION = 2.0      # minimum consecutive seconds above threshold = event

# ── Phase 2: OCR text detection settings ───────────────────────────────────────────
OCR_KEYWORDS = [
    # --- Multi-kill & Highlights ---
    "First Blood", "Double Kill", "Triple Kill", 
    "Maniac", "Savage", "Quadra Kill", "Penta Kill", "Ace",
    
    # --- Streak Triggers ---
    "Killing Spree", "Mega Kill", "Unstoppable", "Monster Kill", 
    "Godlike", "Legendary", "Rampage", "Dominating", "Shut Down", "Executed",
    
    # --- Match End Conditions ---
    "Victory", "Defeat", "Wiped Out", "Win",
    
    # --- Structural/Objective Triggers ---
    "An ally has been slain", "An enemy has been slain", "You have been slain",
    "An ally has been defeated", "An enemy has been defeated", "You have been defeated"
]
OCR_CONFIDENCE_THRESHOLD = 0.3  # easyocr text confidence threshold
OCR_SAMPLE_FPS = 0.1  # frames per second to sample for OCR (1 frame every 10 seconds)

# ── Phase 2: Template matching settings (fallback) ────────────────────────────────
TEMPLATE_MATCH_THRESHOLD = 0.7  # cv2.matchTemplate confidence threshold
TEMPLATE_SCALE_RANGE = (0.8, 1.2)  # scale search range for multi-scale matching

# ── Supported file extensions ────────────────────────────────────────────────────
SUPPORTED_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".flv", ".webm"}

# ── Game metadata (used until auto-detection exists) ─────────────────────────────
GAME_TITLE_HINT = "MLBB"

# ── Auto-editor settings ─────────────────────────────────────────────────────────
SILENT_THRESHOLD = 0.04    # default from project plan
FRAME_MARGIN = 2           # frames of padding around non-silent regions