# Раскладка клавиатуры, геометрия клавиш, попадание пальца в клавишу

from dataclasses import dataclass
from typing import Optional
import numpy as np

# --- Константы геометрии ---
KEY_W = 60          # ширина клавиши (px)
KEY_H = 60          # высота клавиши (px)
KEY_GAP = 8         # отступ между клавишами
CORNER_R = 10       # радиус скруглённых углов
KEYBOARD_X = 60     # левый край клавиатуры
KEYBOARD_Y = 40     # верхний край клавиатуры

# Цвета (BGR)
CLR_KEY_NORMAL  = (50, 50, 50)
CLR_KEY_HOVER   = (80, 150, 255)
CLR_KEY_PRESSED = (0, 200, 100)
CLR_TEXT        = (255, 255, 255)
CLR_OUTLINE     = (120, 120, 120)

ROWS = [
    ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
    ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
    ['Z', 'X', 'C', 'V', 'B', 'N', 'M'],
    ['Tab', 'Space', 'Backspace'],
]

# Специальные клавиши с расширенной шириной
WIDE_KEYS = {
    'Tab': KEY_W * 2,
    'Space': KEY_W * 4,
    'Backspace': KEY_W * 2,
}


@dataclass
class Key:
    label: str
    x: int
    y: int
    w: int
    h: int


def build_layout() -> list[Key]:
    """Строит список клавиш с их позициями."""
    keys: list[Key] = []
    step = KEY_W + KEY_GAP

    for row_i, row in enumerate(ROWS):
        # Отступ для центрирования строки относительно первой
        row_width = sum(WIDE_KEYS.get(k, KEY_W) for k in row) + KEY_GAP * (len(row) - 1)
        x0 = KEYBOARD_X + (len(ROWS[0]) * step - row_width) // 2

        cy = KEYBOARD_Y + row_i * (KEY_H + KEY_GAP)
        cx = x0
        for label in row:
            w = WIDE_KEYS.get(label, KEY_W)
            keys.append(Key(label=label, x=cx, y=cy, w=w, h=KEY_H))
            cx += w + KEY_GAP

    return keys


def hit_test(
    keys: list[Key], fx: float, fy: float,
    offset_x: int = 0, offset_y: int = 0,
) -> Optional[Key]:
    """Возвращает клавишу под координатами пальца с учётом смещения."""
    for key in keys:
        x, y = key.x + offset_x, key.y + offset_y
        if x <= fx <= x + key.w and y <= fy <= y + key.h:
            return key
    return None


def draw_keyboard(
    img: np.ndarray,
    keys: list[Key],
    hovered: Optional[Key] = None,
    pressed: Optional[Key] = None,
    offset_x: int = 0,
    offset_y: int = 0,
) -> None:
    """Рисует клавиатуру поверх img (in-place) со смещением offset."""
    import cv2

    for key in keys:
        x, y = key.x + offset_x, key.y + offset_y
        x2, y2 = x + key.w, y + key.h

        if key is pressed:
            color = CLR_KEY_PRESSED
        elif key is hovered:
            color = CLR_KEY_HOVER
        else:
            color = CLR_KEY_NORMAL

        overlay = img.copy()
        cv2.rectangle(overlay, (x, y), (x2, y2), color, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.7, img, 0.3, 0, img)

        # Контур жирнее для hover/pressed
        thickness = 2 if (key is hovered or key is pressed) else 1
        cv2.rectangle(img, (x, y), (x2, y2), CLR_OUTLINE, thickness, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.45 if len(key.label) > 1 else 0.6
        (tw, th), _ = cv2.getTextSize(key.label, font, font_scale, 1)
        cv2.putText(img, key.label, (x + (key.w - tw) // 2, y + (key.h + th) // 2),
                    font, font_scale, CLR_TEXT, 1, cv2.LINE_AA)


# Цвета курсора
CLR_CURSOR_FILL    = (0, 120, 255)
CLR_CURSOR_OUTLINE = (255, 255, 255)
CLR_CURSOR_ACTIVE  = (0, 220, 80)   # при щипке

CURSOR_R = 10   # радиус курсора

def draw_cursor(
    img: np.ndarray,
    pos_px: tuple[int, int],
    pinching: bool = False,
) -> None:
    """Рисует курсор (кружок) на позиции сглаженного указательного пальца."""
    import cv2
    color = CLR_CURSOR_ACTIVE if pinching else CLR_CURSOR_FILL
    cv2.circle(img, pos_px, CURSOR_R,     color,           -1, cv2.LINE_AA)
    cv2.circle(img, pos_px, CURSOR_R,     CLR_CURSOR_OUTLINE, 2, cv2.LINE_AA)
    cv2.circle(img, pos_px, CURSOR_R + 6, CLR_CURSOR_OUTLINE, 1, cv2.LINE_AA)
