# ================= FIXED TELEGRAM ALERT =================
def send_telegram_alert(frame, reason):

    print(f"TELEGRAM ALERT STARTED FOR: {reason}")

    try:
        img_name = "intruder_capture.jpg"

        # Save image first
        success = cv2.imwrite(
            img_name,
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), 100]
        )

        if not success:
            print("ERROR: Image not saved.")
            return

        current_time = datetime.datetime.now().strftime('%H:%M:%S')

        msg = f"""
⚠️ SECURITY ALERT

Reason: {reason}

Time: {current_time}

Smart Lock System Detected Unauthorized Activity.
"""

        # SEND MESSAGE
        message_url = "https://api.telegram.org/bot7552457466:AAF264qr0qn2AmeAp7Qctg9scczGruLl38w/sendMessage"

        message_response = requests.post(
            message_url,
            data={
                "chat_id": "1725888326",
                "text": msg
            },
            timeout=10
        )

        print("MESSAGE STATUS:", message_response.status_code)
        print("MESSAGE RESPONSE:", message_response.text)

        # SEND PHOTO
        photo_url = "https://api.telegram.org/bot7552457466:AAF264qr0qn2AmeAp7Qctg9scczGruLl38w/sendPhoto"

        with open(img_name, "rb") as photo:

            photo_response = requests.post(
                photo_url,
                data={
                    "chat_id": "1725888326"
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