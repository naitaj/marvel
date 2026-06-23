import cv2
import math
import logging
import mediapipe as mp

class HandState:
    """
    Represents the state of a single hand, determining which fingers are
    extended (up) based on joint coordinates.
    """
    def __init__(self, landmarks):
        self.landmarks = landmarks.landmark
        
        # 1. Non-thumb finger extension heuristics (tip.y < pip.y)
        # Landmarks:
        # Index: Tip = 8, PIP = 6
        # Middle: Tip = 12, PIP = 10
        # Ring: Tip = 16, PIP = 14
        # Pinky: Tip = 20, PIP = 18
        self.index_up = self.landmarks[8].y < self.landmarks[6].y
        self.middle_up = self.landmarks[12].y < self.landmarks[10].y
        self.ring_up = self.landmarks[16].y < self.landmarks[14].y
        self.pinky_up = self.landmarks[20].y < self.landmarks[18].y
        
        # 2. Thumb extension scale-invariant heuristic
        # Compare distance from thumb tip (4) to index MCP (5) against thumb IP (3) to index MCP (5)
        d_tip_mcp = self._distance(self.landmarks[4], self.landmarks[5])
        d_ip_mcp = self._distance(self.landmarks[3], self.landmarks[5])
        self.thumb_up = d_tip_mcp > d_ip_mcp
        
        # 3. Pinch heuristics
        # Euclidean distance between thumb tip (4) and index tip (8)
        self.thumb_index_dist = self._distance(self.landmarks[4], self.landmarks[8])
        self.is_pinched = self.thumb_index_dist < 0.07

        # Euclidean distance between thumb tip (4) and ring tip (16)
        self.thumb_ring_dist = self._distance(self.landmarks[4], self.landmarks[16])
        self.is_ring_pinched = self.thumb_ring_dist < 0.08  # slightly larger threshold to allow easier pinch trigger
        
        # Check if index (tip 8, MCP 5) and middle (tip 12, MCP 9) are crossed
        mcp_dx = self.landmarks[9].x - self.landmarks[5].x
        tip_dx = self.landmarks[12].x - self.landmarks[8].x
        self.fingers_crossed = (mcp_dx * tip_dx) < 0
        
        # 4. Summaries
        fingers = [self.thumb_up, self.index_up, self.middle_up, self.ring_up, self.pinky_up]
        self.fingers_up_count = sum(1 for f in fingers if f)
        self.all_up = all(fingers)

    def _distance(self, p1, p2):
        """Calculates the 2D Euclidean distance between two landmarks."""
        return math.sqrt((p1.x - p2.x)**2 + (p1.y - p2.y)**2)

    def to_dict(self):
        return {
            "thumb_up": self.thumb_up,
            "index_up": self.index_up,
            "middle_up": self.middle_up,
            "ring_up": self.ring_up,
            "pinky_up": self.pinky_up,
            "thumb_index_dist": self.thumb_index_dist,
            "is_pinched": self.is_pinched,
            "thumb_ring_dist": self.thumb_ring_dist,
            "is_ring_pinched": self.is_ring_pinched,
            "fingers_crossed": self.fingers_crossed,
            "fingers_up_count": self.fingers_up_count,
            "all_up": self.all_up
        }


