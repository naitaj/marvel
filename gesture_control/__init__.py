"""
Gesture Control Package

A modular system to capture camera frames, process gestures using MediaPipe,
and execute system macros via PyAutoGUI.
"""

from .camera import Camera
from .config_manager import ConfigManager
from .gesture_engine import GestureEngine, HandState
from .macro_executor import MacroExecutor

__all__ = [
    "Camera",
    "ConfigManager",
    "GestureEngine",
    "HandState",
    "MacroExecutor",
]
