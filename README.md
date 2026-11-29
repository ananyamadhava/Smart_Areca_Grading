# Smart Arecanut Grading and Sorting System

An automated arecanut grading system that detects plates moving on a conveyor, stops the conveyor, classifies each plate with a fine-tuned ResNet50 model, and reports the result through a desktop dashboard.

The project is split into two processes:

- **Grading process** (`grading_logic.py`) handles camera capture, plate detection, TensorFlow inference, the OpenCV preview window, and motor commands.
- **Motor service** (`motor_service.py`) controls the Raspberry Pi GPIO and conveyor motor over a local TCP socket.
- **Dashboard** (`dashboard.py`) starts the grading process and displays live Grade A, Grade B, and Reject totals.

## How It Works

1. The motor service starts the conveyor.
2. The grading process searches for an available camera and waits for a plate to enter the frame.
3. A full plate is detected using grayscale thresholding and contour area.
4. The conveyor stops while the plate is classified by `arecanut_resnet_fine_tuned.h5`.
5. The result is shown in the OpenCV window and the dashboard.
6. The conveyor resumes after the plate leaves the camera view.
7. The process stops the motor automatically on shutdown or after 30 seconds of inactivity.

## Classification Output

| Label | Meaning |
|---|---|
| `Grade A` | Accepted first-grade plate |
| `Grade B` | Accepted lower-grade plate |
| `Reject` | Plate that did not meet the accepted classes |

The model returns a confidence percentage for each classification.

## Project Files

| File | Purpose |
|---|---|
| `grading_logic.py` | Camera, plate detection, model inference, and motor communication |
| `motor_service.py` | Raspberry Pi conveyor motor service |
| `dashboard.py` | Tkinter desktop monitoring dashboard |
| `run_system.sh` | Raspberry Pi startup and shutdown script |
| `arecanut_resnet_fine_tuned.h5` | Fine-tuned ResNet50 Keras model |
| `smart_arecanut_leaf_plate_system_mannual.docx` | Original project manual |

## Hardware Requirements

- Raspberry Pi
- USB or CSI camera
- Conveyor with a DC motor and compatible motor driver
- 5 V DC logic-compatible GPIO motor driver or relay/H-bridge
- Stable power supply for the Raspberry Pi and motor
- Adevelop`GPIO 17` and `GPIO 27` for motor PWM control

The motor service uses:

| Pin | GPIO pin constant | Direction |
|---|---|---|
| PWM | `GPIO 17` | Conveyor right PWM |
| PWM | `GPIO 27` | Conveyor left PWM |

The motor pins are configurable near the top of `motor_service.py`. Verify the wiring against the motor driver's documentation before powering the system.

## Software Requirements

- Python 3.9 or later
- TensorFlow/Keras
- OpenCV
- NumPy
- Tkinter
- `gpiozero` (required on the Raspberry Pi motor host)

Example installation in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install tensorflow opencv-python numpy gpiozero
```

If Tkinter is not installed on Linux:

```bash
sudo apt install python3-tk
```

The motor service should be run on the Raspberry Pi because it accesses GPIO hardware.

## Raspberry Pi Setup

Update the project paths at the top of `run_system.sh`:

```bash
PROJECT_DIR="/absolute/path/to/this/project"
VENV_PATH="/absolute/path/to/your/virtual/environment"
```

Make the script executable and run it:

```bash
chmod +x run_system.sh
./run_system.sh
```

The script starts `motor_service.py` with `sudo`, waits for the socket service to become ready, activates the Python environment, and starts `grading_logic.py`.

The two processes communicate through:

```text
Host: 127.0.0.1
Port: 65432
```

## Running the Dashboard

On a computer or Raspberry Pi with a graphical desktop, run:

```bash
python dashboard.py
```

The dashboard automatically launches `grading_logic.py` from the project directory. Closing the dashboard terminates the grading process.

## Running Services Manually

Start the motor service first:

```bash
sudo python3 motor_service.py
```

Then, in another terminal, start grading:

```bash
python3 grading_logic.py
```

Alternatively, start the dashboard:

```bash
python3 dashboard.py
```

## Controls

- Press `q` in the **Grading System** OpenCV window to stop grading.
- Use `Ctrl+C` to stop a terminal process.
- Closing the dashboard sends a termination signal to the grading process.

## Configuration

The main image and timing values are defined in `grading_logic.py`:

| Setting | Default | Purpose |
|---|---|---|
| `TARGET_SIZE` | `(224, 224)` | ResNet50 input size |
| `BINARY_THRESHOLD` | `100` | Plate/background threshold |
| `MIN_AREA` | `5000` | Minimum plate contour area |
| `IDLE_TIMEOUT` | `30` seconds | Inactivity shutdown timer |
| `RESULT_DISPLAY_MS` | `1500` ms | Time a result remains on screen |
| `PLATE_CLEAR_SECONDS` | `0.35` seconds | Delay before accepting another plate |

The conveyor speed is defined as `CONVEYOR_SPEED = 0.5` in `motor_service.py`.

Adjust these values only after calibrating the camera, lighting, conveyor speed, and plate size.

## Troubleshooting

### No working camera found

- Confirm the camera is connected and not already used by another application.
- Test it at camera indices `0`–`4`; the application checks these automatically.
- Ensure USB permissions and camera drivers are available on the Raspberry Pi.

### Motor service connection error

- Start `motor_service.py` before `grading_logic.py`.
- Confirm port `65432` is available and no old service instance is still running.
- Verify that `127.0.0.1` is the correct host for the two local processes.

### Hardware error on startup

- Run the motor service on Raspberry Pi hardware with GPIO access.
- Confirm `gpiozero` and the required GPIO libraries are installed.
- Double-check GPIO 17 and GPIO 27 wiring and motor-driver voltage compatibility.

### Model output shape error

The model must produce exactly three outputs in this order:

```text
Grade A, Grade B, Reject
```

Keeping the model and class order aligned is important for correct grading.

## Safety

- Always stop the motor and disconnect power before changing motor wiring.
- Add a physical emergency stop for the conveyor.
- Keep hands, cables, and loose clothing away from moving parts.
- Start with a low conveyor speed and test repeatedly before continuous operation.

## License

No license file is currently included. Add a license before distributing or publishing the project.
