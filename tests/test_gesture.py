"""
Тесты конечного автомата GestureDetector.
Все тесты на синтетических координатах, без камеры.

Ладонь: запястье (lm0) = (0.5, 0.9), основание среднего (lm9) = (0.5, 0.6)
hand_scale = 0.3 * FH = 300 px при FW=FH=1000.
"""

import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from unittest.mock import MagicMock
from gesture import (
    GestureDetector, PINCH_RATIO, RELEASE_RATIO,
    HOLD_FRAMES, COOLDOWN_MS, _pinch_ratio,
)

FW = FH = 1000

# Позиции ладони (нормированные)
WRIST  = (0.5, 0.9)
M_BASE = (0.5, 0.6)   # основание среднего пальца; hand_scale = 300 px

# Типовые позиции большого (lm4) и указательного (lm8)
INDEX_POS = (0.4, 0.4)   # базовая позиция указательного

def _lm(wrist=WRIST, m_base=M_BASE, thumb=None, index=INDEX_POS):
    """Строит 21 мок-лэндмарк."""
    lms = [MagicMock(x=0.5, y=0.5) for _ in range(21)]
    lms[0].x, lms[0].y = wrist
    lms[9].x, lms[9].y = m_base
    lms[8].x, lms[8].y = index
    # По умолчанию большой палец рядом с указательным (пинч)
    if thumb is None:
        # dist(4,8) = 0.20 * hand_scale → ratio = 0.20 < PINCH_RATIO → пинч
        lms[4].x = index[0] + 0.20 * (WRIST[1] - M_BASE[1])
        lms[4].y = index[1]
    else:
        lms[4].x, lms[4].y = thumb
    return lms


def _lm_open(index=INDEX_POS):
    """Лэндмарки с разомкнутыми пальцами (ratio > RELEASE_RATIO)."""
    lms = _lm(index=index)
    # dist(4,8) = 0.50 * hand_scale → ratio = 0.50 > RELEASE_RATIO → разомкнуто
    lms[4].x = index[0] + 0.50 * (WRIST[1] - M_BASE[1])
    lms[4].y = index[1]
    return lms


def _ratio(lms):
    return _pinch_ratio(lms, FW, FH)


# ---------------------------------------------------------------------------
# _pinch_ratio
# ---------------------------------------------------------------------------

def test_ratio_zero_when_same_position():
    lms = _lm()
    lms[4].x, lms[4].y = INDEX_POS
    assert _ratio(lms) == 0.0


def test_ratio_large_when_far():
    lms = _lm_open()
    assert _ratio(lms) > RELEASE_RATIO


def test_ratio_small_when_pinching():
    lms = _lm()
    assert _ratio(lms) < PINCH_RATIO


def test_ratio_returns_one_on_zero_scale():
    """Если запястье == основание среднего — возвращаем 1.0 (нет данных)."""
    lms = _lm(wrist=M_BASE)   # scale = 0
    assert _ratio(lms) == 1.0


# ---------------------------------------------------------------------------
# Фаза IDLE
# ---------------------------------------------------------------------------

def test_idle_no_fire_when_open():
    det = GestureDetector()
    state = det.update(_lm_open(), FW, FH)
    assert not state.fired
    assert not state.is_pinching
    assert state.frozen_px is None
    assert det.phase == "IDLE"


def test_idle_transitions_to_holding_on_pinch():
    det = GestureDetector()
    det.update(_lm(), FW, FH)
    assert det.phase == "HOLDING"


# ---------------------------------------------------------------------------
# Фаза HOLDING
# ---------------------------------------------------------------------------

def test_holding_freezes_index_position():
    det = GestureDetector()
    idx = (0.3, 0.3)
    lms = _lm(index=idx)
    det.update(lms, FW, FH)                  # → HOLDING
    state = det.update(lms, FW, FH)          # держим
    assert state.frozen_px == (int(idx[0] * FW), int(idx[1] * FH))


