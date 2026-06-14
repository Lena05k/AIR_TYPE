# Точка входа AirType — виртуальная клавиатура в воздухе.
# Запуск: python main.py
# Опции:
#   --no-overlay    отображать в обычном окне OpenCV вместо нативного оверлея
#   --debug         печатать координаты пальца в терминал каждый кадр
#
# Перемещение клавиатуры:
#   В --no-overlay режиме: стрелки (окно OpenCV должно быть в фокусе)
#   В overlay режиме:      стрелки (активны глобально, позиция сохраняется)

import argparse
import json
import os
import sys
import threading
import cv2
import numpy as np
from pynput import keyboard as kb_input

from hand_tracker import HandTracker
from keyboard_ui import build_layout, hit_test, draw_keyboard, draw_cursor
from gesture import GestureDetector
from typer import send_key

# --- Константы ---
CAM_INDEX = 0
FRAME_W   = 1280
FRAME_H   = 720
PRESS_HIGHLIGHT_FRAMES = 8
MOVE_STEP  = 20             # пикселей за одно нажатие стрелки
POS_FILE   = "keyboard_pos.json"

# Коды стрелок для cv2.waitKeyEx (разные на каждой ОС)
if sys.platform == 'darwin':
    _KEY_LEFT, _KEY_RIGHT, _KEY_UP, _KEY_DOWN = 63234, 63235, 63232, 63233
elif sys.platform == 'win32':
    _KEY_LEFT, _KEY_RIGHT, _KEY_UP, _KEY_DOWN = 2424832, 2555904, 2490368, 2621440
else:  # Linux
    _KEY_LEFT, _KEY_RIGHT, _KEY_UP, _KEY_DOWN = 65361, 65363, 65362, 65364


# ---------------------------------------------------------------------------
# Сохранение / загрузка позиции клавиатуры
# ---------------------------------------------------------------------------

def load_pos() -> list[int]:
    try:
        with open(POS_FILE) as f:
            d = json.load(f)
            return [int(d.get('x', 0)), int(d.get('y', 0))]
    except Exception:
        return [0, 0]


def save_pos(pos: list[int]) -> None:
    try:
        with open(POS_FILE, 'w') as f:
            json.dump({'x': pos[0], 'y': pos[1]}, f)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Глобальный слушатель стрелок для overlay-режима (pynput, не блокирует)
# ---------------------------------------------------------------------------

class ArrowListener:
    def __init__(self, pos: list[int]):
        self._pos = pos
        self._listener = kb_input.Listener(
            on_press=self._on_press,
            suppress=False,
        )
        self._listener.start()

    def _on_press(self, key):
        moved = True
        if   key == kb_input.Key.left:  self._pos[0] -= MOVE_STEP
        elif key == kb_input.Key.right: self._pos[0] += MOVE_STEP
        elif key == kb_input.Key.up:    self._pos[1] -= MOVE_STEP
        elif key == kb_input.Key.down:  self._pos[1] += MOVE_STEP
        else:                           moved = False
        if moved:
            save_pos(self._pos)

    def stop(self):
        self._listener.stop()


# ---------------------------------------------------------------------------
# Аргументы
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AirType — воздушная клавиатура")
    p.add_argument("--no-overlay", action="store_true",
                   help="Показывать превью в обычном окне OpenCV")
    p.add_argument("--debug", action="store_true",
                   help="Выводить координаты пальца в терминал")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Основной цикл
# ---------------------------------------------------------------------------

