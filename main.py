import cv2
import mediapipe as mp
import face_recognition
import os
import time
import requests
import serial
import datetime
import numpy as np
import csv

# ================= CONFIGURATION =================
LOG_FILE = "access_log.csv"

# ================= CONFIGURATION =================
TELEGRAM_TOKEN = "7552457466:AAF264qr0qn2AmeAp7Qctg9scczGruLl38w"
TELEGRAM_CHAT_ID = "1725888326"
ARDUINO_PORT = "COM12"  # <--- CHANGED TO COM12
KNOWN_FACES_DIR = "known_people"
# =================================================
AUTO_RELOCK_SECONDS = 10
ABSENCE_RELOCK_SECONDS = 3
BLINK_TIMEOUT = 5.0
DEPTH_THRESHOLD = 0.035

# For testing, keep these low
ALERT_COOLDOWN = 5
INTRUDER_SIGHTING_LIMIT = 3
# =================================================


# ================= TELEGRAM TEST =================
def test_telegram():
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

        response = requests.post(
            url,
            data={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": "✅ Smart Lock Telegram Test Successful"
            },
            timeout=10
        )

        print("TEST STATUS:", response.status_code)
        print("TEST RESPONSE:", response.text)

    except Exception as e:
        print("TELEGRAM TEST ERROR:", e)
# =================================================


# ================= TELEGRAM ALERT =================
def send_telegram_alert(frame, reason):
    print(f"TELEGRAM ALERT STARTED FOR: {reason}")

    try:
        img_name = "intruder_capture.jpg"

        success = cv2.imwrite(
            img_name,
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), 100]
        )

        if not success:
            print("ERROR: Image not saved.")
            return

        current_time = datetime.datetime.now().strftime("%H:%M:%S")

        msg = f"""⚠️ SECURITY ALERT

Reason: {reason}

Time: {current_time}

Smart Lock System Detected Unauthorized Activity.
"""

        message_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

        message_response = requests.post(
            message_url,
            data={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": msg
            },
            timeout=10
        )

        print("MESSAGE STATUS:", message_response.status_code)
        print("MESSAGE RESPONSE:", message_response.text)

        photo_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"

        with open(img_name, "rb") as photo:
            photo_response = requests.post(
                photo_url,
                data={
                    "chat_id": TELEGRAM_CHAT_ID
                },
                files={
                    "photo": photo
                },
                timeout=15
            )

        print("PHOTO STATUS:", photo_response.status_code)
        print("PHOTO RESPONSE:", photo_response.text)

        if message_response.status_code == 200 and photo_response.status_code == 200:
            print("✅ TELEGRAM ALERT SENT SUCCESSFULLY")
        else:
            print("❌ TELEGRAM FAILED")

    except Exception as e:
        print("TELEGRAM ERROR:", e)
# =================================================


# ================= DATABASE & LOGS =================
known_encodings = []
known_names = []

if not os.path.exists(KNOWN_FACES_DIR):
    os.makedirs(KNOWN_FACES_DIR)

if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, mode="w", newline="") as f:
        csv.writer(f).writerow(["Name", "Date", "Time", "Event"])

print("System: Loading Authorized Faces...")

for file in os.listdir(KNOWN_FACES_DIR):
    if file.lower().endswith((".jpg", ".png", ".jpeg")):
        img_path = os.path.join(KNOWN_FACES_DIR, file)
        img = face_recognition.load_image_file(img_path)

        encodings = face_recognition.face_encodings(img)

        if len(encodings) > 0:
            known_encodings.append(encodings[0])
            known_names.append(os.path.splitext(file)[0])
        else:
            print(f"Warning: No face found in {file}")

print(f"System: Authorized users: {known_names}")
# ====================================================


# ================= HARDWARE =================
try:
    arduino = serial.Serial(ARDUINO_PORT, 9600, timeout=1)
    time.sleep(2)
    print("System: Arduino Connected.")
except Exception as e:
    arduino = None
    print("Warning: Running without Arduino Hardware.")
    print("Arduino Error:", e)
# ============================================


# ================= MODELS =================
mp_face_mesh = mp.solutions.face_mesh
mp_mesh = mp_face_mesh.FaceMesh(
    refine_landmarks=True,
    max_num_faces=1
)

cap = cv2.VideoCapture(0)
# ==========================================


# Run Telegram test once before main system starts
test_telegram()


# ================= VARIABLES =================
blink_count = 0
last_blink = 0
first_blink = 0

last_alert_time = 0
unlock_time = 0
last_seen_owner = 0

intruder_counter = 0

lock_status = "LOCKED"
cur_user = "UNKNOWN"
is_alive = False
# =============================================


