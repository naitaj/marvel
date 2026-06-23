import os
import yaml
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

class ConfigManager:
    """
    Manages loading, validating, and writing default configuration settings
    for gesture control shortcuts.

    Supports multiple action types:
      - "keys"       : Keyboard shortcut simulation via PyAutoGUI
      - "open"       : Open a URL or application via os.startfile / webbrowser
      - "shell"      : Run a shell command via subprocess
      - "gmail_send" : Open Gmail compose and auto-send
      - "filter"     : Toggle a camera filter effect
    """
    DEFAULT_GESTURES = [
        {
            "name": "victory",
            "action": "open",
            "target": "spotify:",
            "cooldown": 2.0,
            "description": "Open Spotify"
        },
        {
            "name": "ok_pinch",
            "action": "open",
            "target": "https://claude.ai",
            "cooldown": 2.0,
            "description": "Open Claude"
        },
        {
            "name": "open_palm",
            "action": "keys",
            "keys": ["playpause"],
            "cooldown": 1.5,
            "description": "Play music on Spotify"
        },
        {
            "name": "call_me",
            "action": "gmail_send",
            "to": "recipient@example.com",
            "subject": "",
            "body": "Your email body here",
            "cooldown": 10.0,
            "description": "Send email via Gmail"
        },
        {
            "name": "point",
            "action": "keys",
            "keys": ["volumemute"],
            "cooldown": 1.5,
            "description": "Mute/Unmute audio"
        },
        {
            "name": "fist",
            "action": "toggle_camera",
            "cooldown": 1.5,
            "description": "Toggle between desktop and camera preview"
        },
        {
            "name": "yo",
            "action": "filter",
            "filter": "vhs",
            "cooldown": 2.0,
            "description": "Toggle VHS camera filter"
        },
        {
            "name": "thumbs_up",
            "action": "open",
            "target": "https://meet.google.com/tzx-yxfd-fxi",
            "cooldown": 2.0,
            "description": "Open Google Meet"
        },
        {
            "name": "center",
            "action": "filter",
            "filter": "dithering",
            "cooldown": 2.0,
            "description": "Toggle Floyd-Steinberg dithering filter"
        },
        {
            "name": "finger_heart",
            "action": "open",
            "target": "C:/Users/YOUR_USERNAME/Downloads/by my side.mp3",
            "cooldown": 2.0,
            "description": "Play audio file from Downloads"
        },
        {
            "name": "double_thumbs_up",
            "action": "keys",
            "keys": ["win", "printscreen"],
            "cooldown": 2.0,
            "description": "Screenshot the screen"
        }
    ]

    VALID_GESTURES = {"victory", "ok_pinch", "open_palm", "call_me", "point", "fist", "yo", "thumbs_up", "center", "finger_heart", "double_thumbs_up"}
    VALID_ACTIONS = {"keys", "open", "shell", "gmail_send", "filter", "toggle_camera"}
    VALID_FILTERS = {"vhs", "dithering"}

    def __init__(self, config_path, verbose=False):
        self.config_path = config_path
        self.verbose = verbose
        self.logger = logging.getLogger("ConfigManager")
        if verbose:
            self.logger.setLevel(logging.DEBUG)
        else:
            self.logger.setLevel(logging.INFO)

    def load_config(self):
        """
        Loads gesture configurations from a YAML file.
        Creates default configuration file if it doesn't exist.
        """
        if not os.path.exists(self.config_path):
            self.logger.info(f"Configuration file not found at {self.config_path}. Creating default configuration...")
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            try:
                with open(self.config_path, 'w') as f:
                    yaml.safe_dump({"gestures": self.DEFAULT_GESTURES}, f, default_flow_style=False)
                self.logger.info(f"Default configuration written to {self.config_path}")
            except Exception as e:
                self.logger.error(f"Failed to write default configuration: {e}")
                return self.DEFAULT_GESTURES

        try:
            with open(self.config_path, 'r') as f:
                config_data = yaml.safe_load(f)
        except Exception as e:
            self.logger.error(f"Error reading configuration file: {e}. Falling back to defaults.")
            return self.DEFAULT_GESTURES

        if not config_data or not isinstance(config_data, dict) or "gestures" not in config_data:
            self.logger.warning("Malformed configuration structure. Falling back to defaults.")
            return self.DEFAULT_GESTURES

        validated_gestures = []
        for item in config_data.get("gestures", []):
            if not isinstance(item, dict):
                self.logger.warning(f"Skipping configuration item (must be a dictionary): {item}")
                continue

            name = item.get("name")
            if name not in self.VALID_GESTURES:
                self.logger.warning(f"Ignoring unknown or unsupported gesture name: '{name}'")
                continue

            # Determine action type (default to "keys" for backward compatibility)
            action = item.get("action", "keys")
            if action not in self.VALID_ACTIONS:
                self.logger.warning(f"Skipping gesture '{name}' because action type '{action}' is not valid.")
                continue

            cooldown = item.get("cooldown", 1.0)
            try:
                cooldown = float(cooldown)
                if cooldown < 0.0:
                    raise ValueError
            except (ValueError, TypeError):
                self.logger.warning(f"Invalid cooldown '{cooldown}' for gesture '{name}'. Resetting to 1.0s.")
                cooldown = 1.0

            gesture_entry = {
                "name": name,
                "action": action,
                "cooldown": cooldown,
                "description": item.get("description", "")
            }

            # Validate action-specific fields
            if action == "keys":
                keys = item.get("keys")
                if not keys:
                    self.logger.warning(f"Skipping gesture '{name}' (action=keys) because no keys are defined.")
                    continue
                if isinstance(keys, str):
                    keys = [keys]
                elif not isinstance(keys, list):
                    self.logger.warning(f"Skipping gesture '{name}' because keys must be a list or single string.")
                    continue
                keys = [str(k).lower().strip() for k in keys]
                gesture_entry["keys"] = keys

            elif action in ("open", "shell"):
                target = item.get("target")
                if not target or not isinstance(target, str):
                    self.logger.warning(f"Skipping gesture '{name}' (action={action}) because no valid target is defined.")
                    continue
                gesture_entry["target"] = target.strip()

            elif action == "gmail_send":
                to_addr = item.get("to")
                if not to_addr or not isinstance(to_addr, str):
                    self.logger.warning(f"Skipping gesture '{name}' (action=gmail_send) because no valid 'to' address is defined.")
                    continue
                gesture_entry["to"] = to_addr.strip()
                gesture_entry["subject"] = str(item.get("subject", "")).strip()
                gesture_entry["body"] = str(item.get("body", "")).strip()

            elif action == "filter":
                filter_name = item.get("filter")
                if not filter_name or filter_name not in self.VALID_FILTERS:
                    self.logger.warning(f"Skipping gesture '{name}' (action=filter) because filter '{filter_name}' is not valid. Must be one of: {self.VALID_FILTERS}")
                    continue
                gesture_entry["filter"] = filter_name

            validated_gestures.append(gesture_entry)

        # Fill in missing default gestures
        defined_names = {g["name"] for g in validated_gestures}
        for default_g in self.DEFAULT_GESTURES:
            if default_g["name"] not in defined_names:
                self.logger.info(f"Gesture '{default_g['name']}' missing in configuration. Adding default binding.")
                validated_gestures.append(default_g)

        return validated_gestures
