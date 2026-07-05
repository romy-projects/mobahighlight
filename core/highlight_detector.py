"""
Phase 2 — Real Highlight Detection for MOBA Clipper.

Replaces the flat 60s splitting with event-based windowing that detects:
  1. Audio peaks (RMS energy spikes → team fights / announcer callouts)
  2. OCR text detection (kill-feed announcements like Savage/Penta Kill)
  3. Visual template matching (fallback for edge cases)

Events are merged by proximity and exported as windows with pre/post roll.
Falls back to Phase 1's fixed-window splitting if no events are found.
"""
import logging
import subprocess
from pathlib import Path
from typing import List, Tuple, Optional

import numpy as np

from config import (
    OUTPUT_DIR, TEMPLATES_DIR,
    WIDTH, HEIGHT, FPS,
    PRE_ROLL, POST_ROLL, MIN_CLIP_SECONDS, MAX_HIGHLIGHT_SECONDS,
    RMS_WINDOW_SECONDS, RMS_PERCENTILE, RMS_MIN_DURATION,
    TEMPLATE_MATCH_THRESHOLD, TEMPLATE_SCALE_RANGE,
    MAX_SEGMENT_SECONDS, MIN_TAIL_SECONDS,
    OCR_KEYWORDS, OCR_CONFIDENCE_THRESHOLD, OCR_SAMPLE_FPS,
)
from core.processor import get_duration, _FFMPEG, _FFPROBE, _PROCESS_ENV

logger = logging.getLogger("moba-clipper.highlight")


# ── Audio RMS detection ──────────────────────────────────────────────────────────

# def _load_audio_for_rms(file_path: Path, sr: int = 44100) -> Optional[np.ndarray]:
#     """Extract audio as mono float array for RMS computation."""
#     try:
#         import librosa
#     except ImportError:
#         logger.warning("librosa not installed, audio RMS detection disabled")
#         return None

#     try:
#         y, _ = librosa.load(str(file_path), sr=sr, mono=True)
#         return y
#     except Exception as exc:
#         logger.warning("Could not load audio from %s: %s", file_path.name, exc)
#         return None

def _load_audio_for_rms(file_path: Path, sr: int = 44100) -> Optional[np.ndarray]:
    """Extract audio as mono float array for RMS computation using ffmpeg."""
    import tempfile
    import subprocess
    
    try:
        import librosa
    except ImportError:
        logger.warning("librosa not installed, audio RMS detection disabled")
        return None

    # Create temporary WAV file
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_file:
        temp_wav = Path(tmp_file.name)
    
    try:
        # Extract audio using ffmpeg
        cmd = [
            _FFMPEG,
            "-i", str(file_path),
            "-ac", "1",           # Mono
            "-ar", str(sr),       # Sample rate
            "-vn",                # No video
            "-y",                 # Overwrite
            str(temp_wav)
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, 
                                timeout=120, env=_PROCESS_ENV)
        
        if result.returncode != 0 or not temp_wav.exists():
            logger.warning("ffmpeg audio extraction failed for %s", file_path.name)
            return None
            
        # Load the extracted audio with librosa
        y, _ = librosa.load(str(temp_wav), sr=sr, mono=True)
        return y
        
    except Exception as exc:
        logger.warning("Could not load audio from %s: %s", file_path.name, exc)
        return None
    finally:
        # Clean up temp file
        if temp_wav.exists():
            temp_wav.unlink()

