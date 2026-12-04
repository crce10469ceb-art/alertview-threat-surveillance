"""
test_stream.py
==============
Streams frames from a Live Webcam or Video File to the FastAPI Surveillance Backend.

Usage:
  # Test with Live Webcam (index 0):
  python test_stream.py --source 0

  # Test with a Video File (.mp4, .avi):
  python test_stream.py --source path/to/video.mp4

  # Test specific camera ID & zone:
  python test_stream.py --source 0 --camera CAM-C12 --zone C
"""

import argparse
import time
import cv2
import requests

def run_stream(source: str, api_url: str, camera_id: str, fps: int):
    # Parse source as int if webcam index
    src = int(source) if source.isdigit() else source
    cap = cv2.VideoCapture(src)

    if not cap.isOpened():
        print(f"[ERROR] Cannot open video source: '{source}'")
        return

    print(f"\n=======================================================")
    print(f" Streaming to FastAPI Backend: {api_url}")
    print(f" Camera ID: {camera_id}")
    print(f" Source   : {source}")
    print(f" Press 'q' in the OpenCV window to stop.")
    print(f"=======================================================\n")

    delay = max(1, int(1000 / fps))
    frame_count = 0
    alerts_triggered = 0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            print("[INFO] End of video stream / file reached.")
            break

        frame_count += 1

        # Encode frame to JPEG
        _, img_encoded = cv2.imencode(".jpg", frame)

        # Post frame to Backend /stream/process-frame
        try:
            files = {"file": ("frame.jpg", img_encoded.tobytes(), "image/jpeg")}
            data = {"camera_id": camera_id, "ipeto": "true"}
            
            res = requests.post(f"{api_url}/stream/process-frame", files=files, data=data, timeout=15)
            
            if res.status_code == 200:
                resp_json = res.json()
                motion = resp_json.get("motion_detected", False)
                skipped = resp_json.get("skipped_inference", False)
                eval_data = resp_json.get("evaluation", {})
                severity = eval_data.get("severity", "none").upper()
                rule = eval_data.get("rule_name", "N/A")
                alert_created = resp_json.get("alert_created", False)

                if alert_created:
                    alerts_triggered += 1

                # Visual overlay on frame
                color = (0, 200, 0) if severity == "NONE" else ((0, 0, 255) if severity == "DANGER" else (0, 165, 255))
                status_text = f"CAM: {camera_id} | SEVERITY: {severity} | RULE: {rule}"
                cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                
                motion_text = "MOTION: ACTIVE" if motion else "STATIC (GATE ACTIVE)"
                cv2.putText(frame, motion_text, (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                if alert_created:
                    cv2.putText(frame, "!!! ALERT GENERATED & PUSHED TO WEBSOCKET !!!", (10, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

                raw_signals = eval_data.get("raw_signals", {})
                detected_weapons = [w.get("class") for w in raw_signals.get("weapons", [])]
                
                print(f"[Frame {frame_count:04d}] Motion={motion} | Skipped={skipped} | Severity={severity} | Rule={rule} | Weapons={detected_weapons} | Alert={alert_created}")
            else:
                print(f"[WARN] Backend HTTP {res.status_code}: {res.text}")

        except requests.exceptions.RequestException as e:
            print(f"[ERROR] Failed to connect to backend at {api_url}: {e}")

        # Display window
        cv2.imshow("Surveillance Live Stream Test (Press 'q' to quit)", frame)
        if cv2.waitKey(delay) & 0xFF == ord('q'):
            print("[INFO] Quitting stream test.")
            break

    cap.release()
    cv2.destroyAllWindows()
    print(f"\n[DONE] Total frames processed: {frame_count}, Total alerts created: {alerts_triggered}")

def upload_video(video_path: str, api_url: str, camera_id: str):
    import os
    if not os.path.exists(video_path):
        print(f"[ERROR] Video file not found: '{video_path}'")
        return

    filename = os.path.basename(video_path)
    print(f"\n=======================================================")
    print(f" Uploading Video for Full Analysis: {filename}")
    print(f" Target API: {api_url}/stream/process-video")
    print(f" Camera ID : {camera_id}")
    print(f"=======================================================\n")
    print("[INFO] Analyzing video with Behavioral Violence LSTM, Weapon YOLO, and Face models...")

    try:
        with open(video_path, "rb") as f:
            files = {"file": (filename, f, "video/mp4")}
            data = {"camera_id": camera_id, "ipeto": "true"}
            res = requests.post(f"{api_url}/stream/process-video", files=files, data=data, timeout=60)

        if res.status_code == 200:
            result = res.json()
            eval_data = result.get("evaluation", {})
            behavior = result.get("behavior_result", {})
            print("\n---------------- DETECTION REPORT ----------------")
            print(f"Status           : {result.get('status')}")
            print(f"Frames Analyzed  : {result.get('total_frames')}")
            print(f"Behavior Label   : {behavior.get('label')} (Confidence: {behavior.get('confidence', 0)*100:.1f}%)")
            print(f"Weapons Detected : {result.get('weapons_detected')}")
            print(f"Faces Detected   : {result.get('faces_detected')}")
            print(f"Overall Severity : {eval_data.get('severity', 'NONE').upper()}")
            print(f"Triggered Rule   : {eval_data.get('rule_name', 'N/A')}")
            print(f"Alert Created    : {result.get('alert_created')} (Alert ID: #{result.get('alert_id')})")
            if result.get("alert_created"):
                print("[SUCCESS] Alert pushed over /ws/live WebSocket to Frontend Live Feed!")
            print("--------------------------------------------------\n")
        else:
            print(f"[ERROR] Server responded with HTTP {res.status_code}: {res.text}")

    except Exception as e:
        print(f"[ERROR] Failed to send video: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live Stream and Video Analysis Test Script")
    parser.add_argument("--source", type=str, default=None, help="Webcam index (e.g., 0) or path to video file (.mp4, .avi) for frame-by-frame streaming")
    parser.add_argument("--video", type=str, default=None, help="Path to video file (.mp4, .avi) for instant full video behavioral & threat analysis")
    parser.add_argument("--url", type=str, default="http://localhost:8000", help="FastAPI Backend base URL")
    parser.add_argument("--camera", type=str, default="CAM-C12", help="Camera ID registered in backend")
    parser.add_argument("--fps", type=int, default=15, help="Target streaming FPS for --source mode")

    args = parser.parse_args()
    if args.video:
        upload_video(args.video, args.url, args.camera)
    elif args.source:
        run_stream(args.source, args.url, args.camera, args.fps)
    else:
        # Default to webcam 0
        run_stream("0", args.url, args.camera, args.fps)

