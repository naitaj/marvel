import argparse
import sys
import time
import logging
import cv2
import numpy as np
from gesture_control import Camera, ConfigManager, GestureEngine, MacroExecutor


# ---------------------------------------------------------------------------
#  Camera filter effects
# ---------------------------------------------------------------------------

def apply_vhs_filter(frame):
    """
    Applies a retro VHS look with chromatic aberration, scanlines,
    color tinting, and subtle noise.
    """
    h, w = frame.shape[:2]
    result = frame.copy()

    # --- Chromatic aberration: shift R and B channels in opposite directions ---
    shift = 4
    b, g, r = cv2.split(result)
    # Shift red channel right
    r_shifted = np.zeros_like(r)
    r_shifted[:, shift:] = r[:, :-shift]
    # Shift blue channel left
    b_shifted = np.zeros_like(b)
    b_shifted[:, :-shift] = b[:, shift:]
    result = cv2.merge([b_shifted, g, r_shifted])

    # --- VHS color tint: slightly boost magenta/cyan tones ---
    result = result.astype(np.float32)
    result[:, :, 0] *= 1.1   # blue boost
    result[:, :, 2] *= 0.95  # slight red cut
    result = np.clip(result, 0, 255).astype(np.uint8)

    # --- Scanlines: semi-transparent dark horizontal lines ---
    scanline_overlay = result.copy()
    for y in range(0, h, 3):
        scanline_overlay[y, :] = (scanline_overlay[y, :].astype(np.float32) * 0.4).astype(np.uint8)
    result = cv2.addWeighted(result, 0.6, scanline_overlay, 0.4, 0)

    # --- Slight gaussian blur for analog softness ---
    result = cv2.GaussianBlur(result, (3, 3), 0)

    # --- VHS label in corner ---
    cv2.putText(
        result, "PLAY >>",
        (w - 160, 35),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2, cv2.LINE_AA
    )
    cv2.putText(
        result, "REC",
        (w - 80, h - 25),
        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2, cv2.LINE_AA
    )
    # Blinking red dot
    if int(time.time() * 2) % 2 == 0:
        cv2.circle(result, (w - 90, h - 30), 6, (0, 0, 255), -1)

    return result


def apply_dithering_filter(frame):
    """
    Applies Floyd-Steinberg dithering to the camera frame.
    Converts to grayscale, applies error-diffusion dithering to produce
    a 1-bit black/white image, then tints it for a stylized retro look.
    """
    # Convert to grayscale float for error diffusion
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h, w = gray.shape

    # Floyd-Steinberg error diffusion
    for y in range(h - 1):
        for x in range(1, w - 1):
            old_pixel = gray[y, x]
            new_pixel = 255.0 if old_pixel >= 128.0 else 0.0
            gray[y, x] = new_pixel
            error = old_pixel - new_pixel

            gray[y,     x + 1] += error * (7.0 / 16.0)
            gray[y + 1, x - 1] += error * (3.0 / 16.0)
            gray[y + 1, x    ] += error * (5.0 / 16.0)
            gray[y + 1, x + 1] += error * (1.0 / 16.0)

    # Clamp and convert back to uint8
    dithered = np.clip(gray, 0, 255).astype(np.uint8)

    # Tint: warm amber tone on white pixels, dark navy on black
    result = np.zeros_like(frame)
    white_mask = dithered > 128
    result[white_mask]  = [200, 220, 255]  # warm white (BGR)
    result[~white_mask] = [40,  20,  10]   # deep dark navy (BGR)

    # Label
    cv2.putText(
        result, "DITHER",
        (frame.shape[1] - 140, 35),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 200), 2, cv2.LINE_AA
    )

    return result