def _detect_audio_events(
    audio: np.ndarray, sr: int
) -> List[Tuple[float, float]]:
    """
    Detect "loud" events via RMS energy.
    Returns list of (start_seconds, end_seconds) ranges.
    """
    import librosa
    import numpy as np

    hop_length = int(sr * RMS_WINDOW_SECONDS)
    
    # Compute RMS
    rms = librosa.feature.rms(y=audio, hop_length=hop_length)[0]
    times = librosa.times_like(rms, sr=sr, hop_length=hop_length)

    # Log RMS statistics for debugging
    logger.info(f"RMS stats - min: {np.min(rms):.6f}, max: {np.max(rms):.6f}, mean: {np.mean(rms):.6f}")
    logger.info(f"RMS percentile {RMS_PERCENTILE}%: {np.percentile(rms, RMS_PERCENTILE):.6f}")
    
    # Try different thresholds if needed
    threshold = np.percentile(rms, RMS_PERCENTILE)
    
    # For debugging: also try a lower threshold if nothing is detected
    low_threshold = np.percentile(rms, 70)  # Lower threshold for testing
    logger.info(f"Alternative threshold (70%): {low_threshold:.6f}")
    
    above = rms > threshold
    above_count = np.sum(above)
    logger.info(f"Frames above threshold: {above_count} out of {len(above)} ({above_count/len(above)*100:.1f}%)")

    events: List[Tuple[float, float]] = []
    in_event = False
    event_start = 0.0

    for i, active in enumerate(above):
        if active and not in_event:
            event_start = times[i]
            in_event = True
        elif active and in_event:
            pass
        elif not active and in_event:
            duration = times[i] - event_start
            if duration >= RMS_MIN_DURATION:
                events.append((event_start, times[i]))
                logger.info(f"Audio event detected: {event_start:.2f}s - {times[i]:.2f}s (duration: {duration:.2f}s)")
            in_event = False

    # Handle event at end of file
    if in_event:
        duration = times[-1] - event_start
        if duration >= RMS_MIN_DURATION:
            events.append((event_start, times[-1]))
            logger.info(f"Audio event detected (end): {event_start:.2f}s - {times[-1]:.2f}s (duration: {duration:.2f}s)")

    logger.info(f"Total audio events: {len(events)}")
    return events

def _detect_audio_events_energy(
    audio: np.ndarray, sr: int
) -> List[Tuple[float, float]]:
    """
    Simpler energy-based detection using raw amplitude.
    """
    import numpy as np
    
    # Compute energy in windows
    window_samples = int(sr * 0.5)  # 500ms windows
    hop_samples = int(sr * 0.1)     # 100ms hops
    
    energies = []
    times = []
    
    for i in range(0, len(audio) - window_samples, hop_samples):
        chunk = audio[i:i + window_samples]
        energy = np.sqrt(np.mean(chunk ** 2))
        energies.append(energy)
        times.append(i / sr)
    
    # Find events based on energy threshold
    threshold = np.percentile(energies, 85)  # Lower threshold for more events
    logger.info(f"Energy threshold (85%): {threshold:.6f}")
    
    above = np.array(energies) > threshold
    logger.info(f"Frames above threshold: {np.sum(above)} out of {len(above)}")
    
    events: List[Tuple[float, float]] = []
    in_event = False
    event_start = 0.0
    
    for i, active in enumerate(above):
        if active and not in_event:
            event_start = times[i]
            in_event = True
        elif not active and in_event:
            duration = times[i] - event_start
            if duration >= 1.0:  # At least 1 second
                events.append((event_start, times[i]))
                logger.info(f"Energy event: {event_start:.2f}s - {times[i]:.2f}s")
            in_event = False
    
    if in_event:
        duration = times[-1] - event_start
        if duration >= 1.0:
            events.append((event_start, times[-1]))
    
    return events

# ── OCR text detection ───────────────────────────────────────────────────────────

def _detect_ocr_events(
    file_path: Path,
) -> List[Tuple[float, float]]:
    """
    Run OCR on video frames to detect kill-feed text announcements.
    Scans middle-top region of screen where multikill notifications appear.
    Returns list of (start_seconds, end_seconds) for frames with keyword matches.
    """
    try:
        import easyocr
        import cv2
    except ImportError:
        logger.warning("easyocr not installed, OCR detection disabled")
        return []

    events: List[Tuple[float, float]] = []
    duration = get_duration(file_path)
    
    # Initialize reader (lazy load, caches model)
    reader = easyocr.Reader(['en'], gpu=False, verbose=False)
    
    cap = cv2.VideoCapture(str(file_path))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or FPS
    
    # Sample at OCR_SAMPLE_FPS frames per second
    sample_interval = max(1, int(fps / OCR_SAMPLE_FPS))
    
    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % sample_interval != 0:
            frame_idx += 1
            continue

        # Get frame dimensions
        h, w = frame.shape[:2]
        
        # Define ROI: middle-top region (roughly 20% from top, centered horizontally)
        roi_height = int(h * 0.3)  # 30% of height
        roi_width = int(w * 0.8)   # 80% of width
        y_start = int(h * 0.1)     # 10% from top
        x_start = int((w - roi_width) / 2)
        
        roi = frame[y_start:y_start + roi_height, x_start:x_start + roi_width]
        
        # Run OCR on ROI
        try:
            results = reader.readtext(roi, detail=1, paragraph=False)
            for bbox, text, conf in results:
                if conf >= OCR_CONFIDENCE_THRESHOLD:
                    text_upper = text.upper().strip()
                    for keyword in OCR_KEYWORDS:
                        if keyword.upper() in text_upper:
                            ts = frame_idx / fps
                            events.append((ts, ts + 1.0))
                            logger.debug(
                                "OCR match '%s' at %.1fs (conf=%.2f)",
                                keyword, ts, conf,
                            )
                            break
        except Exception as exc:
            logger.debug("OCR error on frame %d: %s", frame_idx, exc)

        frame_idx += 1

    cap.release()
    return events


