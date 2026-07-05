# MOBA Clipper

Automated pipeline that watches a folder for raw MOBA (MLBB/HOK) recordings and turns them into vertical (1080×1920, 30fps, H.264/AAC) clips ready for CapCut or other editors.

## Pipeline

1. **Silence removal** — auto-editor strips dead air using audio threshold detection
2. **Highlight detection (Phase 2)** — Audio RMS peaks + OCR text detection (kill-feed announcements like "Savage", "Penta Kill", "Victory") + optional visual template matching → event-based windowing with pre/post roll
3. **Fallback splitting (Phase 1)** — Fixed 60s windows if no highlights detected or Phase 2 deps not installed
4. **Archival** — Raw files moved to `data/archive/` after processing
5. **Database** — Each clip recorded in `db/clips.db` with `status='ready'`

## Project Status

- **Phase 1**: Complete — Silence removal + fixed-window splitting
- **Phase 2**: Complete — Audio RMS + OCR text detection + optional visual detection + event windowing
- **Phase 3**: Not started — Agents (tags, captions, social posting) deferred

## Prerequisites

- **Python 3.10+**
- **FFmpeg** (must be installed and accessible from PATH)
  - Download from [ffmpeg.org](https://ffmpeg.org/download.html)
  - Extract to `D:\FFMPEG` (or your preferred location)
  - Add `D:\FFMPEG\bin` to your system PATH environment variable
  - Verify with: `ffmpeg -version`

## Installation

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 2. Install Python dependencies
pip install -r requirements.txt
```

## Quick Start

1. Place your MLBB/HOK recordings in `data/raw_recordings/`
2. Activate the virtual environment: `.venv\Scripts\activate`
3. Run the pipeline:

```bash
python main.py
```

4. Find your output clips in `data/output_clips/`
5. Processed originals are archived to `data/archive/`

## Output Format

All clips are exported with consistent specs:
- **Resolution**: 1080×1920 (vertical 9:16)
- **FPS**: 30
- **Video codec**: H.264 (libx264)
- **Audio codec**: AAC 128k
- **Crop**: Centre-crop from 16:9 source

## Configuration

All settings in `config.py`:
- `SILENT_THRESHOLD` — auto-editor silence sensitivity (default: 0.04)
- `MAX_SEGMENT_SECONDS` — Max clip length (default: 60s)
- `PRE_ROLL` / `POST_ROLL` — Seconds before/after a detected event (10s / 3s)
- `OCR_KEYWORDS` — Kill-feed text to detect via easyocr
- `TEMPLATE_MATCH_THRESHOLD` — Visual template matching confidence

## Template Images (Optional)

For visual template matching, add kill-feed reference images to `templates/`:
- Must be `.png` or `.jpg` files
- The detector will scan video frames at 1fps for matching regions
- Not required for core functionality (audio RMS + OCR cover most cases)

## Error Handling

- One failed file never crashes the batch
- Missing FFmpeg or auto-editor triggers a clear installation error at startup
- Corrupt or incomplete recordings are skipped gracefully