import cv2
import face_recognition
import numpy as np
from pathlib import Path
from datetime import datetime
import time

import db

ENCODING_DIR = Path("encodings")
ENCODING_DIR.mkdir(exist_ok=True)

KNOWN_ENCODINGS: list = []
KNOWN_NAMES: list = []
KNOWN_ROLLS: list = []

COOLDOWN_SECONDS = 10


def refresh_roster():
    global KNOWN_ENCODINGS, KNOWN_NAMES, KNOWN_ROLLS
    persons = db.get_all_persons(active_only=True)
    KNOWN_ENCODINGS = [np.frombuffer(p["embedding"], dtype=np.float64) for p in persons]
    KNOWN_NAMES = [p["name"] for p in persons]
    KNOWN_ROLLS = [p["roll_no"] for p in persons]


def to_rgb(frame):
    """Safely convert any frame to RGB uint8."""
    if frame is None:
        return None
    # Ensure uint8
    if frame.dtype != np.uint8:
        frame = np.clip(frame, 0, 255).astype(np.uint8)
    # Convert based on channels
    if len(frame.shape) == 2:
        # Grayscale -> RGB
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
    elif frame.shape[2] == 4:
        # BGRA -> RGB
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2RGB)
    elif frame.shape[2] == 3:
        # BGR -> RGB
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return None


def register_person(roll_no, user_id, name, camera_index=0, samples=5):
    cam = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    # Warm up — discard first several frames
    for _ in range(10):
        cam.read()
        time.sleep(0.05)

    count = 0
    attempts = 0
    max_attempts = 100
    temp_encodings = []

    while count < samples and attempts < max_attempts:
        attempts += 1
        ret, frame = cam.read()

        if not ret or frame is None or frame.size == 0:
            time.sleep(0.1)
            continue

        rgb_frame = to_rgb(frame)
        if rgb_frame is None:
            continue

        try:
            boxes = face_recognition.face_locations(rgb_frame)
            encodings = face_recognition.face_encodings(rgb_frame, boxes)
        except Exception as e:
            print(f"  Frame error: {e}")
            continue

        if encodings:
            temp_encodings.append(encodings[0])
            count += 1
            print(f"  Captured sample {count}/{samples}")
        else:
            print(f"  Attempt {attempts}: no face detected, retrying...")

        time.sleep(0.1)

    cam.release()

    if temp_encodings:
        avg_encoding = np.mean(temp_encodings, axis=0)
        npy_path = ENCODING_DIR / f"{roll_no}_{user_id}.npy"
        np.save(str(npy_path), avg_encoding)
        db.upsert_person(roll_no, user_id, name, avg_encoding)
        return True

    return False


def run_attendance_session(event, camera_index=0, on_marked=None, on_frame=None, stop_event=None):
    cam = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    # Warm up
    for _ in range(10):
        cam.read()
        time.sleep(0.05)

    last_marked: dict[str, float] = {}

    while not (stop_event and stop_event.is_set()):
        ret, frame = cam.read()

        if not ret or frame is None or frame.size == 0:
            time.sleep(0.1)
            continue

        rgb_frame = to_rgb(frame)
        if rgb_frame is None:
            continue

        if on_frame:
            on_frame(frame)

        try:
            face_locations = face_recognition.face_locations(rgb_frame)
            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
        except Exception as e:
            print(f"  Frame error: {e}")
            continue

        for encoding in face_encodings:
            if not KNOWN_ENCODINGS:
                continue

            matches = face_recognition.compare_faces(KNOWN_ENCODINGS, encoding, tolerance=0.4)
            face_distances = face_recognition.face_distance(KNOWN_ENCODINGS, encoding)

            if not any(matches):
                continue

            best_idx = int(np.argmin(face_distances))
            name = KNOWN_NAMES[best_idx]
            roll = KNOWN_ROLLS[best_idx]
            conf = float(1 - face_distances[best_idx])

            now_ts = time.time()
            if roll in last_marked and (now_ts - last_marked[roll]) < COOLDOWN_SECONDS:
                continue

            last_marked[roll] = now_ts

            now = datetime.now()
            db.insert_attendance(
                roll_no=roll,
                name=name,
                day=now.date().isoformat(),
                ts=now.strftime("%H:%M:%S"),
                event=event,
                confidence=conf,
            )

            if on_marked:
                on_marked({"name": name, "roll": roll, "confidence": conf, "event": event})

    cam.release()