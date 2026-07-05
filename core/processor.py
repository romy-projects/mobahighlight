"""
Core processing pipeline for Phase 1:
  - remove_silence   → calls auto-editor to strip dead air
  - get_duration      → ffprobe wrapper returning float seconds
  - split_and_export  → segment math + ffmpeg per-part export
  - archive_raw       → move original to archive dir after success
"""
import os
import subprocess
import json
import uuid
from pathlib import Path
from datetime import datetime
from typing import List
import shutil
import logging

logger = logging.getLogger("moba-clipper")

from config import (
    RAW_DIR, OUTPUT_DIR, ARCHIVE_DIR, DB_PATH,
    WIDTH, HEIGHT, FPS,
    MAX_SEGMENT_SECONDS, MIN_TAIL_SECONDS,
    SILENT_THRESHOLD, FRAME_MARGIN, GAME_TITLE_HINT,
)
from db.schema import get_connection, insert_clip


# ── Subprocess environment ───────────────────────────────────────────────────────
# Auto-detect executables via PATH (with common fallback locations);
# fail early with a clear message if missing.

_COMMON_FFMPEG_DIRS = [
    Path("D:/FFMPEG/bin"),
    Path("C:/FFmpeg/bin"),
    Path("C:/ProgramData/chocolatey/bin"),   # Chocolatey install
]

def _find_exe(name: str, fallback_dirs: list = None) -> str | None:
    """Look for an executable on PATH, then in common fallback directories."""
    found = shutil.which(name)
    if found:
        return found
    if fallback_dirs:
        for d in fallback_dirs:
            candidate = Path(d) / f"{name}.exe"
            if candidate.exists():
                return str(candidate)
    return None

_AUTO_EDITOR = _find_exe("auto-editor")
_FFMPEG = _find_exe("ffmpeg", _COMMON_FFMPEG_DIRS)
_FFPROBE = _find_exe("ffprobe", _COMMON_FFMPEG_DIRS)

if not _AUTO_EDITOR:
    raise RuntimeError(
        "auto-editor not found. Install it with:\n"
        "  pip install auto-editor"
    )
if not _FFMPEG or not _FFPROBE:
    raise RuntimeError(
        "FFmpeg not found. Install FFmpeg and add its bin/ folder\n"
        "to your system PATH, e.g. download from https://ffmpeg.org/download.html\n"
        "and add D:\\FFMPEG\\bin to your PATH environment variable."
    )

_PROCESS_ENV = os.environ.copy()
# Ensure common FFmpeg dirs are included in the subprocess PATH
_extra_paths = [str(Path(_FFMPEG).parent)]
_PROCESS_ENV["PATH"] = os.pathsep.join(_extra_paths + [os.environ.get("PATH", "")])


# ── Helpers ──────────────────────────────────────────────────────────────────────

def _stem(path: Path) -> str:
    """Return the file stem, stripping any double extension like .mkv.mp4."""
    name = path.name
    for ext in (".mp4", ".mov", ".mkv", ".avi", ".flv", ".webm"):
        if name.lower().endswith(ext):
            return name[: -len(ext)]
    return path.stem


def _temp_path() -> Path:
    """A unique temp path in the output dir for the silence-removed file."""
    return OUTPUT_DIR / f"_clean_{uuid.uuid4().hex}.mp4"


# ── Public API ───────────────────────────────────────────────────────────────────

# def remove_silence(input_path: Path) -> Path:
#     """
#     Cut out silence using auto-editor for timing, then stitch the loud
#     segments back together with a single ffmpeg trim+concat filtergraph.

#     IMPORTANT: this used to use the concat *demuxer* with `-c copy`
#     (stream copy) for a "lossless" stitch. That only works if every cut
#     point lands exactly on a keyframe. auto-editor picks cut points from
#     audio silence, not keyframe position, so almost none of them do — with
#     `-c copy` the video decoder has no reference frame to start from at
#     those points, which is exactly why output had correct audio but a
#     black/frozen video track. Re-encoding via trim+concat filters decodes
#     and re-encodes every frame, so cuts are always frame-accurate
#     regardless of keyframe position. It costs an extra encode pass, but
#     correctness matters more than that here — and this cleaned file gets
#     re-encoded again in split_and_export anyway.
#     """
#     import json

