"""
demo_report.py — generates a sample report using realistic mock data.

Use this to preview what clients will see, without setting up the full VPS.
The mock data matches the exact schema that stage3_fuse.py produces on
a real run.

Run:
    python demo_report.py
    open output_demo/report.html
"""

import sys
from pathlib import Path

sys.path.insert(0, '.')
from stage5_report import generate
from stage4_store import store


# Realistic mock output from a 4-minute shop video
demo = {
    "video_summary": (
        "4 minutes of afternoon footage from a medium-traffic jewelry shop. "
        "3 customers entered; 2 were engaged by staff, one browsed the diamond section "
        "for over a minute without being approached and left. "
        "One staff member used their personal phone for 64 seconds while a customer was present."
    ),
    "kpis": {
        "video_duration_sec": 240.0,
        "distinct_persons_detected": 7,
        "customers_identified": 3,
        "staff_identified": 3,
        "engagement_rate_pct": 66.7,
        "staff_active_time_pct": 48.0,
        "unattended_events": 2,
        "phone_use_incidents": 1,
        "phone_use_total_sec": 64.0,
        "top_performer": "Woman in green saree at the gold chain counter",
        "needs_coaching": "Man in blue shirt near the diamond display",
    },
    "people": [
        {
            "person_description": "Woman in green saree at the gold chain counter",
            "role": "staff",
            "first_seen_sec": 0.0, "last_seen_sec": 240.0,
            "activities": [
                {"label": "idle", "start_sec": 0, "end_sec": 22, "detail": "behind counter, waiting"},
                {"label": "engaging_customer", "start_sec": 22, "end_sec": 95, "detail": "showing gold chains"},
                {"label": "engaging_customer", "start_sec": 142, "end_sec": 215, "detail": "helping young couple with bangles"},
                {"label": "idle", "start_sec": 215, "end_sec": 240, "detail": ""},
            ],
        },
        {
            "person_description": "Man in blue shirt near the diamond display",
            "role": "staff",
            "first_seen_sec": 0.0, "last_seen_sec": 240.0,
            "activities": [
                {"label": "idle", "start_sec": 0, "end_sec": 60, "detail": ""},
                {"label": "using_phone", "start_sec": 60, "end_sec": 124, "detail": "thumb-scrolling personal phone"},
                {"label": "chatting_staff", "start_sec": 124, "end_sec": 180, "detail": "talking to colleague"},
                {"label": "idle", "start_sec": 180, "end_sec": 240, "detail": ""},
            ],
        },
        {
            "person_description": "Woman in white kurta at billing counter",
            "role": "staff",
            "first_seen_sec": 10.0, "last_seen_sec": 240.0,
            "activities": [
                {"label": "idle", "start_sec": 10, "end_sec": 195, "detail": "at billing, no customers yet"},
                {"label": "engaging_customer", "start_sec": 195, "end_sec": 235, "detail": "processing payment"},
            ],
        },
        {
            "person_description": "Elderly lady in red saree browsing gold chains",
            "role": "customer",
            "first_seen_sec": 15.0, "last_seen_sec": 105.0,
            "activities": [
                {"label": "entering", "start_sec": 15, "end_sec": 22},
                {"label": "being_assisted", "start_sec": 22, "end_sec": 95, "detail": "shown multiple chains"},
                {"label": "exiting", "start_sec": 95, "end_sec": 105},
            ],
        },
        {
            "person_description": "Man in formal clothes at diamond display",
            "role": "customer",
            "first_seen_sec": 75.0, "last_seen_sec": 150.0,
            "activities": [
                {"label": "entering", "start_sec": 75, "end_sec": 82},
                {"label": "browsing", "start_sec": 82, "end_sec": 125, "detail": "looking at diamond rings, no staff approaches"},
                {"label": "waiting", "start_sec": 125, "end_sec": 145, "detail": "near staff but ignored"},
                {"label": "exiting", "start_sec": 145, "end_sec": 150, "detail": "leaves without purchase"},
            ],
        },
        {
            "person_description": "Young couple entering together",
            "role": "customer",
            "first_seen_sec": 130.0, "last_seen_sec": 235.0,
            "activities": [
                {"label": "entering", "start_sec": 130, "end_sec": 138},
                {"label": "browsing", "start_sec": 138, "end_sec": 142},
                {"label": "being_assisted", "start_sec": 142, "end_sec": 195, "detail": "selecting bangles"},
                {"label": "billing", "start_sec": 195, "end_sec": 235, "detail": "at billing counter"},
            ],
        },
        {
            "person_description": "Delivery person passing through entrance",
            "role": "unknown",
            "first_seen_sec": 170.0, "last_seen_sec": 180.0,
            "activities": [
                {"label": "entering", "start_sec": 170, "end_sec": 175},
                {"label": "exiting", "start_sec": 175, "end_sec": 180},
            ],
        },
    ],
    "events": [
        {
            "source": "vlm", "event_type": "good_engagement",
            "start_sec": 22.0, "end_sec": 95.0, "severity": "low",
            "description": "Staff (woman in green saree) spent 73 seconds actively showing gold chains to elderly customer — excellent engagement.",
            "track_id": 4,
        },
        {
            "source": "vlm", "event_type": "staff_on_phone",
            "start_sec": 60.0, "end_sec": 124.0, "severity": "high",
            "description": "Male staff member near diamond display used personal phone for 64 seconds while a customer was browsing the diamond section alone.",
            "track_id": None,
        },
        {
            "source": "vlm", "event_type": "unattended_customer",
            "start_sec": 82.0, "end_sec": 145.0, "severity": "high",
            "description": "Man in formal clothes browsed the diamond display for 63 seconds. Nearest staff was on phone. Left un-engaged.",
            "track_id": 5,
        },
        {
            "source": "cv", "event_type": "unattended_customer",
            "start_sec": 85.0, "end_sec": 145.0, "severity": "medium",
            "description": "Customer (tracked ID 5) was in the shop with no engaging staff for 60 seconds.",
            "track_id": 5,
        },
        {
            "source": "vlm", "event_type": "missed_opportunity",
            "start_sec": 145.0, "end_sec": 150.0, "severity": "high",
            "description": "High-value customer (diamond section) exited without any staff interaction. Potential lost sale.",
            "track_id": None,
        },
        {
            "source": "vlm", "event_type": "good_engagement",
            "start_sec": 142.0, "end_sec": 235.0, "severity": "low",
            "description": "Young couple greeted within 4s of entering; taken through full browse-to-billing journey.",
            "track_id": 6,
        },
    ],
    "phone_incidents": [
        {
            "staff_description": "Man in blue shirt near the diamond display",
            "start_sec": 60.0, "end_sec": 124.0, "duration_sec": 64.0,
            "detail": "looking at personal phone, thumb scrolling",
        }
    ],
    "tracks_summary": {
        1: {"track_id": 1, "start_sec": 0, "end_sec": 240, "duration_sec": 240, "role": "staff", "description": "Woman in green saree"},
        2: {"track_id": 2, "start_sec": 0, "end_sec": 240, "duration_sec": 240, "role": "staff", "description": "Man in blue shirt"},
        3: {"track_id": 3, "start_sec": 10, "end_sec": 240, "duration_sec": 230, "role": "staff", "description": "Woman in white kurta"},
        4: {"track_id": 4, "start_sec": 15, "end_sec": 105, "duration_sec": 90, "role": "customer", "description": "Elderly lady"},
        5: {"track_id": 5, "start_sec": 75, "end_sec": 150, "duration_sec": 75, "role": "customer", "description": "Man in formal clothes"},
        6: {"track_id": 6, "start_sec": 130, "end_sec": 235, "duration_sec": 105, "role": "customer", "description": "Young couple"},
        7: {"track_id": 7, "start_sec": 170, "end_sec": 180, "duration_sec": 10, "role": "unknown", "description": "Delivery person"},
    },
}

if __name__ == "__main__":
    out_dir = Path("output_demo")
    out_dir.mkdir(exist_ok=True)
    store(demo, "demo_footage.mp4", out_dir / "events.db")
    report = generate(demo, out_dir, shop_name="Saraf Jewellers (Andheri)")
    print(f"\n✓ Demo report: {report.absolute()}")
    print(f"✓ Demo DB:     {(out_dir / 'events.db').absolute()}")
    print(f"\nOpen the report in your browser to see what clients will see.")
