import cv2
import os
import time
import pickle
import threading
import queue
import face_recognition
import numpy as np

from database import Database
from utils import ensure_folder

# ================= SETUP =================
ensure_folder("Encodings")
ENCODINGS_FILE = "Encodings/encodings.pkl"

db = Database()

# ================= CAMERA LIST =================
def get_available_cameras():
    return [0]  # stable, avoid OpenCV spam

# ================= ENCODINGS =================
def save_encodings(encodings, enrollments, names):
    data = {
        "encodings": encodings,
        "enrollments": enrollments,
        "names": names,
    }
    with open(ENCODINGS_FILE, "wb") as f:
        pickle.dump(data, f)

def load_encodings():
    if not os.path.exists(ENCODINGS_FILE):
        return [], [], []
    with open(ENCODINGS_FILE, "rb") as f:
        data = pickle.load(f)
    if isinstance(data, tuple):  # backward support
        return data
    return (
        data.get("encodings", []),
        data.get("enrollments", []),
        data.get("names", []),
    )

# ================= REGISTER FACE =================
def register_face(frame, face_location, enrollment, name):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    encoding = face_recognition.face_encodings(rgb, [face_location])[0]

    encs, enrolls, names = load_encodings()
    encs.append(encoding)
    enrolls.append(enrollment)
    names.append(name)

    save_encodings(encs, enrolls, names)
    db.add_student(enrollment, name)

# ================= THREAD START =================
def start_attendance_threaded(stop_event: threading.Event,
                              to_gui: queue.Queue,
                              from_gui: queue.Queue,
                              camera_index=0):
    t = threading.Thread(
        target=_attendance_loop,
        args=(stop_event, to_gui, from_gui, camera_index),
        daemon=True,
    )
    t.start()
    return t

# ================= MAIN LOOP =================
def _attendance_loop(stop_event, to_gui, from_gui, camera_index):
    cap = cv2.VideoCapture(camera_index)

    # Force lower resolution for speed
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    known_encodings, enrollments, names = load_encodings()
    last_unknown_time = 0
    last_seen = {}  # cooldown for known faces
    cooldown = 5    # seconds
    marked_today = set()  # cache to avoid repeated DB hits

    frame_count = 0
    tracker = None
    tracking = False
    tracked_name = None
    tracked_color = (0, 255, 0)

    while not stop_event.is_set():
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1

        # If tracking is active, update tracker
        if tracking and tracker is not None:
            success, box = tracker.update(frame)
            if success:
                (x, y, w, h) = [int(v) for v in box]
                cv2.rectangle(frame, (x, y), (x+w, y+h), tracked_color, 2)
                cv2.putText(frame, tracked_name, (x, y-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, tracked_color, 2)
                cv2.imshow("Attendance", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
                continue
            else:
                tracking = False  # tracker lost → go back to detection

        # Process every 3rd frame for detection
        if frame_count % 3 != 0:
            cv2.imshow("Attendance", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
            continue

        # Resize frame for faster processing
        small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
        rgb_small = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

        locations = face_recognition.face_locations(rgb_small, model="hog")
        encodings = face_recognition.face_encodings(rgb_small, locations)

        # Scale back coordinates
        scaled_locations = [(top*4, right*4, bottom*4, left*4) for (top, right, bottom, left) in locations]

        if encodings:
            face_enc = encodings[0]
            (top, right, bottom, left) = scaled_locations[0]

            matches = face_recognition.compare_faces(known_encodings, face_enc, tolerance=0.5)
            name = "Unknown"
            color = (0, 0, 255)

            if True in matches:
                idx = matches.index(True)
                name = names[idx]
                enrollment = enrollments[idx]

                now = time.time()
                if enrollment not in marked_today and (enrollment not in last_seen or (now - last_seen[enrollment]) > cooldown):
                    success, msg = db.mark_attendance(enrollment, name)
                    to_gui.put(("marked", name, msg))
                    last_seen[enrollment] = now
                    marked_today.add(enrollment)

                color = (0, 255, 0)

                # ✅ Correct tracker creation (legacy namespace)
                tracker = cv2.legacy.TrackerCSRT_create()
                tracker.init(frame, (left, top, right-left, bottom-top))
                tracking = True
                tracked_name = name
                tracked_color = color

            else:
                now = time.time()
                if now - last_unknown_time > 3:
                    last_unknown_time = now
                    to_gui.put("request_registration")

                    try:
                        action = from_gui.get_nowait()  # non-blocking
                        if action and action[0] == "register":
                            _, enr, nm = action
                            register_face(frame, (top, right, bottom, left), enr, nm)
                            known_encodings, enrollments, names = load_encodings()
                    except queue.Empty:
                        pass

                cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
                cv2.putText(frame, name, (left, top - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        cv2.imshow("Attendance", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    to_gui.put("attendance_stopped")