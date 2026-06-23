import os
import sys
import time
import logging
import subprocess
import threading
import webbrowser
from urllib.parse import quote
import pyautogui

# Adjust PyAutoGUI delays to make inputs fast yet reliable
pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = True

class MacroExecutor:
    """
    Executes actions mapped to gestures. Supports multiple action types:
      - "keys"       : Keyboard shortcut simulation via PyAutoGUI
      - "open"       : Open a URL or application (via webbrowser / os.startfile)
      - "shell"      : Run a shell command via subprocess
      - "gmail_send" : Open Gmail compose, wait for page load, and auto-send
      - "filter"     : Toggle a camera filter effect (read by main loop)

    Maintains timestamp-based tracking to enforce cooldown restrictions.
    """
    def __init__(self, gesture_configs, verbose=False):
        self.verbose = verbose
        self.logger = logging.getLogger("MacroExecutor")
        if verbose:
            self.logger.setLevel(logging.DEBUG)
        else:
            self.logger.setLevel(logging.INFO)

        self.mappings = {}
        self.last_executed = {}
        self.global_cooldown = 5.0  # seconds to wait after ANY gesture fires
        self.last_global_fire = 0.0

        # Active camera filter state — read by main.py to apply effects
        # None means no filter, "vhs" or "spotlight" toggles the effect
        self.active_filter = None

        for config in gesture_configs:
            name = config["name"]
            action = config.get("action", "keys")
            self.mappings[name] = {
                "action": action,
                "cooldown": config["cooldown"],
                "description": config.get("description", "")
            }

            # Store action-specific data
            if action == "keys":
                self.mappings[name]["keys"] = config["keys"]
                self.logger.info(f"Registered gesture '{name}' -> keys: {config['keys']} (cooldown={config['cooldown']}s)")
            elif action in ("open", "shell"):
                self.mappings[name]["target"] = config["target"]
                self.logger.info(f"Registered gesture '{name}' -> {action}: {config['target'][:80]} (cooldown={config['cooldown']}s)")
            elif action == "gmail_send":
                self.mappings[name]["to"] = config["to"]
                self.mappings[name]["subject"] = config.get("subject", "")
                self.mappings[name]["body"] = config.get("body", "")
                self.logger.info(f"Registered gesture '{name}' -> gmail_send to: {config['to']} (cooldown={config['cooldown']}s)")
            elif action == "filter":
                self.mappings[name]["filter"] = config["filter"]
                self.logger.info(f"Registered gesture '{name}' -> filter: {config['filter']} (cooldown={config['cooldown']}s)")
            elif action == "toggle_camera":
                self.logger.info(f"Registered gesture '{name}' -> toggle_camera (cooldown={config['cooldown']}s)")

            self.last_executed[name] = 0.0

    def execute(self, gesture_name):
        """
        Executes the action assigned to the given gesture if the cooldown has elapsed.
        Returns:
            bool: True if execution succeeded, False otherwise.
        """
        if gesture_name not in self.mappings:
            if self.verbose:
                self.logger.debug(f"No registered action for gesture '{gesture_name}'")
            return False

        current_time = time.time()

        # Global cooldown: block ALL gestures for 5s after any gesture fires
        if current_time - self.last_global_fire < self.global_cooldown:
            return False

        mapping = self.mappings[gesture_name]
        cooldown = mapping["cooldown"]
        last_time = self.last_executed[gesture_name]

        # Per-gesture cooldown check
        if current_time - last_time < cooldown:
            if self.verbose:
                self.logger.debug(f"Pacing gesture '{gesture_name}': cooldown active ({cooldown - (current_time - last_time):.2f}s remaining)")
            return False

        action = mapping["action"]
        self.logger.info(f"Executing [{action}] for gesture '{gesture_name}' ({mapping['description']})")

        try:
            if action == "keys":
                self._execute_keys(mapping["keys"])
            elif action == "open":
                self._execute_open(mapping["target"])
            elif action == "shell":
                self._execute_shell(mapping["target"])
            elif action == "gmail_send":
                self._execute_gmail_send(mapping["to"], mapping["subject"], mapping["body"])
            elif action == "filter":
                self._execute_filter(mapping["filter"])
            elif action == "toggle_camera":
                self._execute_toggle_camera()
            else:
                self.logger.error(f"Unknown action type: '{action}'")
                return False

            # Update cooldown timestamps
            self.last_executed[gesture_name] = current_time
            self.last_global_fire = current_time
            return True
        except Exception as e:
            self.logger.error(f"Failed to execute action for gesture '{gesture_name}': {e}")
            return False

    def _execute_keys(self, keys):
        """Simulate keyboard shortcut via PyAutoGUI."""
        if len(keys) == 1:
            pyautogui.press(keys[0])
        else:
            pyautogui.hotkey(*keys)

    def _execute_open(self, target):
        """Open a URL or application. Uses os.startfile on Windows, webbrowser elsewhere."""
        self.logger.info(f"Opening: {target[:100]}")
        if sys.platform.startswith("win"):
            os.startfile(target)
        else:
            webbrowser.open(target)

    def _execute_shell(self, target):
        """Run a shell command in a detached subprocess."""
        self.logger.info(f"Running shell command: {target[:100]}")
        if sys.platform.startswith("win"):
            subprocess.Popen(target, shell=True, creationflags=subprocess.DETACHED_PROCESS)
        else:
            subprocess.Popen(target, shell=True, start_new_session=True)

    def _execute_gmail_send(self, to, subject, body):
        """
        Open Gmail compose with pre-filled fields, wait for the page to load,
        then auto-send by pressing Ctrl+Enter (Gmail's send shortcut).
        Runs in a background thread so it doesn't block the camera loop.
        """
        params = f"view=cm&fs=1&to={quote(to)}"
        if subject:
            params += f"&su={quote(subject)}"
        if body:
            params += f"&body={quote(body)}"
        url = f"https://mail.google.com/mail/?{params}"

        self.logger.info(f"Opening Gmail compose to: {to}")

        def _send_sequence():
            if sys.platform.startswith("win"):
                os.startfile(url)
            else:
                webbrowser.open(url)

            self.logger.info("Waiting 10 seconds for Gmail compose to load...")
            time.sleep(10)

            # Try to find and focus the browser window for Gmail
            try:
                import pygetwindow as gw
                gmail_wins = []
                for w in gw.getAllWindows():
                    title = w.title.lower()
                    if "gmail" in title or "compose" in title:
                        gmail_wins.append(w)
                if gmail_wins:
                    win = gmail_wins[0]
                    self.logger.info(f"Focusing Gmail window: '{win.title}'")
                    if win.isMinimized:
                        win.restore()
                    win.activate()
                    time.sleep(1.0)
            except Exception as e:
                self.logger.warning(f"Could not focus Gmail window: {e}")

            self.logger.info("Pressing Ctrl+Enter to send the email...")
            pyautogui.keyDown("ctrl")
            time.sleep(0.1)
            pyautogui.press("enter")
            time.sleep(0.1)
            pyautogui.keyUp("ctrl")

            # Wait 1.5 seconds in case the "Send without subject?" warning dialog pops up
            self.logger.info("Waiting for potential 'No Subject' confirmation popup...")
            time.sleep(1.5)
            pyautogui.press("enter")
            self.logger.info("Email send command dispatched successfully.")

        thread = threading.Thread(target=_send_sequence, name="GmailSendThread", daemon=True)
        thread.start()

    def _execute_filter(self, filter_name):
        """Toggle camera filter on/off. If the same filter is active, turn it off."""
        if self.active_filter == filter_name:
            self.logger.info(f"Filter '{filter_name}' deactivated.")
            self.active_filter = None
        else:
            self.logger.info(f"Filter '{filter_name}' activated.")
            self.active_filter = filter_name

    def _execute_toggle_camera(self):
        """Toggle the camera preview window visibility/focus."""
        try:
            import pygetwindow as gw
            windows = gw.getWindowsWithTitle("Gesture Control Preview")
            if not windows:
                self.logger.warning("Camera preview window not found. Falling back to Win+D.")
                pyautogui.hotkey("win", "d")
                return

            win = windows[0]
            if win.isMinimized or not win.isActive:
                self.logger.info("Restoring and activating camera preview window...")
                win.restore()
                win.activate()
            else:
                self.logger.info("Minimizing all windows to show desktop...")
                pyautogui.hotkey("win", "d")
        except Exception as e:
            self.logger.error(f"Error toggling camera window: {e}. Falling back to Win+D.")
            pyautogui.hotkey("win", "d")
