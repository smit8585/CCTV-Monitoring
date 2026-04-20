"""
stage0_preprocess.py — Normalize ANY video into a format the pipeline can handle.

This is the robustness layer. Given any MP4/MOV/AVI/whatever from the user,
produces a clean normalized video ready for the rest of the pipeline.

Handles:
- Wrong codec (H.265, MJPEG, whatever) → transcodes to H.264
- Weird aspect ratio / rotation → auto-corrects
- Too large / too high res → scales down to 720p max, 4fps
- Too long → auto-trims to max duration (default 10 min, configurable)
- Low light → detects and warns
- Empty video → detects and warns

If this stage succeeds, every downstream stage will work.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TypedDict


class PreprocessResult(TypedDict):
    path: str              # path to normalized video
    duration_sec: float
    width: int
    height: int
    fps: float
    warnings: list[str]    # surfaced to the user in the UI
    ok: bool               # if False, pipeline should bail out


# Configurable limits
MAX_DURATION_SEC = 600      # 10 minutes — beyond this, auto-trim
TARGET_LONG_EDGE = 960      # downscale so longest side is 960px
TARGET_FPS = 4              # Gemini works fine at low fps, saves tokens
MIN_BRIGHTNESS = 30         # average Y value below this = too dark


def _probe_video(path: str) -> dict:
    """Use ffprobe to get video metadata without loading it."""
    result = subprocess.run(
        ["ffprobe", "-v", "error",
         "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,duration,codec_name,display_aspect_ratio",
         "-show_entries", "format=duration,size",
         "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    data = json.loads(result.stdout)
    stream = data["streams"][0] if data.get("streams") else {}
    fmt = data.get("format", {})

    # frame rate comes as a fraction string like "30/1"
    fps_str = stream.get("r_frame_rate", "30/1")
    num, den = fps_str.split("/")
    fps = float(num) / float(den) if float(den) > 0 else 30.0

    return {
        "width": int(stream.get("width", 0)),
        "height": int(stream.get("height", 0)),
        "fps": fps,
        "duration": float(fmt.get("duration", stream.get("duration", 0))),
        "codec": stream.get("codec_name", "unknown"),
        "size_bytes": int(fmt.get("size", 0)),
    }


def _measure_brightness(path: str) -> float:
    """Sample a few frames and return average luma (0-255)."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error",
         "-i", path,
         "-vf", "select='not(mod(n\\,100))',signalstats,metadata=print:key=lavfi.signalstats.YAVG",
         "-f", "null", "-"],
        capture_output=True, text=True,
    )
    # Parse YAVG values from stderr
    import re
    values = re.findall(r"YAVG=([\d.]+)", result.stderr)
    if not values:
        return 128  # assume OK if we can't measure
    nums = [float(v) for v in values]
    return sum(nums) / len(nums)


def preprocess(input_path: str, output_dir: Path) -> PreprocessResult:
    """Normalize a video for the pipeline. Returns metadata + warnings."""
    input_path = str(input_path)
    output_dir.mkdir(exist_ok=True)
    normalized = output_dir / "normalized.mp4"
    warnings: list[str] = []

    print(f"\n[Stage 0] Probing {input_path}...")

    try:
        meta = _probe_video(input_path)
    except (subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as e:
        return PreprocessResult(
            path="", duration_sec=0, width=0, height=0, fps=0,
            warnings=[f"Could not read video file: {e}"],
            ok=False,
        )

    print(f"[Stage 0] Input: {meta['width']}x{meta['height']} "
          f"@ {meta['fps']:.1f}fps, {meta['duration']:.1f}s, codec={meta['codec']}")

    if meta["duration"] < 2:
        return PreprocessResult(
            path="", duration_sec=meta["duration"], width=0, height=0, fps=0,
            warnings=["Video is too short (under 2 seconds)."],
            ok=False,
        )

    # Check duration; trim if needed
    trim_to = min(meta["duration"], MAX_DURATION_SEC)
    if meta["duration"] > MAX_DURATION_SEC:
        warnings.append(
            f"Video is {meta['duration']:.0f}s long; processing first "
            f"{MAX_DURATION_SEC}s only. In production this would process the "
            f"whole shift."
        )

    # Decide scale: only downscale, never upscale
    long_edge = max(meta["width"], meta["height"])
    if long_edge > TARGET_LONG_EDGE:
        # Use a scale filter that preserves aspect and makes long edge == target
        scale_filter = (
            f"scale='if(gt(iw,ih),{TARGET_LONG_EDGE},-2)'"
            f":'if(gt(iw,ih),-2,{TARGET_LONG_EDGE})'"
        )
    else:
        scale_filter = "scale=iw:ih"  # no-op

    # Force even dimensions (h264 requires it)
    scale_filter += ",scale=trunc(iw/2)*2:trunc(ih/2)*2"

    # Build the ffmpeg command
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", input_path,
        "-t", str(trim_to),
        "-vf", f"{scale_filter},fps={TARGET_FPS}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "25",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-an",  # no audio (we don't use it)
        str(normalized),
    ]

    print(f"[Stage 0] Normalizing → {normalized}...")
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        return PreprocessResult(
            path="", duration_sec=0, width=0, height=0, fps=0,
            warnings=[f"ffmpeg failed: {e.stderr.decode()[:200]}"],
            ok=False,
        )

    # Re-probe to get actual output dims
    final = _probe_video(str(normalized))

    # Brightness check
    brightness = _measure_brightness(str(normalized))
    if brightness < MIN_BRIGHTNESS:
        warnings.append(
            f"Footage is very dark (average brightness {brightness:.0f}/255). "
            f"Person detection accuracy may be reduced. Expect some missed detections."
        )

    print(f"[Stage 0] Output: {final['width']}x{final['height']} "
          f"@ {final['fps']:.1f}fps, {final['duration']:.1f}s "
          f"(brightness={brightness:.0f})")
    if warnings:
        print(f"[Stage 0] {len(warnings)} warning(s):")
        for w in warnings:
            print(f"   ⚠ {w}")

    return PreprocessResult(
        path=str(normalized),
        duration_sec=final["duration"],
        width=final["width"],
        height=final["height"],
        fps=final["fps"],
        warnings=warnings,
        ok=True,
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python stage0_preprocess.py <input_video>")
        sys.exit(1)
    out_dir = Path("output")
    result = preprocess(sys.argv[1], out_dir)
    print(f"\nResult: ok={result['ok']}, path={result['path']}")
    if result["warnings"]:
        print("Warnings:")
        for w in result["warnings"]:
            print(f"  - {w}")
