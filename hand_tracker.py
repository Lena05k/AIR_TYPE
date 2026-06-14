# Обёртка над MediaPipe Hands: координаты пальцев со сглаживанием

from dataclasses import dataclass
from typing import Optional
import cv2
import mediapipe as mp
import numpy as np

INDEX_TIP = 8
THUMB_TIP  = 4
WRIST      = 0

# EMA-коэффициент: 0.35 = плавно, 0.6 = отзывчиво
SMOOTH_ALPHA = 0.35

CLR_LANDMARK   = (0, 255, 0)
CLR_CONNECTION = (200, 200, 200)
CLR_INDEX_TIP  = (0, 120, 255)   # оранжевый — кончик указательного
CLR_THUMB_TIP  = (255, 80, 0)    # синий — кончик большого
LANDMARK_R = 5


@dataclass
class HandResult:
    landmarks: list
    index_tip_px: tuple   # сглаженный кончик указательного (px)
    thumb_tip_px: tuple   # кончик большого пальца (px)


class _Smoother:
    """EMA-фильтр для одной координатной пары."""
    def __init__(self, alpha: float = SMOOTH_ALPHA):
        self._a = alpha
        self._pos: Optional[tuple] = None

    def update(self, x: int, y: int) -> tuple[int, int]:
        if self._pos is None:
            self._pos = (float(x), float(y))
        else:
            sx = self._a * x + (1 - self._a) * self._pos[0]
            sy = self._a * y + (1 - self._a) * self._pos[1]
            self._pos = (sx, sy)
        return (int(self._pos[0]), int(self._pos[1]))

    def reset(self):
        self._pos = None


class HandTracker:
    def __init__(self, max_hands: int = 2, min_confidence: float = 0.7):
        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            max_num_hands=max_hands,
            min_detection_confidence=min_confidence,
            min_tracking_confidence=min_confidence,
        )
        # Сглаживатели для каждого слота руки
        self._smoothers = [_Smoother() for _ in range(max_hands)]
        self._prev_count = 0

    def process(self, frame: np.ndarray) -> list[HandResult]:
        """Обрабатывает BGR-кадр, возвращает список HandResult (0-2 руки)."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self._hands.process(rgb)

        if not result.multi_hand_landmarks:
            # Рука пропала — сбрасываем сглаживатели
            if self._prev_count > 0:
                for s in self._smoothers:
                    s.reset()
            self._prev_count = 0
            return []

        h, w = frame.shape[:2]
        hands = []
        for i, hand_lms in enumerate(result.multi_hand_landmarks):
            smoother = self._smoothers[i] if i < len(self._smoothers) else self._smoothers[-1]

            raw_x = int(hand_lms.landmark[INDEX_TIP].x * w)
            raw_y = int(hand_lms.landmark[INDEX_TIP].y * h)
            smooth_px = smoother.update(raw_x, raw_y)

            thumb_px = (
                int(hand_lms.landmark[THUMB_TIP].x * w),
                int(hand_lms.landmark[THUMB_TIP].y * h),
            )
            hands.append(HandResult(
                landmarks=hand_lms.landmark,
                index_tip_px=smooth_px,
                thumb_tip_px=thumb_px,
            ))

        self._prev_count = len(hands)
        return hands

    def draw_skeleton(self, frame: np.ndarray, hand_result: HandResult) -> None:
        """Рисует скелет руки поверх frame (in-place)."""
        h, w = frame.shape[:2]
        lms = hand_result.landmarks

        for conn in self._mp_hands.HAND_CONNECTIONS:
            a, b = lms[conn[0]], lms[conn[1]]
            cv2.line(
                frame,
                (int(a.x * w), int(a.y * h)),
                (int(b.x * w), int(b.y * h)),
                CLR_CONNECTION, 1, cv2.LINE_AA,
            )

        for lm in lms:
            cv2.circle(frame, (int(lm.x * w), int(lm.y * h)),
                       LANDMARK_R, CLR_LANDMARK, -1, cv2.LINE_AA)

        # Кончик большого — синий
        cv2.circle(frame, hand_result.thumb_tip_px,
                   LANDMARK_R + 2, CLR_THUMB_TIP, -1, cv2.LINE_AA)

        # Кончик указательного — оранжевый, сглаженная позиция
        cv2.circle(frame, hand_result.index_tip_px,
                   LANDMARK_R + 4, CLR_INDEX_TIP, -1, cv2.LINE_AA)
        cv2.circle(frame, hand_result.index_tip_px,
                   LANDMARK_R + 4, (255, 255, 255), 1, cv2.LINE_AA)

    def close(self):
        self._hands.close()
