"""
Stage 3: Fuse CV tracks with VLM analysis

Takes:
  - tracks: precise bounding boxes + IDs + frame timestamps (from CV)
  - vlm: natural-language behavior descriptions + events (from VLM)

Produces unified events with:
  - Precise timing (from CV)
  - Meaningful labels (from VLM)
  - Computed KPIs for the report

Match strategy: for each CV track, find the VLM person whose [first_seen, last_seen]
window overlaps most with the track's [start, end]. Not perfect — a prototype — but
it's the right approach and improves as VLM quality improves.
"""

from __future__ import annotations

import json
from pathlib import Path


def fuse(tracks_data: dict, vlm_data: dict) -> dict:
    """Combine CV tracks and VLM analysis into unified events."""
    print("\n[Stage 3] Fusing CV tracks with VLM analysis...")

    tracks = tracks_data.get("tracks", {})
    video_duration = tracks_data.get("video", {}).get("duration_sec", 0)
    vlm_people = vlm_data.get("people", [])

    # Map CV tracks to VLM people by time overlap
    track_to_vlm: dict[int, dict] = {}
    for tid_str, track in tracks.items():
        tid = int(tid_str)
        best_match = None
        best_overlap = 0.0
        for person in vlm_people:
            overlap = _time_overlap(
                track["start_sec"], track["end_sec"],
                person["first_seen_sec"], person["last_seen_sec"],
            )
            if overlap > best_overlap:
                best_overlap = overlap
                best_match = person
        if best_match and best_overlap > 0.3:
            track_to_vlm[tid] = best_match

    # Unified event list: VLM events + CV-derived unattended events
    events = []
    for e in vlm_data.get("events", []):
        events.append({
            "source": "vlm",
            "event_type": e["event_type"],
            "start_sec": round(e["start_sec"], 2),
            "end_sec": round(e["end_sec"], 2),
            "severity": e.get("severity", "medium"),
            "description": e.get("description", ""),
            "track_id": None,
        })

    # CV-only unattended detection: customer track stretches with no staff co-present
    staff_intervals = []
    customer_intervals = []
    for tid_str, track in tracks.items():
        tid = int(tid_str)
        role = "unknown"
        if tid in track_to_vlm:
            role = track_to_vlm[tid]["role"]
        interval = (track["start_sec"], track["end_sec"])
        if role == "staff":
            staff_intervals.append(interval)
        elif role == "customer":
            customer_intervals.append((interval, tid))

    for (cstart, cend), tid in customer_intervals:
        unattended = _find_unattended_stretch(cstart, cend, staff_intervals, min_gap=45)
        for (ustart, uend) in unattended:
            events.append({
                "source": "cv",
                "event_type": "unattended_customer",
                "start_sec": round(ustart, 2),
                "end_sec": round(uend, 2),
                "severity": "high" if (uend - ustart) > 120 else "medium",
                "description": (
                    f"Customer (tracked ID {tid}) was in the shop with no staff "
                    f"co-present for {uend - ustart:.0f} seconds"
                ),
                "track_id": tid,
            })

    events.sort(key=lambda e: e["start_sec"])

    # Compute KPIs
    num_customers = sum(1 for p in vlm_people if p["role"] == "customer")
    num_staff = sum(1 for p in vlm_people if p["role"] == "staff")

    # Engagement rate: customers who had being_assisted activity
    attended = sum(
        1 for p in vlm_people
        if p["role"] == "customer"
        and any(a["label"] == "being_assisted" for a in p.get("activities", []))
    )
    engagement_rate = (attended / num_customers * 100) if num_customers > 0 else 0.0

    # Staff phone-use aggregation
    phone_seconds = 0.0
    phone_incidents = []
    for p in vlm_people:
        if p["role"] != "staff":
            continue
        for a in p.get("activities", []):
            if a["label"] == "using_phone":
                dur = a["end_sec"] - a["start_sec"]
                phone_seconds += dur
                phone_incidents.append({
                    "staff_description": p["person_description"],
                    "start_sec": a["start_sec"],
                    "end_sec": a["end_sec"],
                    "duration_sec": round(dur, 2),
                    "detail": a.get("detail", ""),
                })

    # Staff active %
    staff_active_sec = 0.0
    staff_total_onfloor_sec = 0.0
    for p in vlm_people:
        if p["role"] != "staff":
            continue
        staff_total_onfloor_sec += p["last_seen_sec"] - p["first_seen_sec"]
        for a in p.get("activities", []):
            if a["label"] in ("being_assisted", "engaging_customer"):
                staff_active_sec += a["end_sec"] - a["start_sec"]
    active_pct = (staff_active_sec / staff_total_onfloor_sec * 100) if staff_total_onfloor_sec > 0 else 0.0

    unattended_count = sum(1 for e in events if e["event_type"] == "unattended_customer")

    kpis = {
        "video_duration_sec": round(video_duration, 2),
        "distinct_persons_detected": len(tracks),
        "customers_identified": num_customers,
        "staff_identified": num_staff,
        "engagement_rate_pct": round(engagement_rate, 1),
        "staff_active_time_pct": round(active_pct, 1),
        "unattended_events": unattended_count,
        "phone_use_incidents": len(phone_incidents),
        "phone_use_total_sec": round(phone_seconds, 2),
        "top_performer": _find_top_performer(vlm_people),
        "needs_coaching": _find_needs_coaching(vlm_people),
    }

    fused = {
        "video_summary": vlm_data.get("video_summary", ""),
        "kpis": kpis,
        "people": vlm_people,
        "events": events,
        "phone_incidents": phone_incidents,
        "tracks_summary": {
            int(tid): {
                "track_id": int(tid),
                "duration_sec": t["duration_sec"],
                "start_sec": t["start_sec"],
                "end_sec": t["end_sec"],
                "role": (track_to_vlm.get(int(tid)) or {}).get("role", "unknown"),
                "description": (track_to_vlm.get(int(tid)) or {}).get("person_description", ""),
            }
            for tid, t in tracks.items()
        },
    }

    print(f"[Stage 3] Done. {num_customers} customers, {num_staff} staff, "
          f"{engagement_rate:.0f}% engagement, {unattended_count} unattended events")
    return fused


