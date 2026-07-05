# Product Context

## What This Is
A local-first pipeline that watches for raw MLBB/HOK match recordings and automatically turns them into vertical (1080x1920) highlight clips, standardized for CapCut batch processing. Runs entirely on the creator's own machine — no cloud dependency, no subscription cost, for Phase 1–2.

## Target Users
- The project owner: a MOBA (MLBB/HOK) content creator producing short-form clips for TikTok, Instagram Reels, and YouTube Shorts.
- Anyone recording long MOBA sessions who wants raw footage turned into CapCut-ready vertical parts without manual scrubbing/cutting.

## Key Features
1. **Instant folder watch** — `watchdog` triggers processing the moment a new recording finishes writing (5s IO buffer), no manual run or polling delay.
2. **Silence/dead-air removal** — `auto-editor` strips low-motion/silent stretches before splitting.
3. **Correct segment splitting** — cleaned footage is cut into contiguous 60s parts, with tails under 30s merged into the previous part instead of left as a tiny orphan clip.
4. **Hard-enforced output spec** — every clip is exactly 1080x1920 / 30fps / H.264 + AAC, so CapCut's "Apply Template to All" works with zero exceptions.
5. **Single source-of-truth state** — one SQLite table (`clips.db`) tracks every clip's status, replacing what would otherwise be duplicate CSV + JSON sidecar files.
6. **Fault-tolerant batch processing** — one corrupt/failed file never stops the rest of the batch; every run is logged.
7. **(Phase 2, not yet built)** Real highlight detection — audio RMS peaks + OpenCV template matching against MLBB/HOK kill-feed graphics ("Savage", "Maniac", etc.) instead of arbitrary 60s slices.
8. **(Phase 3, not yet built)** Budget-dependent agents for trending tags, AI-written captions, and automated posting — all reading/writing the same `clips.db` table.

## Architecture
- `config.py` — all paths and constants (dirs, resolution, fps, segment length, supported extensions)
- `core/processor.py` — silence removal, duration check, segment splitter/exporter, archival
- `core/highlight_detector.py` — Phase 2 only, not yet built
- `watcher.py` — watchdog-based instant trigger on new recordings
- `main.py` — orchestrator: validates folders, scans, calls processor pipeline, logs
- `db/clips.db` — SQLite, single state-tracking table (see decisionLog.md #3)
- `agents/` — Phase 3 stubs (`viral_tag_agent.py`, `ai_caption_agent.py`, `social_publisher.py`), empty until funded
- `data/raw_recordings/`, `data/output_clips/`, `data/archive/` — file lifecycle folders
- `run.bat` — manual/fallback entry point
- `planning/moba_clipper_projectplan.md` — full spec, source of truth for scope per phase

## Non-Negotiable Constraints
- Output must always be 1080x1920 / 30fps / H.264 + AAC — no exceptions, this is what makes CapCut batch templating work.
- Phase 1 must not pull in `opencv`, `moviepy`, or `pandas` — those are Phase 2 dependencies, deferred until actually needed.
- One failed file must never crash the batch.
