"""
Детектор жеста пинча для воздушной клавиатуры.

Фазы: IDLE → HOLDING → COOLDOWN → IDLE
- IDLE:     пальцы разомкнуты, ждём сближения
- HOLDING:  пальцы сближены, считаем кадры подряд
- COOLDOWN: нажатие засчитано, ждём кулдаун + размыкание

Нормировка по размеру ладони исключает ложные срабатывания
при разном расстоянии руки от камеры.
"""

from dataclasses import dataclass
from enum import Enum, auto
import time

# --- Константы ---
PINCH_RATIO   = 0.28   # dist(4,8) / hand_scale при пинче
RELEASE_RATIO = 0.40   # dist(4,8) / hand_scale при отпускании (гистерезис)
HOLD_FRAMES   = 2      # кадров подряд для подтверждения
COOLDOWN_MS   = 350    # мс блокировки после нажатия


class _Phase(Enum):
    IDLE     = auto()
    HOLDING  = auto()
    COOLDOWN = auto()


@dataclass
class GestureState:
    fired:      bool              # True в кадре засчитанного нажатия
    frozen_px:  tuple | None      # замороженная позиция указателя (None = брать текущую)
    is_pinching: bool             # True пока пальцы сведены (для курсора)


class GestureDetector:
    """Детектор пинча с заморозкой позиции, гистерезисом и кулдауном."""

    def __init__(self):
        self._phase      = _Phase.IDLE
        self._hold_count = 0
        self._cd_end     = 0.0
        self._frozen_px  = None

    # ------------------------------------------------------------------
    def update(
        self,
        landmarks,
        frame_width:  int,
        frame_height: int,
    ) -> GestureState:
        """Вызывать раз в кадр. Возвращает GestureState."""
        ratio = _pinch_ratio(landmarks, frame_width, frame_height)
        now   = time.monotonic()

        if self._phase == _Phase.IDLE:
            if ratio < PINCH_RATIO:
                lm8 = landmarks[8]
                self._frozen_px  = (
                    int(lm8.x * frame_width),
                    int(lm8.y * frame_height),
                )
                self._hold_count = 1
                self._phase      = _Phase.HOLDING
            return GestureState(fired=False, frozen_px=None, is_pinching=False)

        if self._phase == _Phase.HOLDING:
            if ratio > RELEASE_RATIO:
                # Разжали до подтверждения — сброс
                self._phase      = _Phase.IDLE
                self._hold_count = 0
                self._frozen_px  = None
                return GestureState(fired=False, frozen_px=None, is_pinching=False)

            self._hold_count += 1
            if self._hold_count >= HOLD_FRAMES:
                # Нажатие засчитано
                fired_px         = self._frozen_px
                self._phase      = _Phase.COOLDOWN
                self._cd_end     = now + COOLDOWN_MS / 1000.0
                self._hold_count = 0
                return GestureState(fired=True, frozen_px=fired_px, is_pinching=True)

            return GestureState(fired=False, frozen_px=self._frozen_px, is_pinching=True)

        # COOLDOWN: ждём пока истёк таймер И пальцы разошлись
        if now >= self._cd_end and ratio > RELEASE_RATIO:
            self._phase     = _Phase.IDLE
            self._frozen_px = None
        return GestureState(fired=False, frozen_px=None, is_pinching=False)

    # ------------------------------------------------------------------
    @property
    def phase(self) -> str:
        return self._phase.name


# ------------------------------------------------------------------
def _pinch_ratio(landmarks, fw: int, fh: int) -> float:
    """
    dist(landmark_4, landmark_8) / dist(landmark_0, landmark_9).
    landmark_0 = запястье, landmark_9 = основание среднего пальца.
    Возвращает 1.0 если рука не определена.
    """
    def px_dist(a: int, b: int) -> float:
        dx = (landmarks[a].x - landmarks[b].x) * fw
        dy = (landmarks[a].y - landmarks[b].y) * fh
        return (dx * dx + dy * dy) ** 0.5

    hand_scale = px_dist(0, 9)
    if hand_scale < 1e-6:
        return 1.0
    return px_dist(4, 8) / hand_scale
