"""Тесты геометрии клавиатуры и hit-test."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from keyboard_ui import build_layout, hit_test, Key, ROWS


def test_layout_has_all_keys():
    keys = build_layout()
    labels = [k.label for k in keys]
    flat = [lbl for row in ROWS for lbl in row]
    assert sorted(labels) == sorted(flat)


def test_no_key_overlap():
    keys = build_layout()
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            overlap_x = a.x < b.x + b.w and a.x + a.w > b.x
            overlap_y = a.y < b.y + b.h and a.y + a.h > b.y
            assert not (overlap_x and overlap_y), (
                f"Клавиши пересекаются: {a.label!r} и {b.label!r}"
            )


def test_hit_test_center():
    keys = build_layout()
    for key in keys:
        cx = key.x + key.w / 2
        cy = key.y + key.h / 2
        found = hit_test(keys, cx, cy)
        assert found is key, f"hit_test не нашёл клавишу {key.label!r} по её центру"


def test_hit_test_miss():
    keys = build_layout()
    assert hit_test(keys, 5000, 5000) is None


def test_hit_test_edge():
    keys = build_layout()
    key = keys[0]
    assert hit_test(keys, key.x, key.y) is key
    assert hit_test(keys, key.x + key.w + 1, key.y) is not key


def test_hit_test_with_offset():
    keys = build_layout()
    key = keys[0]
    # С положительным смещением центр должен найтись с тем же смещением
    cx = key.x + key.w / 2
    cy = key.y + key.h / 2
    found = hit_test(keys, cx + 100, cy + 50, offset_x=100, offset_y=50)
    assert found is key


def test_hit_test_offset_miss():
    keys = build_layout()
    key = keys[0]
    cx = key.x + key.w / 2
    cy = key.y + key.h / 2
    # Без смещения при смещённом запросе — не должно попасть
    assert hit_test(keys, cx + 100, cy + 50) is not key