#     # ── Step 1: Get auto-editor timeline as JSON ────────────────────────────
#     json_path = _temp_path().with_suffix(".json")
#     cmd = [
#         _AUTO_EDITOR,
#         str(input_path),
#         "--edit", f"audio:threshold={SILENT_THRESHOLD}",
#         "--when-silent", "cut",
#         "--margin", "0.1s",
#         # "--export", "json",
#         # "--output", str(json_path),
#         "--print-timeline",
#         "--no-open",
#     ]
#     result = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
#                             env=_PROCESS_ENV, errors="replace")
#     if result.returncode != 0 or not json_path.exists():
#         if json_path.exists():
#             json_path.unlink(missing_ok=True)
#         raise RuntimeError(
#             f"auto-editor failed to generate timeline for {input_path.name}:\n"
#             f"{result.stderr.strip()[:1000]}"
#         )

#     # ── Step 2: Parse JSON to extract loud (non-silent) segments ────────────
#     with open(json_path, "r", encoding="utf-8") as f:
#         timeline = json.load(f)

#     # The expected structure: { "source": "...", "newFps": N, "sections": [...] }
#     # Each section: { "dur": N, "context": "silent"|"loud" }
#     sections = timeline.get("sections", [])
#     loud_segments = []
#     cursor = 0.0
#     for sec in sections:
#         dur = sec.get("dur", 0.0)
#         if dur <= 0:
#             continue
#         if sec.get("context") == "loud":
#             loud_segments.append((cursor, cursor + dur))
#         cursor += dur

#     json_path.unlink(missing_ok=True)  # Clean up

#     if not loud_segments:
#         # Everything was silent — return original file unchanged
#         logger.warning("auto-editor marked entire file as silent, using original")
#         return input_path

#     # # ── Step 3: Build ffmpeg concat file ────────────────────────────────────
#     # concat_path = _temp_path().with_suffix(".txt")
#     # with open(concat_path, "w", encoding="utf-8") as f:
#     #     for start, end in loud_segments:
#     #         duration = end - start
#     #         f.write(f"file '{input_path.as_posix()}'\n")
#     #         f.write(f"inpoint {start}\n")
#     #         f.write(f"outpoint {end}\n")

#     # # ── Step 4: Run ffmpeg concat with stream copy (lossless) ───────────────
#     # temp_out = _temp_path()
#     # concat_cmd = [
#     #     _FFMPEG,
#     #     "-f", "concat",
#     #     "-safe", "0",
#     #     "-i", str(concat_path),
#     #     "-c", "copy",               # No re-encode — preserve original quality
#     #     "-y",
#     #     str(temp_out),
#     # ]
#     # concat_result = subprocess.run(concat_cmd, capture_output=True, text=True,
#     #                                 timeout=1800, env=_PROCESS_ENV, errors="replace")
#     # concat_path.unlink(missing_ok=True)

#     # if concat_result.returncode != 0:
#     #     if temp_out.exists():
#     #         temp_out.unlink(missing_ok=True)
#     #     raise RuntimeError(
#     #         f"ffmpeg concat failed for {input_path.name}:\n"
#     #         f"{concat_result.stderr.strip()[:1000]}"
#     #     )

#     # return temp_out

#     # ── Step 3: Build a single trim+concat filtergraph ───────────────────────
#     # Frame-accurate by construction: trim/atrim decode-cut at the exact
#     # timestamp regardless of keyframe position, setpts/asetpts reset each
#     # segment's clock to 0 so concat can stitch them with no gaps/overlaps.
#     filter_parts = []
#     concat_refs = []
#     for i, (start, end) in enumerate(loud_segments):
#         filter_parts.append(
#             f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}]"
#         )
#         filter_parts.append(
#             f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}]"
#         )
#         concat_refs.append(f"[v{i}][a{i}]")

#     filter_complex = (
#         ";".join(filter_parts)
#         + ";"
#         + "".join(concat_refs)
#         + f"concat=n={len(loud_segments)}:v=1:a=1[outv][outa]"
#     )

#     # ── Step 4: Run ffmpeg with the filtergraph (re-encode, frame-accurate) ──
#     temp_out = _temp_path()
#     concat_cmd = [
#         _FFMPEG,
#         "-i", str(input_path),
#         "-filter_complex", filter_complex,
#         "-map", "[outv]", "-map", "[outa]",
#         "-c:v", "libx264", "-preset", "fast", "-crf", "18",
#         "-c:a", "aac", "-b:a", "192k",
#         "-y",
#         str(temp_out),
#     ]
#     concat_result = subprocess.run(concat_cmd, capture_output=True, text=True,
#                                     timeout=1800, env=_PROCESS_ENV, errors="replace")