class GestureEngine:
    """
    Processes webcam frames using MediaPipe and classifies the current hand posture.
    Supports both single-hand and two-hand gestures.
    """
    def __init__(self, max_num_hands=2, min_detection_confidence=0.7, min_tracking_confidence=0.5, verbose=False):
        self.verbose = verbose
        self.logger = logging.getLogger("GestureEngine")
        if verbose:
            self.logger.setLevel(logging.DEBUG)
        else:
            self.logger.setLevel(logging.INFO)

        # Initialize MediaPipe components — detect up to 2 hands
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=max_num_hands,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence
        )
        self.mp_draw = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles

    def process_frame(self, frame):
        """
        Processes a single BGR image frame.
        Returns:
            (gesture_name, hand_state, all_hand_landmarks)
            all_hand_landmarks is a list of all detected hand landmarks (for drawing).
        """
        if frame is None:
            return None, None, None

        # Convert image to RGB (MediaPipe requirement)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Disable write flag for performance optimization
        rgb_frame.flags.writeable = False
        results = self.hands.process(rgb_frame)
        rgb_frame.flags.writeable = True

        if not results.multi_hand_landmarks:
            return None, None, None

        all_landmarks = results.multi_hand_landmarks

        # --- Two-hand gesture check: double_thumbs_up ---
        if len(all_landmarks) >= 2:
            state_a = HandState(all_landmarks[0])
            state_b = HandState(all_landmarks[1])
            # Both hands show only thumb extended
            a_thumbs = state_a.thumb_up and not state_a.index_up and not state_a.middle_up and not state_a.ring_up and not state_a.pinky_up
            b_thumbs = state_b.thumb_up and not state_b.index_up and not state_b.middle_up and not state_b.ring_up and not state_b.pinky_up
            if a_thumbs and b_thumbs:
                if self.verbose:
                    self.logger.debug("Detected Gesture: double_thumbs_up (two hands)")
                return "double_thumbs_up", state_a, all_landmarks

        # --- Single-hand gesture classification (first hand) ---
        hand_landmarks = all_landmarks[0]
        hand_state = HandState(hand_landmarks)
        gesture = self.classify_gesture(hand_state)
        
        if self.verbose and gesture:
            self.logger.debug(f"Detected Gesture: {gesture} | State: {hand_state.to_dict()}")

        return gesture, hand_state, all_landmarks

    def classify_gesture(self, state: HandState):
        """
        Applies heuristic checks to classify the current HandState.
        Precedence order avoids overlap between similar hand poses.
        """
        # 1. OK Pinch — Index and thumb pinched, other three fingers up
        if state.is_pinched and state.middle_up and state.ring_up and state.pinky_up:
            return "ok_pinch"

        # 2. Finger Heart (Ring Pinch) — Ring finger and thumb pinched, index, middle, and pinky up
        if state.is_ring_pinched and state.index_up and state.middle_up and state.pinky_up and not state.ring_up:
            return "finger_heart"

        # 3. Yo — Thumb + Index + Pinky out, Middle + Ring folded
        if state.thumb_up and state.index_up and state.pinky_up and not state.middle_up and not state.ring_up:
            return "yo"

        # 4. Call Me — Thumb and pinky up, middle three fingers down
        if state.thumb_up and state.pinky_up and not state.index_up and not state.middle_up and not state.ring_up:
            return "call_me"

        # 5. Open Palm — All fingers up
        if state.thumb_up and state.index_up and state.middle_up and state.ring_up and state.pinky_up:
            return "open_palm"

        # 6. Victory — Index and middle up and not crossed, ring and pinky down
        if state.index_up and state.middle_up and not state.fingers_crossed and not state.ring_up and not state.pinky_up:
            return "victory"

        # 7. Thumbs Up (Fingers Crossed) — Index and middle up and crossed, ring and pinky down
        if state.index_up and state.middle_up and state.fingers_crossed and not state.ring_up and not state.pinky_up:
            return "thumbs_up"

        # 8. Point — Only index finger extended
        if state.index_up and not state.middle_up and not state.ring_up and not state.pinky_up:
            return "point"

        # 9. Center — Only middle finger extended (thumb state flexible)
        if state.middle_up and not state.index_up and not state.ring_up and not state.pinky_up:
            return "center"

        # 10. Fist — All fingers folded
        if not state.thumb_up and not state.index_up and not state.middle_up and not state.ring_up and not state.pinky_up:
            return "fist"

        return None

    def draw_landmarks(self, frame, all_hand_landmarks):
        """
        Draws hand landmarks and connections for all detected hands.
        """
        if all_hand_landmarks is None or frame is None:
            return frame

        for hand_landmarks in all_hand_landmarks:
            self.mp_draw.draw_landmarks(
                frame,
                hand_landmarks,
                self.mp_hands.HAND_CONNECTIONS,
                self.mp_drawing_styles.get_default_hand_landmarks_style(),
                self.mp_drawing_styles.get_default_hand_connections_style()
            )
        return frame

    def close(self):
        """Releases the MediaPipe resources."""
        self.hands.close()
