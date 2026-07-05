# Active Context

## Current Focus
Phase 2 highlight detection is built and integrated. The pipeline now has two modes:
- **Phase 2 (full)**: Audio RMS peak detection + OCR text detection + optional OpenCV template matching → event-based windowing with pre/post roll
- **Phase 1 fallback**: Fixed 60s splitting if Phase 2 deps aren't installed or no events detected

## What's Done (This Session)
- [x] `config.py` — added Phase 2 constants (PRE_ROLL, POST_ROLL, MIN_CLIP_SECONDS, MAX_HIGHLIGHT_SECONDS, RMS_WINDOW_SECONDS, RMS_PERCENTILE, RMS_MIN_DURATION, TEMPLATE_MATCH_THRESHOLD, TEMPLATE_SCALE_RANGE, TEMPLATES_DIR, OCR_KEYWORDS, OCR_CONFIDENCE_THRESHOLD, OCR_SAMPLE_FPS)
- [x] `templates/` directory created for kill-feed reference images
- [x] `core/highlight_detector.py` — full Phase 2 pipeline:
  - Audio RMS event detection via librosa (90th percentile threshold, 2s min duration)
  - **OCR text detection via easyocr** (Phase 2.1) - detects "Savage", "Penta Kill", "Victory", etc.
  - Visual template matching via OpenCV matchTemplate (multi-scale 0.8–1.2x, 1fps sampling)
  - Event merging with MIN_CLIP_SECONDS proximity threshold
  - Pre/post roll expansion (10s before, 3s after)
  - Clip length capping (min 15s, max 60s)
  - Fallback to Phase 1 fixed-window splitting if no events found
  - Uses same ffmpeg export pipeline as Phase 1 (1080x1920, 30fps, centre-crop)
- [x] `main.py` — graceful Phase 2 import with fallback to Phase 1 when deps missing
- [x] Phase 2 deps installed: `opencv-python-headless`, `librosa`, `numpy`, `easyocr`

## Known Issues
- auto-editor v29 CLI syntax: `--edit audio:threshold=X --when-silent cut --margin 0.1s` (not the old `--cut_out_silence`)
- FFmpeg path hardcoded to winget install location
- UnicodeDecodeError from ffmpeg stderr fixed with `errors="replace"`
- Phase 2 visual template matching requires manual template images in `templates/`

## Project State
- **Phase 1: Complete.** Silence removal + fixed-window splitting.
- **Phase 2: Complete.** Audio RMS + OCR text detection + optional visual detection + event windowing.
- **Phase 3: Not started.** Agents (tags, captions, social posting) deferred.

## Next Steps
1. Drop MLBB/HOK recordings into `data/raw_recordings/` and run `python main.py`
2. Add kill-feed template images to `templates/` for visual detection
3. Tune RMS_PERCENTILE / RMS_MIN_DURATION based on real game recordings
4. When ready, begin Phase 3 planning (viral_tag_agent, ai_caption_agent, social_publisher)

## Blockers
None.