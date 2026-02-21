import os
import pickle
import face_recognition
from utils import ensure_folder, project_path

ENCODINGS_FILE = project_path("Encodings", "encodings.pkl")


def train_model():
    ensure_folder("Encodings")

    encodings = []
    names = []
    enrolls = []

    for file in os.listdir("TrainingImage"):
        if not file.lower().endswith((".jpg", ".png", ".jpeg")):
            continue

        path = project_path("TrainingImage", file)

        try:
            image = face_recognition.load_image_file(path)
            face_encs = face_recognition.face_encodings(image)

            if not face_encs:
                continue

            base = os.path.splitext(file)[0]
            name, enroll, _ = base.rsplit("_", 2)

            encodings.append(face_encs[0])
            names.append(name)
            enrolls.append(enroll)

        except Exception as e:
            print("[WARN]", e)

    with open(ENCODINGS_FILE, "wb") as f:
        pickle.dump((encodings, names, enrolls), f)

    print("[INFO] Training completed successfully")
