# Decision Log

## 2026-07-03 — Foundational Architecture

### 1. Merge two competing drafts instead of picking one
- **Decision**: Combine a "Deepseek" draft (concrete, buildable MVP) and a "Gemini" draft (better long-term architecture) into a single phased plan rather than choosing one wholesale.
- **Rationale**: The Deepseek draft had exact file structure, exact ffmpeg commands, and correct segment math — buildable today. The Gemini draft had a better trigger mechanism and real highlight-detection design — worth keeping for later phases. Neither draft alone was optimal.
- **Alternative rejected**: Building from Gemini's draft directly — too much architecture, not enough concrete implementation detail to hand to a coding agent as-is.

### 2. Instant file-watching instead of scheduled polling
- **Decision**: Use `watchdog` to trigger processing the moment a new file appears in `raw_recordings/`, instead of Windows Task Scheduler polling every 30 minutes.
- **Rationale**: Strictly better latency at the same cost ($0, one extra pip package). No reason to accept a 30-minute worst-case delay when instant triggering is free.
- **Guardrail**: 5-second IO buffer sleep before touching a newly-created file, so the recorder finishes writing first.

### 3. Single SQLite table instead of CSV queue + JSON sidecar
- **Decision**: One `clips` table in `db/clips.db` is the single source of truth for every clip's state (status, caption, tags, schedule, platform).
- **Rationale**: The two source drafts each proposed a state-tracking mechanism that did the same job — a JSON sidecar per clip vs. a CSV queue. Keeping both would mean syncing two files that hold overlapping data, inviting drift bugs. One table removes that class of bug entirely.
- **Alternative rejected**: Keeping both mechanisms "in case one is more convenient later" — convenience isn't worth a guaranteed sync-bug surface.

### 4. Heavy CV/audio dependencies deferred to Phase 2
- **Decision**: `opencv-python`, `moviepy`, and `pandas` are not installed or imported in Phase 1.
- **Rationale**: Phase 1's job is silence removal + fixed-window splitting, which only needs `auto-editor` and `ffmpeg`. Installing highlight-detection dependencies before Phase 2 exists is dead weight with no functional benefit.

### 5. Segment math: merge short tails instead of leaving orphan clips
- **Decision**: If the final segment after dividing by 60s is under 30s, merge it into the previous segment instead of exporting it as its own tiny part.
- **Rationale**: A sub-30s clip is rarely worth a separate CapCut import; merging avoids clutter in `output_clips/` without losing footage.

### 6. Hard crop as default, blurred-background overlay as optional swap
- **Decision**: Phase 1 ships with a straight `crop=ih*9/16:ih` center crop. The blurred-background + centered-foreground filter from the Gemini draft is documented as a drop-in `-vf` replacement, not a separate pipeline.
- **Rationale**: Most MOBA capture is already close to a usable center-crop; the fancier overlay is a visual preference upgrade, not a functional requirement. No reason to force the extra render complexity into the default path.

### 7. Phase 3 agents are stubs against the same DB, not a separate system
- **Decision**: `viral_tag_agent.py`, `ai_caption_agent.py`, and `social_publisher.py` all read/write the same `clips` table defined in Phase 1.
- **Rationale**: Keeps Phase 3 additive — none of Phase 1/2's code or schema needs to change when these are eventually built.
