"""
Stage 2 (hardened Gemini version)

Robustness features:
- Retries on transient API errors
- Falls back to Gemini 3 Flash if 2.5 Pro rate-limits
- Long videos auto-chunked into 2-minute segments
- JSON parse recovery (strips markdown fences, finds JSON if wrapped in prose)
- Empty-video handling (returns empty analysis gracefully)
- Honest error messages surfaced to UI
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from google import genai
from google.genai import types

PRIMARY_MODEL = "gemini-2.5-flash"
FALLBACK_MODEL = "gemini-2.5-flash-lite"

MAX_CHUNK_SEC = 120
MAX_RETRIES = 3


ANALYSIS_PROMPT = """You are analyzing CCTV-style footage from a jewelry or saree shop in India.

For every distinct PERSON you see, classify them as:
  - "staff" (shop employees, usually uniformed, behind counters)
  - "customer" (visitors browsing, being shown products)
  - "unknown" if you genuinely cannot tell

For each person, describe their activities using these labels:
  entering / exiting / browsing / being_assisted / waiting / billing
  engaging_customer (staff actively helping someone)
  idle (staff on floor but not engaged)
  using_phone (staff on personal phone)
  chatting_staff (staff talking to each other)

Flag NOTABLE EVENTS:
  - unattended_customer: customer waiting with no staff help
  - staff_on_phone: staff on phone while customers are present
  - good_engagement: particularly attentive staff behavior
  - missed_opportunity: customer left without engagement

If the video shows an empty shop with no people, return empty arrays — that is fine, do not invent activity.

Return valid JSON only. All timestamps in seconds from the start of this clip."""


RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "video_summary": {"type": "string"},
        "people": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "person_description": {"type": "string"},
                    "role": {"type": "string", "enum": ["staff", "customer", "unknown"]},
                    "first_seen_sec": {"type": "number"},
                    "last_seen_sec": {"type": "number"},
                    "activities": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string"},
                                "start_sec": {"type": "number"},
                                "end_sec": {"type": "number"},
                                "detail": {"type": "string"}
                            },
                            "required": ["label", "start_sec", "end_sec"]
                        }
                    }
                },
                "required": ["person_description", "role", "first_seen_sec", "last_seen_sec", "activities"]
            }
        },
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "event_type": {"type": "string", "enum": [
                        "unattended_customer", "staff_on_phone",
                        "good_engagement", "missed_opportunity"
                    ]},
                    "start_sec": {"type": "number"},
                    "end_sec": {"type": "number"},
                    "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                    "description": {"type": "string"}
                },
                "required": ["event_type", "start_sec", "end_sec", "severity", "description"]
            }
        }
    },
    "required": ["video_summary", "people", "events"]
}


def _empty_analysis(reason: str = "") -> dict:
    return {
        "video_summary": f"No activity detected{(': ' + reason) if reason else ''}.",
        "people": [],
        "events": [],
    }


def _parse_json_robust(text: str) -> dict | None:
    """Parse Gemini response even if JSON wrapped in fences or prose."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return None


def _upload_and_wait(client, video_path: str, max_wait: int = 60):
    uploaded = client.files.upload(file=video_path)
    waited = 0
    while uploaded.state.name == "PROCESSING" and waited < max_wait:
        time.sleep(3)
        waited += 3
        uploaded = client.files.get(name=uploaded.name)
    if uploaded.state.name != "ACTIVE":
        raise RuntimeError(f"Video upload failed: state={uploaded.state.name}")
    return uploaded


def _call_model(client, uploaded, model: str) -> str:
    response = client.models.generate_content(
        model=model,
        contents=[uploaded, ANALYSIS_PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RESPONSE_SCHEMA,
            temperature=0.1,
        ),
    )
    return response.text


