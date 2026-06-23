import cv2
import threading
import time
import logging

class Camera:
    """
    A thread-safe webcam frame reader that captures frames in a background thread.
    This prevents lag caused by internal OpenCV frame buffering and ensures
    frames are always fetched as fast as possible.
    """
    def __init__(self, camera_index=0, width=640, height=480, verbose=False):
        self.index = camera_index
        self.width = width
        self.height = height
        self.verbose = verbose
        
        self.logger = logging.getLogger("Camera")
        if verbose:
            self.logger.setLevel(logging.DEBUG)
        else:
            self.logger.setLevel(logging.INFO)

        self.cap = None
        self.frame = None
        self.grabbed = False
        
        self.lock = threading.Lock()
        self.running = False
        self.thread = None

    def start(self):
        """
        Initializes the VideoCapture and starts the background thread.
        """
        if self.running:
            self.logger.warning("Camera is already running.")
            return self

        self.logger.info(f"Opening camera index {self.index}...")
        import sys
        if sys.platform.startswith("win"):
            self.cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        else:
            self.cap = cv2.VideoCapture(self.index)
        
        # Configure frame size
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        if not self.cap.isOpened():
            self.logger.error(f"Failed to open video source at index {self.index}")
            raise IOError(f"Could not open webcam with index {self.index}.")

        # Retrieve a first dummy frame to establish baseline size and check success
        self.grabbed, self.frame = self.cap.read()
        if not self.grabbed:
            self.logger.warning("Initial frame grab failed. Camera may still be warming up.")

        self.running = True
        self.thread = threading.Thread(target=self._update_loop, name="CameraCaptureThread")
        self.thread.daemon = True
        self.thread.start()
        
        self.logger.info(f"Camera capture thread started successfully.")
        return self

    def _update_loop(self):
        """
        Target loop for the background thread. Continuously reads frames.
        """
        while self.running:
            if self.cap is None or not self.cap.isOpened():
                self.running = False
                break

            grabbed, frame = self.cap.read()
            if not grabbed:
                time.sleep(0.01)
                continue

            with self.lock:
                self.grabbed = grabbed
                self.frame = frame

            # Yield CPU execution slice
            time.sleep(0.005)

    def read(self):
        """
        Thread-safe method to read the latest frame.
        Returns:
            (grabbed, frame): A boolean indicating if a frame was successfully read,
            and the frame data itself as a NumPy array (or None).
        """
        with self.lock:
            # We copy the frame to avoid mutation conflict during visualization/processing
            frame_copy = self.frame.copy() if self.frame is not None else None
            return self.grabbed, frame_copy

    def stop(self):
        """
        Signals the update thread to stop and releases hardware resources.
        """
        self.logger.info("Stopping camera capture thread...")
        self.running = False
        
        if self.thread is not None:
            self.thread.join(timeout=2.0)
            self.thread = None

        if self.cap is not None:
            self.cap.release()
            self.cap = None
            
        self.logger.info("Camera successfully stopped and released.")
