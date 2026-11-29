import socket
import sys
import threading
import time

import cv2
import numpy as np
from tensorflow.keras.applications.resnet50 import preprocess_input
from tensorflow.keras.models import load_model

# --- CONFIGURATION ---
MODEL_PATH = "arecanut_resnet_fine_tuned.h5"
HOST = "127.0.0.1"
PORT = 65432
TARGET_SIZE = (224, 224)
CLASS_LABELS = ["Grade A", "Grade B", "Reject"]

# --- TIMING ---
BINARY_THRESHOLD = 100
MIN_AREA = 5000
BORDER_MARGIN = 5
IDLE_TIMEOUT = 30
CAMERA_SETTLE_SECONDS = 0.2
RESULT_DISPLAY_MS = 1500
PLATE_CLEAR_SECONDS = 0.35


class LatestFrameCamera:
    """Continuously drain the camera so callers always get its newest frame."""

    def __init__(self, capture):
        self.capture = capture
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.frame = None
        self.sequence = 0
        self.error = None
        self.thread = threading.Thread(target=self._read_frames, daemon=True)
        self.thread.start()

    def _read_frames(self):
        try:
            while not self.stop_event.is_set():
                ok, frame = self.capture.read()
                if not ok:
                    raise RuntimeError("Camera stopped returning frames")
                with self.lock:
                    self.frame = frame
                    self.sequence += 1
        except Exception as error:
            with self.lock:
                self.error = error

    def latest(self):
        with self.lock:
            if self.error is not None:
                raise RuntimeError(f"Camera capture failed: {self.error}") from self.error
            if self.frame is None:
                return None, self.sequence
            return self.frame.copy(), self.sequence

    def close(self):
        self.stop_event.set()
        self.capture.release()
        self.thread.join(timeout=2)


print("⏳ Connecting to Motor Service...")
try:
    sock = socket.create_connection((HOST, PORT), timeout=5)
    sock.settimeout(10)
    motor_stream = sock.makefile("rwb", buffering=0)
    print("✅ Connected to Motor Hardware")
except OSError as error:
    print(f"❌ Error connecting to motor service: {error}")
    sys.exit(1)


def send_cmd(command):
    motor_stream.write(f"{command}\n".encode("utf-8"))
    response = motor_stream.readline()
    if not response:
        raise ConnectionError("Motor service disconnected without responding")
    response_text = response.decode("utf-8").strip()
    if response_text != "OK":
        raise RuntimeError(f"Motor service rejected {command}: {response_text}")


print("⏳ Loading Model...")
model = load_model(MODEL_PATH)
if model.output_shape[-1] != len(CLASS_LABELS):
    raise ValueError(
        f"Model has {model.output_shape[-1]} outputs but "
        f"{len(CLASS_LABELS)} class labels are configured"
    )
print(f"✅ Model Loaded ({len(CLASS_LABELS)} classifications)")


def prepare_image(crop):
    img = cv2.resize(crop, TARGET_SIZE)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = cv2.medianBlur(img, 3)
    img = np.expand_dims(img, axis=0).astype(np.float32)
    return preprocess_input(img)


def check_full_plate(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blurred, BINARY_THRESHOLD, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(
        thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    if not contours:
        return False, None
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < MIN_AREA:
        return False, None

    x, y, width, height = cv2.boundingRect(contour)
    image_height, image_width = frame.shape[:2]
    if (
        x <= BORDER_MARGIN
        or y <= BORDER_MARGIN
        or x + width >= image_width - BORDER_MARGIN
        or y + height >= image_height - BORDER_MARGIN
    ):
        return False, None

    crop = frame[y : y + height, x : x + width].copy()
    cv2.rectangle(frame, (x, y), (x + width, y + height), (0, 255, 0), 2)
    cv2.putText(
        frame,
        "FULL PLATE",
        (x, y - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 255, 0),
        2,
    )
    return True, crop


def find_working_camera():
    for index in range(5):
        capture = cv2.VideoCapture(index)
        if capture.isOpened():
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            ok, _ = capture.read()
            if ok:
                return capture
        capture.release()
    return None


def classify(plate_crop):
    predictions = model(prepare_image(plate_crop), training=False).numpy()[0]
    if predictions.size != len(CLASS_LABELS):
        raise ValueError(
            f"Model returned {predictions.size} scores; "
            f"expected {len(CLASS_LABELS)}"
        )
    index = int(np.argmax(predictions))
    return CLASS_LABELS[index], float(predictions[index] * 100)


def main():
    capture = find_working_camera()
    if capture is None:
        raise RuntimeError("No working camera found")
    camera = LatestFrameCamera(capture)

    print("🚀 System Started")
    try:
        startup_deadline = time.time() + 5
        frame, _ = camera.latest()
        while frame is None and time.time() < startup_deadline:
            time.sleep(0.01)
            frame, _ = camera.latest()
        if frame is None:
            raise RuntimeError("Camera did not provide an initial frame")

        send_cmd("START")
        last_plate_time = time.time()
        last_sequence = -1
        armed = True
        clear_since = None

        while True:
            frame, sequence = camera.latest()
            if frame is None or sequence == last_sequence:
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
                time.sleep(0.005)
                continue
            last_sequence = sequence

            if time.time() - last_plate_time > IDLE_TIMEOUT:
                print("🛑 Idle timeout - stopping conveyor")
                break

            is_ready, plate_crop = check_full_plate(frame.copy())
            if not armed:
                if is_ready:
                    clear_since = None
                else:
                    if clear_since is None:
                        clear_since = time.time()
                    elif time.time() - clear_since >= PLATE_CLEAR_SECONDS:
                        armed = True
                        clear_since = None
                        print("🔄 Camera clear - ready for next plate")

            if is_ready and armed:
                last_plate_time = time.time()
                armed = False
                clear_since = None

                print("📸 Plate detected - stopping conveyor for grading")
                send_cmd("STOP")
                time.sleep(CAMERA_SETTLE_SECONDS)

                stopped_frame, _ = camera.latest()
                stationary_ready, stationary_crop = check_full_plate(
                    stopped_frame.copy()
                )
                if stationary_ready:
                    plate_crop = stationary_crop
                    display_frame = stopped_frame.copy()
                else:
                    print(
                        "⚠️ Plate was not reacquired after stopping; "
                        "using the detection frame"
                    )
                    display_frame = frame.copy()

                label, confidence = classify(plate_crop)
                result = f"{label} ({confidence:.1f}%)"
                print(f"✅ Result: {result}")

                result_color = (
                    (0, 255, 0) if label in ("Grade A", "Grade B") else (0, 0, 255)
                )
                cv2.putText(
                    display_frame,
                    result,
                    (20, 50),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    result_color,
                    3,
                )
                cv2.imshow("Grading System", display_frame)
                if cv2.waitKey(RESULT_DISPLAY_MS) & 0xFF == ord("q"):
                    break

                send_cmd("START")
                print("▶️ Conveyor resumed")
                continue

            cv2.imshow("Grading System", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        camera.close()
        try:
            send_cmd("STOP")
            send_cmd("EXIT")
        except (ConnectionError, OSError, RuntimeError) as error:
            print(f"❌ Could not complete motor shutdown: {error}")
        motor_stream.close()
        sock.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