def test_holding_resets_to_idle_on_early_release():
    det = GestureDetector()
    det.update(_lm(), FW, FH)                # → HOLDING
    det.update(_lm_open(), FW, FH)           # отпустили до HOLD_FRAMES
    assert det.phase == "IDLE"


def test_holding_fires_after_hold_frames():
    det = GestureDetector()
    lms = _lm()
    states = [det.update(lms, FW, FH) for _ in range(HOLD_FRAMES + 1)]
    fired = [s.fired for s in states]
    assert sum(fired) == 1                   # ровно одно нажатие


def test_fired_state_contains_frozen_px():
    det = GestureDetector()
    idx = (0.35, 0.35)
    lms = _lm(index=idx)
    # Нажатие происходит ровно на кадре HOLD_FRAMES (счётчик достигает порога)
    states = [det.update(lms, FW, FH) for _ in range(HOLD_FRAMES + 1)]
    fired_states = [s for s in states if s.fired]
    assert len(fired_states) == 1
    assert fired_states[0].frozen_px == (int(idx[0] * FW), int(idx[1] * FH))


# ---------------------------------------------------------------------------
# Фаза COOLDOWN
# ---------------------------------------------------------------------------

def test_cooldown_blocks_immediate_refire():
    det = GestureDetector()
    lms = _lm()
    # Доводим до нажатия
    for _ in range(HOLD_FRAMES + 1):
        det.update(lms, FW, FH)
    assert det.phase == "COOLDOWN"
    # Ещё нажатий быть не должно даже если пальцы всё ещё сведены
    for _ in range(10):
        state = det.update(lms, FW, FH)
        assert not state.fired


def test_cooldown_requires_release_before_new_press(monkeypatch):
    """После истечения таймера нужно разомкнуть пальцы."""
    det = GestureDetector()
    lms = _lm()
    for _ in range(HOLD_FRAMES + 1):
        det.update(lms, FW, FH)

    # Эмулируем истёкший таймер, но пальцы ещё сведены
    monkeypatch.setattr(det, "_cd_end", time.monotonic() - 1.0)
    state = det.update(lms, FW, FH)          # ещё cooldown (пальцы не разжаты)
    assert det.phase == "COOLDOWN"

    # Разжимаем → выход из cooldown
    state = det.update(_lm_open(), FW, FH)
    assert det.phase == "IDLE"
    assert not state.fired


def test_new_press_possible_after_cooldown_and_release(monkeypatch):
    det = GestureDetector()
    lms = _lm()

    # Первое нажатие
    for _ in range(HOLD_FRAMES + 1):
        det.update(lms, FW, FH)

    monkeypatch.setattr(det, "_cd_end", time.monotonic() - 1.0)
    det.update(_lm_open(), FW, FH)           # выход из cooldown
    assert det.phase == "IDLE"

    # Второе нажатие
    fired_states = [det.update(lms, FW, FH) for _ in range(HOLD_FRAMES + 1)]
    assert any(s.fired for s in fired_states)


# ---------------------------------------------------------------------------
# Гистерезис
# ---------------------------------------------------------------------------

def test_hysteresis_no_idle_below_release_ratio(monkeypatch):
    """
    После нажатия (COOLDOWN): если ratio между PINCH_RATIO и RELEASE_RATIO,
    гистерезис удерживает нас в COOLDOWN — не уходим в IDLE раньше времени.
    """
    det = GestureDetector()
    lms = _lm()
    # Доводим до COOLDOWN
    for _ in range(HOLD_FRAMES + 1):
        det.update(lms, FW, FH)
    assert det.phase == "COOLDOWN"

    # Таймер истёк, но ratio между порогами → должны остаться в COOLDOWN
    monkeypatch.setattr(det, "_cd_end", time.monotonic() - 1.0)
    mid_ratio = (PINCH_RATIO + RELEASE_RATIO) / 2
    delta = mid_ratio * 0.3                  # нормированное расстояние
    lms[4].x = INDEX_POS[0] + delta
    lms[4].y = INDEX_POS[1]

    det.update(lms, FW, FH)
    assert det.phase == "COOLDOWN"           # гистерезис держит — не IDLE