def main():
    args = parse_args()

    cap = cv2.VideoCapture(CAM_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
    if not cap.isOpened():
        print("[AirType] Не удалось открыть камеру. Проверь разрешение в Системных настройках.")
        sys.exit(1)

    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"[AirType] Камера: {actual_w}×{actual_h}")

    tracker  = HandTracker(max_hands=2)
    keys     = build_layout()
    # По одному детектору жеста на каждую руку
    gestures = [GestureDetector(), GestureDetector()]

    from overlay import FallbackOverlay, make_overlay
    if args.no_overlay:
        overlay = FallbackOverlay()
    else:
        overlay = make_overlay(actual_w, actual_h)

    use_camera_bg = isinstance(overlay, FallbackOverlay)

    # Позиция клавиатуры (смещение относительно базовой раскладки)
    pos = load_pos()

    # В overlay-режиме — глобальный слушатель стрелок
    arrow_listener = None if use_camera_bg else ArrowListener(pos)

    pressed_key = None
    press_timer  = 0

    print("[AirType] Запущено. Стрелки — двигать клавиатуру. Q — выход.")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("[AirType] Не удалось прочитать кадр с камеры.")
                break

            frame = cv2.flip(frame, 1)

            hands = tracker.process(frame)

            # Собираем наведения и нажатия по всем рукам
            hovered_keys: list = []
            pinching:     list[bool]  = []
            cursor_pxs:   list[tuple] = []
            for i, hand in enumerate(hands):
                det   = gestures[i] if i < len(gestures) else gestures[-1]
                state = det.update(hand.landmarks, actual_w, actual_h)

                # Замороженная позиция во время пинча, иначе текущая
                cursor_px = state.frozen_px if state.frozen_px is not None else hand.index_tip_px
                cursor_pxs.append(cursor_px)

                fx, fy = cursor_px
                hov = hit_test(keys, fx, fy, pos[0], pos[1])
                if hov is not None:
                    hovered_keys.append(hov)

                pinching.append(state.is_pinching)

                if args.debug:
                    phase = det.phase
                    print(f"  рука {i}: ({fx},{fy}) [{phase}]  клавиша: {hov.label if hov else '—'}")

                if state.fired and hov is not None:
                    pressed_key = hov
                    press_timer = PRESS_HIGHLIGHT_FRAMES
                    print(f"[AirType] Нажата: {hov.label}")
                    send_key(hov.label)

            if press_timer > 0:
                press_timer -= 1
            else:
                pressed_key = None

            # Первая наведённая клавиша для подсветки (достаточно одной)
            hovered = hovered_keys[0] if hovered_keys else None

            if use_camera_bg:
                for hand in hands:
                    tracker.draw_skeleton(frame, hand)
                draw_keyboard(frame, keys, hovered, pressed_key, pos[0], pos[1])
                for i, hand in enumerate(hands):
                    draw_cursor(frame, cursor_pxs[i], pinching[i])
                overlay.show(frame)

                # Стрелки в OpenCV-окне (фокус должен быть на нём)
                key = cv2.waitKeyEx(1)
                if   key == _KEY_LEFT:  pos[0] -= MOVE_STEP; save_pos(pos)
                elif key == _KEY_RIGHT: pos[0] += MOVE_STEP; save_pos(pos)
                elif key == _KEY_UP:    pos[1] -= MOVE_STEP; save_pos(pos)
                elif key == _KEY_DOWN:  pos[1] += MOVE_STEP; save_pos(pos)
                elif key & 0xFF == ord('q'):
                    break
            else:
                canvas = np.zeros((actual_h, actual_w, 3), dtype=np.uint8)
                for hand in hands:
                    tracker.draw_skeleton(canvas, hand)
                draw_keyboard(canvas, keys, hovered, pressed_key, pos[0], pos[1])
                for i, hand in enumerate(hands):
                    draw_cursor(canvas, cursor_pxs[i], pinching[i])
                bgra = cv2.cvtColor(canvas, cv2.COLOR_BGR2BGRA)
                black_mask = np.all(canvas == 0, axis=2)
                bgra[black_mask, 3] = 0    # фон — прозрачный
                bgra[~black_mask, 3] = 220 # клавиши и скелет — непрозрачные
                overlay.show(bgra)

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

    finally:
        cap.release()
        tracker.close()
        overlay.close()
        if arrow_listener:
            arrow_listener.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