print("\n--- System Online. Surveillance starting... ---")


while True:
    ret, frame = cap.read()

    if not ret:
        print("Camera Error: Frame not received.")
        break

    now = time.time()

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    # ================= PHASE A: FACE RECOGNITION =================
    small_rgb = cv2.resize(rgb, (0, 0), fx=0.25, fy=0.25)

    face_locs = face_recognition.face_locations(small_rgb)
    face_encs = face_recognition.face_encodings(small_rgb, face_locs)

    face_found_this_frame = len(face_encs) > 0
    cur_user = "UNKNOWN"

    for face_enc in face_encs:
        if len(known_encodings) > 0:
            matches = face_recognition.compare_faces(
                known_encodings,
                face_enc,
                tolerance=0.5
            )

            face_distances = face_recognition.face_distance(
                known_encodings,
                face_enc
            )

            if True in matches:
                best_match_index = np.argmin(face_distances)
                cur_user = known_names[best_match_index]
                last_seen_owner = now
    # =============================================================


    # ================= PHASE B: LIVENESS DETECTION =================
    results = mp_mesh.process(rgb)

    if results.multi_face_landmarks:
        mesh = results.multi_face_landmarks[0].landmark

        face_depth = abs(mesh[1].z - mesh[234].z)
        is_alive = face_depth > DEPTH_THRESHOLD

        if "UNLOCKED" not in lock_status and is_alive:
            eye_ratio = mesh[145].y - mesh[159].y

            if eye_ratio < 0.010:
                if now - last_blink > 0.8:
                    if blink_count == 0:
                        first_blink = now

                    blink_count += 1
                    last_blink = now

        elif not is_alive and "UNLOCKED" not in lock_status:
            blink_count = 0

    else:
        is_alive = False
    # ===============================================================


    # ================= PHASE C: OWNER / INTRUDER LOGIC =================
    if face_found_this_frame:

        if cur_user != "UNKNOWN":
            intruder_counter = 0

            if is_alive and blink_count >= 2:

                if lock_status == "LOCKED":
                    with open(LOG_FILE, mode="a", newline="") as f:
                        csv.writer(f).writerow([
                            cur_user,
                            datetime.datetime.now().strftime("%Y-%m-%d"),
                            datetime.datetime.now().strftime("%H:%M:%S"),
                            "Entry"
                        ])

                lock_status = f"UNLOCKED: {cur_user}"
                unlock_time = now
                blink_count = 0

                if arduino:
                    arduino.write(b"1")

        else:
            intruder_counter += 1
            print("Intruder Counter:", intruder_counter)

            if intruder_counter >= INTRUDER_SIGHTING_LIMIT:

                if (now - last_alert_time) > ALERT_COOLDOWN:
                    reason = "UNKNOWN PERSON" if is_alive else "PHOTO SPOOF ATTEMPT"

                    lock_status = "REPORTING TO OWNER..."

                    send_telegram_alert(frame, reason)

                    last_alert_time = now

                intruder_counter = 0
                blink_count = 0
                lock_status = "ACCESS DENIED"

    else:
        intruder_counter = 0
    # ==================================================================


    # ================= BLINK TIMEOUT =================
    if blink_count > 0 and (now - first_blink > BLINK_TIMEOUT):
        blink_count = 0
    # =================================================


    # ================= AUTO RELOCK =================
    if "UNLOCKED" in lock_status:
        time_since_seen = now - last_seen_owner
        time_since_unlock = now - unlock_time

        if time_since_seen > ABSENCE_RELOCK_SECONDS or time_since_unlock > AUTO_RELOCK_SECONDS:
            lock_status = "LOCKED"

            if arduino:
                arduino.write(b"0")

            print("System: Auto Relocked.")
    # ===============================================


    # ================= UI RENDERING =================
    main_color = (0, 255, 0) if "UNLOCKED" in lock_status else (0, 0, 255)

    cv2.rectangle(frame, (0, 0), (640, 50), main_color, -1)

    cv2.putText(
        frame,
        lock_status,
        (100, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        f"Identity: {cur_user} | Blinks: {blink_count}/2",
        (10, 85),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 0),
        2
    )

    liveness_label = "REAL HUMAN" if is_alive else "PHOTO/2D"
    liveness_color = (0, 255, 0) if is_alive else (0, 0, 255)

    cv2.putText(
        frame,
        liveness_label,
        (430, 85),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        liveness_color,
        2
    )

    cv2.imshow("Smart Lock Surveillance Console", frame)
    # ================================================


    if cv2.waitKey(1) & 0xFF == ord("q"):
        break


cap.release()
cv2.destroyAllWindows()