#     if concat_result.returncode != 0:
#         if temp_out.exists():
#             temp_out.unlink(missing_ok=True)
#         raise RuntimeError(
#             f"ffmpeg trim+concat failed for {input_path.name}:\n"
#             f"{concat_result.stderr.strip()[:1000]}"
#         )

#     return temp_out

def remove_silence(input_path: Path) -> Path:
    """
    Remove silent sections using ffmpeg's silencedetect + trim+concat
    filtergraph — no auto-editor dependency.

    Uses ffmpeg's silencedetect filter to find loud segments, then
    stitches them with trim+concat (frame-accurate, always valid video).
    """
    import re as _re

    # ── Step 1: Run silencedetect to get silent/loud boundaries ──────────
    # silencedetect outputs lines like:
    #   [silencedetect @ ...] silence_start: 12.34
    #   [silencedetect @ ...] silence_end: 15.67 | silence_duration: 3.33
    detect_cmd = [
        _FFMPEG, "-i", str(input_path),
        "-af", f"silencedetect=noise=-{abs(SILENT_THRESHOLD)*100:.0f}dB:d=0.5",
        "-f", "null", "-",
    ]
    logger.info("Detecting silence in %s ...", input_path.name)
    detect_r = subprocess.run(detect_cmd, capture_output=True, text=True,
                              timeout=600, env=_PROCESS_ENV, errors="replace")
    if detect_r.returncode not in (0, 1):
        raise RuntimeError(
            f"ffmpeg silencedetect failed for {input_path.name}:\n"
            f"{detect_r.stderr.strip()[:1000]}"
        )

    # Parse silence intervals from stderr
    silence_starts = []
    silence_ends = []
    for line in detect_r.stderr.split("\n"):
        m = _re.search(r"silence_start:\s+([\d.]+)", line)
        if m:
            silence_starts.append(float(m.group(1)))
        m = _re.search(r"silence_end:\s+([\d.]+)", line)
        if m:
            silence_ends.append(float(m.group(1)))

    duration = get_duration(input_path)

    # Build loud segments (inverse of silence intervals)
    loud_segments = []
    if not silence_starts:
        # No silence detected — return original
        logger.info("  → No silence detected, using original file")
        return input_path

    # Add leading loud segment before first silence (only if substantial)
    if silence_starts[0] > 1.0:
        loud_segments.append((0.0, silence_starts[0]))

    for i in range(len(silence_ends)):
        seg_start = silence_ends[i]
        # Apply margin: extend loud segment start by moving it earlier
        seg_start = max(0.0, seg_start - 0.1)  # 100ms margin from config
        if i + 1 < len(silence_starts):
            seg_end = silence_starts[i + 1]
        else:
            seg_end = duration
        # Apply margin: extend loud segment end
        seg_end = min(duration, seg_end + 0.1)
        if seg_end - seg_start > 1.0:  # Skip tiny segments (< 1s)
            loud_segments.append((seg_start, seg_end))

    # Also add trailing loud segment after last silence (only if substantial)
    if silence_ends and silence_ends[-1] < duration:
        seg_start = max(0.0, silence_ends[-1] - 0.1)
        if duration - seg_start > 1.0:
            loud_segments.append((seg_start, duration))

    if not loud_segments:
        logger.warning("No loud segments found — using original file")
        return input_path

    logger.info("  → %d loud segment(s) found", len(loud_segments))

    # ── Step 2: Stitch loud segments with trim+concat filtergraph ─────────
    filter_parts = []
    concat_refs = []
    for i, (seg_start, seg_end) in enumerate(loud_segments):
        filter_parts.append(
            f"[0:v]trim=start={seg_start}:end={seg_end},setpts=PTS-STARTPTS[v{i}]"
        )
        filter_parts.append(
            f"[0:a]atrim=start={seg_start}:end={seg_end},asetpts=PTS-STARTPTS[a{i}]"
        )
        concat_refs.append(f"[v{i}][a{i}]")

    filter_complex = (
        ";".join(filter_parts)
        + ";"
        + "".join(concat_refs)
        + f"concat=n={len(loud_segments)}:v=1:a=1[outv][outa]"
    )

    temp_out = _temp_path()
    concat_cmd = [
        _FFMPEG,
        "-i", str(input_path),
        "-filter_complex", filter_complex,
        "-map", "[outv]", "-map", "[outa]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-y",
        str(temp_out),
    ]
    logger.info("  → Stitching %d segment(s) with trim+concat ...", len(loud_segments))
    concat_r = subprocess.run(concat_cmd, capture_output=True, text=True,
                              timeout=1800, env=_PROCESS_ENV, errors="replace")
    if concat_r.returncode != 0 or not temp_out.exists():
        if temp_out.exists():
            temp_out.unlink(missing_ok=True)
        raise RuntimeError(
            f"ffmpeg trim+concat failed for {input_path.name}:\n"
            f"{concat_r.stderr.strip()[:1000]}"
        )

    # ── Verify ────────────────────────────────────────────────────────────
    try:
        new_dur = get_duration(temp_out)
        if new_dur < 1.0:
            raise RuntimeError(f"Output file is too short: {new_dur}s")
        logger.info("  → Cleaned temp file: %s (%.1fs)", temp_out.name, new_dur)
    except Exception as e:
        if temp_out.exists():
            temp_out.unlink(missing_ok=True)
        raise RuntimeError(f"Cleaned file appears corrupted: {e}")

    return temp_out

