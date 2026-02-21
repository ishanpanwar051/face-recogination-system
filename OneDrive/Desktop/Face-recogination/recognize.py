"""
Face recognition attendance (manual / subject-wise).
Uses face_recognition encodings (NOT LBPH).
"""

import cv2
import pickle
import time
from datetime import datetime

import face_recognition
import numpy as np

from utils import project_path
from database import Database

# ================= Setup =================
ENCODINGS_FILE = project_path("Encodings", "encodings.pkl")
db = Database()


def recognize_and_mark(subject: str, camera_index=0, duration=20):
    """
    Run face recognition for given duration (seconds)
    and mark attendance for a subject.
    """

    if not ENCINGS_FILE.exists():
        print("[ERROR] No trained encodings found")
        return

    with open(ENCODINGS_FILE, "rb") as f:
        encodings, names, enrolls = pickle.load(f)

    if not encodings:
        print("[ERROR] Empty encodings")
        return

    cam = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cam.isOpened():
        print("[ERROR] Camera not accessible")
        return

    cam.set(3, 640)
    cam.set(4, 480)

    present = {}
    start_time = time.time()

    print("[INFO] Attendance started for subject:", subject)

    while time.time() - start_time < duration:
        ret, frame = cam.read()
        if not ret:
            continue

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        small = cv2.resize(rgb, (0, 0), fx=0.25, fy=0.25)

        locations = face_recognition.face_locations(small)
        encs = face_recognition.face_encodings(small, locations)

        locations = [(t*4, r*4, b*4, l*4) for t, r, b, l in locations]

        for enc, (t, r, b, l) in zip(encs, locations):
            matches = face_recognition.compare_faces(encodings, enc, tolerance=0.5)
            if True in matches:
                idx = np.argmin(face_recognition.face_distance(encodings, enc))
                enroll = enrolls[idx]
                name = names[idx]

                if enroll not in present:
                    present[enroll] = name
                    db.mark_attendance(enroll, name, "Present", subject)

                cv2.rectangle(frame, (l, t), (r, b), (0, 255, 0), 2)
                cv2.putText(frame, name, (l, t - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            else:
                cv2.rectangle(frame, (l, t), (r, b), (0, 0, 255), 2)
                cv2.putText(frame, "Unknown", (l, t - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        cv2.imshow("Subject Attendance", frame)
        if cv2.waitKey(1) & 0xFF == 27:  # ESC
            break

    cam.release()
    cv2.destroyAllWindows()

    print(f"[INFO] Attendance completed ({len(present)} students)")
