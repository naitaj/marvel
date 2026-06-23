# Gesture Control Application

A production-grade Python application that processes real-time webcam video feed, classifies hand gestures using MediaPipe, and executes system-level keyboard shortcuts and macros using PyAutoGUI.

---

## Architecture Overview

The system is highly modularized into distinct, single-responsibility components:

```mermaid
graph TD
    A[Webcam] -->|RGB frames| B(Camera: Thread-safe Reader)
    B -->|Latest frame copy| C(Main Loop Orchestrator)
    D[shortcuts_config.yaml] -->|Loads / Validates| E(ConfigManager)
    E -->|Gesture configuration list| C
    C -->|RGB frame| F(GestureEngine: MediaPipe)
    F -->|Classified Gesture / State| C
    C -->|Execute Gesture| G(MacroExecutor)
    G -->|Enforces Cooldown| H{Cooldown Elapsed?}
    H -->|Yes| I[PyAutoGUI: keyboard shortcuts simulation]
    H -->|No| J[Ignore / Log Pacing]
    C -->|Draw HUD / Landmarks| K[OpenCV GUI Window]
```

- **`camera.py`**: A thread-safe, non-blocking webcam frame reader that captures frames continuously in a background thread using Python's `threading` and stores the latest copy to minimize processing and display latency.
- **`config_manager.py`**: Loads, validates, and standardizes gesture mappings and cooldown definitions from a YAML file. If the file is missing, it automatically generates a default set of mappings.
- **`gesture_engine.py`**: Integrates MediaPipe Hands to process RGB images. Computes a scale-invariant `HandState` representation (determining finger extension/pinch states) and evaluates heuristics to classify gestures.
- **`macro_executor.py`**: Resolves key strokes, performs timestamp comparison to enforce cooldown pacing, and triggers OS-level keyboard events using `pyautogui.press` (for single keys) or `pyautogui.hotkey` (for key combinations).
- **`main.py`**: The central orchestrator that parses command-line arguments, starts the camera, coordinates the frame processing loop, updates the HUD (FPS counter, gesture name, hand overlay), and handles clean window/signal terminations.

---

## Installation

### Prerequisites
- Python 3.8 to 3.12 (3.11 recommended)
- A connected webcam

### Setup Steps
1. Navigate to the project directory:
   ```powershell
   cd "c:\dhoom machale"
   ```

2. Create a virtual environment using `uv` (recommended) or `python -m venv`:
   ```powershell
   # Using uv (fastest)
   C:\Users\naila\.local\bin\uv.exe venv
   .venv\Scripts\activate
   
   # Or using standard venv
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. Install the required dependencies:
   ```powershell
   # Using uv (fastest)
   C:\Users\naila\.local\bin\uv.exe pip install -r requirements.txt
   
   # Or using standard pip
   pip install -r requirements.txt
   ```

---

## Configuration

Gesture shortcut maps are defined in [shortcuts_config.yaml](file:///c:/dhoom%20machale/config/shortcuts_config.yaml). The application will automatically create this file with standard default bindings if it does not exist when starting up.

### Default Gesture Mappings

| Gesture Name | Physical Action | Default Key Mapping | Default Cooldown | Description |
| :--- | :--- | :--- | :--- | :--- |
| `victory` | Index + Middle fingers up; ring, pinky, thumb down | `Alt + Tab` | `1.0s` | Switch active applications |
| `ok_pinch` | Thumb + Index tip pinched; middle, ring, pinky up | `playpause` | `1.5s` | Play or pause background media |
| `open_palm` | All 5 fingers extended | `Win + D` | `1.5s` | Minimize all windows / show Desktop |
| `call_me` | Thumb + Pinky up; index, middle, ring down | `volumeup` | `0.2s` | Turn up system audio volume |
| `point` | Index up; middle, ring, pinky, thumb down | `Win + Shift + S` | `2.0s` | Trigger Windows Snapping Tool |
| `fist` | All fingers folded into the palm | `volumemute` | `1.5s` | Mute / unmute audio |

---

## Running the Application

To launch the gesture control loop with default settings, run the following command from your activated terminal:

```powershell
python main.py
```

### Command-line Arguments

You can pass command line flags to customize behavior:

```powershell
python main.py [flags]
```

- `--config <path>`: Specifies a custom path to the configuration YAML file (default: `config/shortcuts_config.yaml`).
- `--camera <index>`: Selects the camera device index (default: `0`). If you have multiple webcams, you can change this to `1`, `2`, etc.
- `--no-preview`: Disables the GUI window popup. Useful for running in headless or low-resource environments.
- `--verbose`: Emits diagnostic log messages, including raw finger coordinates and landmark details, which helps with troubleshooting gesture triggers.

### Control and Shutdown
If the preview screen is active, you can terminate the application by:
- Pressing `q` or `ESC` on your keyboard while the window is focused.
- Closing the preview window GUI via the `X` button.
- Pressing `Ctrl+C` in your terminal shell.

The background capture thread and MediaPipe hands session will shut down cleanly in all cases.

---

## Gesture Classification Heuristics

All gesture matching is implemented using scale-invariant heuristics to ensure robust detection regardless of hand distance from the camera:

- **Non-Thumb Fingers**: Deemed "extended" (up) if the Y-coordinate of the finger tip is less than the Y-coordinate of the PIP (Proximal Interphalangeal) joint.
- **Thumb**: Deemed "extended" (up) by comparing the Euclidean distance from the thumb tip to the index finger MCP joint against the distance from the thumb IP joint to the index finger MCP joint. If the tip is farther, it is classified as extended.
- **Pinch**: Detected if the 2D Euclidean distance between the thumb tip and index tip falls below `0.07`.