# ---------------------------------------------------------------------------
#  Main application
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Gesture Control Shortcuts Application")
    parser.add_argument(
        "--config",
        type=str,
        default="config/shortcuts_config.yaml",
        help="Path to shortcuts configuration YAML file"
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=0,
        help="Webcam device camera index"
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Disable OpenCV preview screen (headless mode)"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable diagnostic verbose logging output"
    )
    args = parser.parse_args()

    # Define Logging Settings
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    logger = logging.getLogger("GestureControlMain")

    logger.info("Initializing Gesture Control Application...")

    # 1. Parse and Validate config settings
    try:
        config_manager = ConfigManager(args.config, verbose=args.verbose)
        gesture_configs = config_manager.load_config()
    except Exception as e:
        logger.error(f"Failed to load shortcuts configuration: {e}")
        sys.exit(1)

    # 2. Setup Modules
    logger.info("Setting up PyAutoGUI Executor and MediaPipe Engine...")
    macro_executor = MacroExecutor(gesture_configs, verbose=args.verbose)
    gesture_engine = GestureEngine(verbose=args.verbose)
    camera = Camera(camera_index=args.camera, verbose=args.verbose)

    # 3. Start Camera Capture
    try:
        camera.start()
    except Exception as e:
        logger.error(f"Failed to start camera feed: {e}")
        gesture_engine.close()
        sys.exit(1)

    logger.info("Gesture Control System ready and running!")
    if not args.no_preview:
        logger.info("Press 'q' or 'ESC' on the preview window to shut down.")

    prev_frame_time = 0
    window_name = "Gesture Control Preview"

    # Set the preview window to fullscreen
    if not args.no_preview:
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)


    try:
        while True:
            # Read thread-safe frame
            grabbed, frame = camera.read()
            if not grabbed or frame is None:
                time.sleep(0.01)
                continue

            # Mirror the frame horizontally for standard user visual orientation
            frame = cv2.flip(frame, 1)

            # Analyze frame through MediaPipe hand classifier
            gesture, hand_state, hand_landmarks = gesture_engine.process_frame(frame)


            # If gesture matched, dispatch to macro executor
            if gesture:
                macro_executor.execute(gesture)

            # Apply active camera filter BEFORE drawing HUD
            active_filter = macro_executor.active_filter
            if active_filter == "vhs":
                frame = apply_vhs_filter(frame)
            elif active_filter == "dithering":
                frame = apply_dithering_filter(frame)

            # Update preview interface
            if not args.no_preview:
                # Render MediaPipe points
                if hand_landmarks is not None:
                    gesture_engine.draw_landmarks(frame, hand_landmarks)

                # Measure current frame rate
                new_frame_time = time.time()
                fps = 1.0 / (new_frame_time - prev_frame_time) if prev_frame_time > 0 else 0.0
                prev_frame_time = new_frame_time

                # Draw diagnostic stats HUD onto preview image
                # Render Frame Rate (Green text)
                cv2.putText(
                    frame,
                    f"FPS: {int(fps)}",
                    (15, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 127),
                    2,
                    cv2.LINE_AA
                )

                # Render Active gesture tracking status
                if gesture:
                    cv2.putText(
                        frame,
                        f"GESTURE: {gesture.upper()}",
                        (15, 75),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 165, 255),
                        2,
                        cv2.LINE_AA
                    )
                else:
                    cv2.putText(
                        frame,
                        "GESTURE: None",
                        (15, 75),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (192, 192, 192),
                        2,
                        cv2.LINE_AA
                    )

                # Show active filter indicator
                if active_filter:
                    cv2.putText(
                        frame,
                        f"FILTER: {active_filter.upper()}",
                        (15, 115),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (255, 100, 255),
                        2,
                        cv2.LINE_AA
                    )

                # Render control help instruction
                cv2.putText(
                    frame,
                    "ESC or 'q' to Exit",
                    (15, frame.shape[0] - 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA
                )

                # Draw to GUI window
                cv2.imshow(window_name, frame)

                # Handle GUI close event
                key = cv2.waitKey(1) & 0xFF
                if key in (ord('q'), ord('Q'), 27):  # 'q', 'Q', or ESC
                    logger.info("User requested termination via keypress.")
                    break

                # Handle window close clicking on standard cross button 'X'
                try:
                    if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                        logger.info("Preview window closed. Initiating exit...")
                        break
                except cv2.error:
                    break
            else:
                # In headless/GUI-less mode, throttle cycle slightly to limit CPU usage
                time.sleep(0.01)

    except KeyboardInterrupt:
        logger.info("Ctrl+C interrupt caught. Clean exit initiated.")
    finally:
        # Resource cleanup sequence
        logger.info("Stopping camera stream...")
        camera.stop()
        logger.info("Closing MediaPipe Hands session...")
        gesture_engine.close()
        if not args.no_preview:
            cv2.destroyAllWindows()
        logger.info("Clean shutdown completed successfully.")

if __name__ == "__main__":
    main()