def _analyze_one_clip(client, clip_path: str, clip_offset_sec: float) -> dict:
    """Analyze one clip with retries and model fallback."""
    uploaded = None
    last_error = None

    for attempt_model in [PRIMARY_MODEL, FALLBACK_MODEL]:
        for attempt in range(MAX_RETRIES):
            try:
                if uploaded is None:
                    uploaded = _upload_and_wait(client, clip_path)

                raw = _call_model(client, uploaded, attempt_model)
                parsed = _parse_json_robust(raw)

                if parsed is None:
                    print(f"   [warn] {attempt_model} attempt {attempt+1}: JSON parse failed")
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(2 ** attempt)
                        continue
                    break

                # Offset timestamps to global video time
                parsed.setdefault("people", [])
                parsed.setdefault("events", [])
                parsed.setdefault("video_summary", "")
                for p in parsed["people"]:
                    p["first_seen_sec"] = p.get("first_seen_sec", 0) + clip_offset_sec
                    p["last_seen_sec"] = p.get("last_seen_sec", 0) + clip_offset_sec
                    for a in p.get("activities", []):
                        a["start_sec"] = a.get("start_sec", 0) + clip_offset_sec
                        a["end_sec"] = a.get("end_sec", 0) + clip_offset_sec
                for e in parsed["events"]:
                    e["start_sec"] = e.get("start_sec", 0) + clip_offset_sec
                    e["end_sec"] = e.get("end_sec", 0) + clip_offset_sec

                try:
                    client.files.delete(name=uploaded.name)
                except Exception:
                    pass

                return parsed

            except Exception as e:
                last_error = e
                msg = str(e)
                print(f"   [warn] {attempt_model} attempt {attempt+1}: {msg[:100]}")
                if "429" in msg or "rate" in msg.lower() or "quota" in msg.lower():
                    break
                if attempt < MAX_RETRIES - 1:
                    time.sleep(2 ** attempt)

    print(f"   [error] All retries exhausted: {last_error}")
    return _empty_analysis(f"VLM error — {str(last_error)[:80]}")


def _split_long_video(video_path: str, output_dir: Path) -> list[tuple[str, float]]:
    """Split long videos into chunks. Returns [(chunk_path, offset_sec), ...]."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True, check=True,
    )
    duration = float(probe.stdout.strip())

    if duration <= MAX_CHUNK_SEC:
        return [(video_path, 0.0)]

    chunks_dir = output_dir / "_chunks"
    chunks_dir.mkdir(exist_ok=True)

    chunks = []
    start = 0.0
    idx = 0
    while start < duration:
        end = min(start + MAX_CHUNK_SEC, duration)
        chunk_path = chunks_dir / f"chunk_{idx:02d}.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error",
             "-ss", f"{start:.2f}", "-i", video_path,
             "-t", f"{end - start:.2f}",
             "-c", "copy",
             str(chunk_path)],
            check=True,
        )
        chunks.append((str(chunk_path), start))
        start = end
        idx += 1
    return chunks


def _merge_chunk_results(chunk_results: list[dict]) -> dict:
    """Merge chunk analyses and dedupe people by description."""
    summaries = [c.get("video_summary", "") for c in chunk_results if c.get("video_summary")]
    merged = {
        "video_summary": " ".join(summaries)[:500],
        "people": [p for c in chunk_results for p in c.get("people", [])],
        "events": [e for c in chunk_results for e in c.get("events", [])],
    }

    deduped = []
    for p in merged["people"]:
        key = re.sub(r"\s+", " ", p["person_description"].lower().strip())[:40]
        match = next((d for d in deduped if d.get("_key") == key), None)
        if match:
            match["first_seen_sec"] = min(match["first_seen_sec"], p["first_seen_sec"])
            match["last_seen_sec"] = max(match["last_seen_sec"], p["last_seen_sec"])
            match["activities"].extend(p.get("activities", []))
        else:
            deduped.append({**p, "_key": key})
    for d in deduped:
        d.pop("_key", None)
    merged["people"] = deduped

    return merged


def analyze_video(video_path: str, output_dir: Path) -> dict:
    """Main entry. Handles chunking, retries, and fallbacks."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY not set. Get one free at https://aistudio.google.com/apikey"
        )

    print(f"\n[Stage 2] Initializing Gemini client...")
    client = genai.Client(api_key=api_key)

    chunks = _split_long_video(video_path, output_dir)
    if len(chunks) > 1:
        print(f"[Stage 2] Video is long — split into {len(chunks)} chunks.")

    chunk_results = []
    for i, (chunk_path, offset) in enumerate(chunks):
        print(f"[Stage 2] Analyzing chunk {i+1}/{len(chunks)} (offset {offset:.0f}s)...")
        result = _analyze_one_clip(client, chunk_path, offset)
        chunk_results.append(result)

    merged = _merge_chunk_results(chunk_results) if len(chunks) > 1 else chunk_results[0]

    out_path = output_dir / "vlm_analysis.json"
    with open(out_path, "w") as f:
        json.dump(merged, f, indent=2)

    num_people = len(merged.get("people", []))
    num_events = len(merged.get("events", []))
    print(f"[Stage 2] Done. {num_people} people, {num_events} events.")
    if merged.get("video_summary"):
        print(f"          Summary: {merged['video_summary'][:140]}")
    return merged


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python stage2_gemini.py <video.mp4>")
        sys.exit(1)
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)
    analyze_video(sys.argv[1], out_dir)