def get_duration(file_path: Path) -> float:
    """Return duration in seconds via ffprobe."""
    cmd = [
        _FFPROBE, "-v", "error",
        "-show_entries", "format=duration",
        "-of", "csv=p=0",
        str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                            env=_PROCESS_ENV, errors="replace")
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(
            f"ffprobe could not get duration for {file_path.name}: "
            f"{result.stderr.strip()[:500]}"
        )
    return float(result.stdout.strip())


def split_and_export(cleaned_path: Path, original_stem: str, portrait: bool = False) -> List[Path]:
    """
    Apply Deepseek's correct segment math, then call ffmpeg per segment.
    Returns a list of output file paths.

    portrait: when False (default — use this while testing the cut logic),
        output keeps the input's native resolution, only fps is normalized.
        When True, output is forced to WIDTH x HEIGHT (1080x1920) with
        letterbox padding — this is the CapCut-ready mode from the plan.
        Flip this to True once you've confirmed cuts are correct.
    """
    total = get_duration(cleaned_path)
    n_full = int(total // MAX_SEGMENT_SECONDS)
    remainder = total % MAX_SEGMENT_SECONDS

    # ── Segment lengths ──────────────────────────────────────────────────────
    lengths: List[float] = [float(MAX_SEGMENT_SECONDS)] * n_full

    if remainder < MIN_TAIL_SECONDS and n_full > 0:
        # Merge remainder into the last full segment
        if lengths:
            lengths[-1] += remainder
    else:
        if remainder > 0:
            lengths.append(remainder)

    # ── Export each segment ──────────────────────────────────────────────────
    output_paths: List[Path] = []
    cursor = 0.0

    for i, seg_len in enumerate(lengths, start=1):
        part_name = f"{original_stem}_Part{i}.mp4"
        out_path = OUTPUT_DIR / part_name

        if portrait:
            # Scale to fit 1080x1920 preserving aspect ratio, then pad to
            # fill remaining space — no cropping, full frame always visible.
            filter_chain = (
                f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
                f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,fps={FPS}"
            )
        else:
            # Testing mode: keep input's native resolution, only normalize fps.
            filter_chain = f"fps={FPS}"

        # Use -ss BEFORE -i (fast seek) for speed + reliability.
        # The blank-video bug was caused by -ss AFTER -i on files
        # with VFR / broken timestamps from auto-editor.  -ss before
        # -i avoids that, and -fflags +genpts fixes timestamp issues.
        cmd = [
            _FFMPEG,
            "-fflags", "+genpts",
            "-ss", str(cursor),
            "-i", str(cleaned_path),
            "-t", str(seg_len),
            "-vf", filter_chain,
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-y",
            str(out_path),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                                env=_PROCESS_ENV)
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed on {part_name}:\n{result.stderr.strip()[:1000]}"
            )

        output_paths.append(out_path)
        cursor += seg_len

    return output_paths


def archive_raw(raw_path: Path) -> None:
    """Move the original recording to the archive directory."""
    dest = ARCHIVE_DIR / raw_path.name
    # Avoid name collision
    if dest.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = ARCHIVE_DIR / f"{raw_path.stem}_{timestamp}{raw_path.suffix}"
    raw_path.rename(dest)