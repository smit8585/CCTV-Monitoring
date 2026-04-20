"""
Stage 1: Detection & Tracking (CV layer)

Runs YOLOv8n person detection + ByteTrack on the video.
Outputs:
  - tracks.json: every tracked person with bounding boxes per frame
  - annotated.mp4: video with boxes drawn on
  - stage1_elapsed.txt: timing info

This gives us the PRECISE WHEN: exactly when each person entered, where they
stood, when they left. The VLM in stage 2 gives us the MEANINGFUL WHAT.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path

import cv2
import supervision as sv
from ultralytics import YOLO

# YOLOv8n is the smallest model — runs fine on CPU.
# For production, swap to YOLOX (Apache-2.0) — same detection quality.
MODEL_SIZE = "n"
PERSON_CLASS = 0  # COCO class index for "person"

# Process every Nth frame. At 30fps, FRAME_SKIP=2 gives us 15 detections/sec
# which is plenty for tracking people at walking speed.
FRAME_SKIP = 2


def run_detection(video_path: str, output_dir: Path) -> dict:
    """Run detection + tracking. Returns tracks dict."""
    print(f"\n[Stage 1] Loading YOLOv8{MODEL_SIZE}...")
    model = YOLO(f"yolov8{MODEL_SIZE}.pt")

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_sec = total_frames / fps if fps > 0 else 0

    print(f"[Stage 1] Video: {width}x{height} @ {fps:.1f}fps, {duration_sec:.1f}s, {total_frames} frames")

    # Annotated output
    annotated_path = output_dir / "annotated.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(annotated_path), fourcc, fps, (width, height))

    box_annotator = sv.BoxAnnotator(thickness=2)
    label_annotator = sv.LabelAnnotator(text_thickness=1, text_scale=0.5)
    trace_annotator = sv.TraceAnnotator(thickness=1, trace_length=30)

    # Track accumulator: id -> list of detection records
    tracks: dict[int, list[dict]] = defaultdict(list)

    last_detections = None
    frame_index = 0

    print("[Stage 1] Running detection + tracking...")
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        timestamp = frame_index / fps

        if frame_index % FRAME_SKIP == 0:
            results = model.track(
                frame,
                persist=True,
                classes=[PERSON_CLASS],
                conf=0.35,
                verbose=False,
                tracker="bytetrack.yaml",
            )
            detections = sv.Detections.from_ultralytics(results[0])

            if detections.tracker_id is not None:
                for i, tid in enumerate(detections.tracker_id):
                    x1, y1, x2, y2 = detections.xyxy[i].tolist()
                    tracks[int(tid)].append({
                        "frame": frame_index,
                        "timestamp": round(timestamp, 2),
                        "bbox": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                        "confidence": round(float(detections.confidence[i]), 3),
                    })

            last_detections = detections

        # Annotate the frame (use last_detections for skipped frames)
        if last_detections is not None and last_detections.tracker_id is not None:
            labels = [f"ID {tid}" for tid in last_detections.tracker_id]
            annotated_frame = box_annotator.annotate(frame.copy(), last_detections)
            annotated_frame = label_annotator.annotate(annotated_frame, last_detections, labels)
            annotated_frame = trace_annotator.annotate(annotated_frame, last_detections)
        else:
            annotated_frame = frame

        writer.write(annotated_frame)

        frame_index += 1
        if frame_index % 60 == 0:
            pct = 100 * frame_index / max(total_frames, 1)
            print(f"   ...frame {frame_index}/{total_frames} ({pct:.0f}%)")

    cap.release()
    writer.release()

    # Build per-track summary
    track_summary = {}
    for tid, detections_list in tracks.items():
        if len(detections_list) < 5:  # filter spurious blips
            continue
        start = detections_list[0]["timestamp"]
        end = detections_list[-1]["timestamp"]
        centers = [
            ((d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2)
            for d in detections_list
        ]
        avg_x = sum(c[0] for c in centers) / len(centers)
        avg_y = sum(c[1] for c in centers) / len(centers)
        track_summary[int(tid)] = {
            "track_id": int(tid),
            "start_sec": start,
            "end_sec": end,
            "duration_sec": round(end - start, 2),
            "num_detections": len(detections_list),
            "avg_position": [round(avg_x, 1), round(avg_y, 1)],
            "detections": detections_list,
        }

    output = {
        "video": {
            "path": video_path,
            "fps": fps,
            "width": width,
            "height": height,
            "duration_sec": round(duration_sec, 2),
            "total_frames": total_frames,
        },
        "tracks": track_summary,
    }

    with open(output_dir / "tracks.json", "w") as f:
        json.dump(output, f, indent=2)

    print(f"[Stage 1] Done. {len(track_summary)} distinct persons found.")
    return output


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python stage1_detect.py <video.mp4>")
        sys.exit(1)
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)
    run_detection(sys.argv[1], out_dir)
