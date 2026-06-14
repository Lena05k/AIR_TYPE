# Отправка реальных нажатий клавиш в активное приложение через pynput

from pynput.keyboard import Controller, Key

_keyboard = Controller()

# Маппинг меток клавиатуры в специальные клавиши pynput
_SPECIAL: dict[str, Key] = {
    'Space':     Key.space,
    'Backspace': Key.backspace,
    'Tab':       Key.tab,
}


def send_key(label: str) -> None:
    """Отправляет нажатие символа или специальной клавиши в активное приложение."""
    if label in _SPECIAL:
        _keyboard.press(_SPECIAL[label])
        _keyboard.release(_SPECIAL[label])
    else:
        _keyboard.type(label.lower())