# ── Visual template matching (fallback) ───────────────────────────────────────────

def _load_templates(templates_dir: Path) -> List[Tuple[str, np.ndarray]]:
    """Load template images from the templates directory."""
    if not templates_dir.exists():
        logger.info("No templates directory found at %s", templates_dir)
        return []

    import cv2

    templates: List[Tuple[str, np.ndarray]] = []
    for ext in (".png", ".jpg", ".jpeg"):
        for tpl_path in sorted(templates_dir.glob(f"*{ext}")):
            img = cv2.imread(str(tpl_path), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                name = tpl_path.stem
                templates.append((name, img))
                logger.debug("Loaded template: %s (%sx%s)", name, img.shape[1], img.shape[0])
            else:
                logger.warning("Could not load template: %s", tpl_path)
    return templates


def _detect_visual_events(
    file_path: Path, templates: List[Tuple[str, np.ndarray]]
) -> List[Tuple[float, float]]:
    """
    Run multi-scale template matching across frames of the video.
    Returns list of (start_seconds, end_seconds) for frames with matches.
    """
    if not templates:
        return []

    import cv2

    events: List[Tuple[float, float]] = []
    duration = get_duration(file_path)
    cap = cv2.VideoCapture(str(file_path))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    sample_interval = max(1, int(total_frames // duration))  # ~1 fps

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % sample_interval != 0:
            frame_idx += 1
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        for tpl_name, tpl in templates:
            for scale in np.linspace(*TEMPLATE_SCALE_RANGE, num=5):
                scaled = cv2.resize(tpl, None, fx=scale, fy=scale)
                if scaled.shape[0] > gray.shape[0] or scaled.shape[1] > gray.shape[1]:
                    continue
                try:
                    result = cv2.matchTemplate(gray, scaled, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, _ = cv2.minMaxLoc(result)
                    if max_val >= TEMPLATE_MATCH_THRESHOLD:
                        ts = frame_idx / FPS
                        events.append((ts, ts + 1.0))
                        logger.debug(
                            "Template match '%s' at %.1fs (conf=%.2f)",
                            tpl_name, ts, max_val,
                        )
                        break
                except cv2.error:
                    continue

        frame_idx += 1

    cap.release()
    return events


# ── Event merging & windowing ────────────────────────────────────────────────────

def _merge_events(
    events: List[Tuple[float, float]], total_duration: float
) -> List[Tuple[float, float]]:
    """
    Merge overlapping or near-overlapping events, then expand with pre/post roll.
    """
    if not events:
        return []

    # Sort by start time
    sorted_events = sorted(events, key=lambda e: e[0])

    # Merge overlapping events
    merged: List[Tuple[float, float]] = [sorted_events[0]]
    for start, end in sorted_events[1:]:
        last_start, last_end = merged[-1]
        if start - last_end <= MIN_CLIP_SECONDS:
            # Merge: extend the last event
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))

    # Expand with pre/post roll and clamp to file bounds
    windows: List[Tuple[float, float]] = []
    for ev_start, ev_end in merged:
        win_start = max(0.0, ev_start - PRE_ROLL)
        win_end = min(total_duration, ev_end + POST_ROLL)

        # Enforce minimum clip length
        if win_end - win_start < MIN_CLIP_SECONDS:
            centre = (ev_start + ev_end) / 2
            half_min = MIN_CLIP_SECONDS / 2
            win_start = max(0.0, centre - half_min)
            win_end = min(total_duration, centre + half_min)

        # Cap at max length
        if win_end - win_start > MAX_HIGHLIGHT_SECONDS:
            centre = (ev_start + ev_end) / 2
            half_max = MAX_HIGHLIGHT_SECONDS / 2
            win_start = max(0.0, centre - half_max)
            win_end = min(total_duration, centre + half_max)

        windows.append((win_start, win_end))

    # Deduplicate overlapping windows after expansion
    final: List[Tuple[float, float]] = []
    for start, end in windows:
        if final and start - final[-1][1] <= 1.0:
            prev_start, prev_end = final[-1]
            final[-1] = (prev_start, max(prev_end, end))
        else:
            final.append((start, end))

    return final


# ── Phase 1 fallback splitting ───────────────────────────────────────────────────

def _fallback_split(total: float) -> List[Tuple[float, float]]:
    """Phase 1 fixed-window splitting as fallback if no events detected."""
    windows: List[Tuple[float, float]] = []
    n_full = int(total // MAX_SEGMENT_SECONDS)
    remainder = total % MAX_SEGMENT_SECONDS

    cursor = 0.0
    for _ in range(n_full):
        windows.append((cursor, cursor + MAX_SEGMENT_SECONDS))
        cursor += MAX_SEGMENT_SECONDS

    if remainder >= MIN_TAIL_SECONDS or n_full == 0:
        windows.append((cursor, cursor + remainder))
    elif windows:
        # Merge tail into last window
        last_start, last_end = windows.pop()
        windows.append((last_start, last_end + remainder))

    return windows


# ── Export ───────────────────────────────────────────────────────────────────────

def export_clip_windows(
    source_path: Path,
    windows: List[Tuple[float, float]],
    original_stem: str,
    portrait: bool = False,
) -> List[Path]:
    """
    Given a list of (start, end) windows, export each as a vertical clip.
    Returns list of output file paths.
    """
    output_paths: List[Path] = []

    for i, (start, end) in enumerate(windows, start=1):
        length = end - start
        part_name = f"{original_stem}_Highlight{i}.mp4"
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

        # Use -ss BEFORE -i (fast seek) for speed, then re-encode the
        # segment.  For a re-encode pipeline, fast-seek to the nearest
        # keyframe is fine — every frame after that gets decoded and
        # re-encoded properly.  The blank-video bug was caused by using
        # -ss AFTER -i on files with VFR / broken timestamps from
        # auto-editor; moving -ss before -i avoids that issue entirely.
        # Add -fflags +genpts to regenerate timestamps on the fly.
        cmd = [
            _FFMPEG,
            "-fflags", "+genpts",
            "-ss", str(start),
            "-i", str(source_path),
            "-t", str(length),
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
                                env=_PROCESS_ENV, errors="replace")
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed on {part_name}:\n{result.stderr.strip()[:1000]}"
            )

        output_paths.append(out_path)
        logger.info("  → Exported: %s (%.1f–%.1fs, %.1fs)", part_name, start, end, length)

    return output_paths


# ── Main entry point ─────────────────────────────────────────────────────────────

def detect_and_export(
    cleaned_path: Path,
    original_stem: str,
) -> List[Path]:
    """
    Run full Phase 2 detection pipeline on a silence-removed file.

    1. Audio RMS event detection
    2. OCR text detection (kill announcements)
    3. Visual template matching (fallback)
    4. Merge events into windows
    5. Export windows as vertical clips
    6. Fall back to Phase 1 splitting if no events found

    Returns list of output file paths.
    """
    total_duration = get_duration(cleaned_path)

    # ── Step 1: Audio RMS ──────────────────────────────────────────────────────
    audio = _load_audio_for_rms(cleaned_path)
    audio_events: List[Tuple[float, float]] = []
    if audio is not None:
        audio_events = _detect_audio_events(audio, sr=44100)
        
        # If RMS finds nothing, try energy-based detection
        if not audio_events:
            logger.info("RMS detection found no events, trying energy-based detection...")
            audio_events = _detect_audio_events_energy(audio, sr=44100)
        
        logger.info("Audio RMS: %d event(s) detected", len(audio_events))

    # ── Step 2: OCR text detection ─────────────────────────────────────────────
    ocr_events: List[Tuple[float, float]] = _detect_ocr_events(cleaned_path)
    logger.info("OCR: %d event(s) detected", len(ocr_events))

    # ── Step 3: Visual template matching (fallback) ─────────────────────────────
    templates = _load_templates(TEMPLATES_DIR)
    visual_events: List[Tuple[float, float]] = []
    if templates:
        visual_events = _detect_visual_events(cleaned_path, templates)
        logger.info("Visual: %d event(s) detected from %d template(s)",
                     len(visual_events), len(templates))

    # ── Step 4: Merge all events ──────────────────────────────────────────────
    all_events = audio_events + ocr_events + visual_events

    if not all_events:
        logger.info("No highlight events detected — falling back to Phase 1 splitting")
        windows = _fallback_split(total_duration)
    else:
        windows = _merge_events(all_events, total_duration)
        logger.info("Merged into %d highlight window(s)", len(windows))

    # ── Step 5: Export ─────────────────────────────────────────────────────────
    output_paths = export_clip_windows(cleaned_path, windows, original_stem, portrait=True)

    return output_paths