# --------------- helpers ---------------

def _time_overlap(a_start, a_end, b_start, b_end):
    if a_end <= a_start:
        return 0.0
    return max(0, min(a_end, b_end) - max(a_start, b_start)) / (a_end - a_start)


def _find_unattended_stretch(cstart, cend, staff_intervals, min_gap=45.0):
    present = []
    for (s, e) in staff_intervals:
        overlap_s, overlap_e = max(s, cstart), min(e, cend)
        if overlap_e > overlap_s:
            present.append((overlap_s, overlap_e))

    present.sort()
    merged = []
    for interval in present:
        if merged and interval[0] <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], interval[1]))
        else:
            merged.append(interval)

    gaps = []
    cursor = cstart
    for (s, e) in merged:
        if s - cursor >= min_gap:
            gaps.append((cursor, s))
        cursor = max(cursor, e)
    if cend - cursor >= min_gap:
        gaps.append((cursor, cend))
    return gaps


def _find_top_performer(people):
    best, best_time = None, 0.0
    for p in people:
        if p["role"] != "staff":
            continue
        t = sum(a["end_sec"] - a["start_sec"] for a in p.get("activities", [])
                if a["label"] in ("being_assisted", "engaging_customer"))
        if t > best_time:
            best_time, best = t, p["person_description"]
    return best


def _find_needs_coaching(people):
    worst, worst_score = None, 0.0
    for p in people:
        if p["role"] != "staff":
            continue
        t = sum(a["end_sec"] - a["start_sec"] for a in p.get("activities", [])
                if a["label"] in ("using_phone", "idle", "chatting_staff"))
        if t > worst_score:
            worst_score, worst = t, p["person_description"]
    return worst


if __name__ == "__main__":
    out_dir = Path("output")
    with open(out_dir / "tracks.json") as f:
        tracks = json.load(f)
    with open(out_dir / "vlm_analysis.json") as f:
        vlm = json.load(f)
    fused = fuse(tracks, vlm)
    with open(out_dir / "fused.json", "w") as f:
        json.dump(fused, f, indent=2)
