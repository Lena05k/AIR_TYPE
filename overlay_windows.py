# Прозрачный оверлей поверх всех окон на Windows через Win32 API (ctypes).
# WS_EX_TRANSPARENT — клики проходят насквозь.
# WS_EX_NOACTIVATE  — окно не забирает фокус у других приложений.
# UpdateLayeredWindow — рендеринг с per-pixel alpha (BGRA).

import sys
if sys.platform != 'win32':
    raise ImportError("overlay_windows.py работает только на Windows")

import ctypes
import ctypes.wintypes as wintypes
import threading
import numpy as np
import cv2

# ---------------------------------------------------------------------------
# Win32 типы и структуры
# ---------------------------------------------------------------------------

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_long,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class WNDCLASSEX(ctypes.Structure):
    _fields_ = [
        ('cbSize',        wintypes.UINT),
        ('style',         wintypes.UINT),
        ('lpfnWndProc',   WNDPROC),
        ('cbClsExtra',    ctypes.c_int),
        ('cbWndExtra',    ctypes.c_int),
        ('hInstance',     wintypes.HANDLE),
        ('hIcon',         wintypes.HANDLE),
        ('hCursor',       wintypes.HANDLE),
        ('hbrBackground', wintypes.HANDLE),
        ('lpszMenuName',  wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
        ('hIconSm',       wintypes.HANDLE),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ('BlendOp',             ctypes.c_ubyte),
        ('BlendFlags',          ctypes.c_ubyte),
        ('SourceConstantAlpha', ctypes.c_ubyte),
        ('AlphaFormat',         ctypes.c_ubyte),
    ]


class _POINT(ctypes.Structure):
    _fields_ = [('x', wintypes.LONG), ('y', wintypes.LONG)]


class _SIZE(ctypes.Structure):
    _fields_ = [('cx', wintypes.LONG), ('cy', wintypes.LONG)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ('biSize',          wintypes.DWORD),
        ('biWidth',         wintypes.LONG),
        ('biHeight',        wintypes.LONG),
        ('biPlanes',        wintypes.WORD),
        ('biBitCount',      wintypes.WORD),
        ('biCompression',   wintypes.DWORD),
        ('biSizeImage',     wintypes.DWORD),
        ('biXPelsPerMeter', wintypes.LONG),
        ('biYPelsPerMeter', wintypes.LONG),
        ('biClrUsed',       wintypes.DWORD),
        ('biClrImportant',  wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ('bmiHeader', BITMAPINFOHEADER),
        ('bmiColors', wintypes.DWORD * 3),
    ]


# ---------------------------------------------------------------------------
# Win32 константы
# ---------------------------------------------------------------------------

WS_POPUP            = 0x80000000
WS_EX_LAYERED       = 0x00080000
WS_EX_TRANSPARENT   = 0x00000020
WS_EX_TOPMOST       = 0x00000008
WS_EX_NOACTIVATE    = 0x08000000
WS_EX_TOOLWINDOW    = 0x00000080
WM_DESTROY          = 2
SW_SHOWNOACTIVATE   = 4
BI_RGB              = 0
DIB_RGB_COLORS      = 0
AC_SRC_OVER         = 0
AC_SRC_ALPHA        = 1
ULW_ALPHA           = 2
SM_CXSCREEN         = 0
SM_CYSCREEN         = 1
ERROR_CLASS_ALREADY_EXISTS = 1410

user32   = ctypes.windll.user32
gdi32    = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32


# ---------------------------------------------------------------------------
# Нативный Windows оверлей
# ---------------------------------------------------------------------------

class WindowsOverlay:
    """
    Прозрачное окно поверх всех окон.
    Клики проходят насквозь, фокус не отбирается.
    Кадры рисуются через UpdateLayeredWindow с per-pixel alpha.
    """

    _CLASS_NAME = "AirTypeOverlay"

    def __init__(self, width: int, height: int):
        self._screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
        self._screen_h = user32.GetSystemMetrics(SM_CYSCREEN)
        self._hwnd     = None
        self._lock     = threading.Lock()
        self._ready    = threading.Event()

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(5.0):
            raise RuntimeError("[overlay] Не удалось создать Windows оверлей за 5 с")

        print(f"[overlay] Windows оверлей: {self._screen_w}×{self._screen_h} px")

    def _run(self) -> None:
        """Регистрирует класс окна, создаёт HWND и крутит message loop."""
        instance = kernel32.GetModuleHandleW(None)

        # Держим callback живым на всё время жизни объекта
        self._wnd_proc_cb = WNDPROC(self._wnd_proc)

        wc = WNDCLASSEX()
        wc.cbSize        = ctypes.sizeof(WNDCLASSEX)
        wc.lpfnWndProc   = self._wnd_proc_cb
        wc.hInstance     = instance
        wc.lpszClassName = self._CLASS_NAME

        result = user32.RegisterClassExW(ctypes.byref(wc))
        if result == 0:
            err = kernel32.GetLastError()
            if err != ERROR_CLASS_ALREADY_EXISTS:
                raise RuntimeError(f"RegisterClassExW failed, error={err}")

        ex_style = (WS_EX_LAYERED | WS_EX_TRANSPARENT |
                    WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)

        self._hwnd = user32.CreateWindowExW(
            ex_style, self._CLASS_NAME, "AirType",
            WS_POPUP,
            0, 0, self._screen_w, self._screen_h,
            None, None, instance, None,
        )
        if not self._hwnd:
            raise RuntimeError(f"CreateWindowExW failed, error={kernel32.GetLastError()}")

        user32.ShowWindow(self._hwnd, SW_SHOWNOACTIVATE)
        self._ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _wnd_proc(self, hwnd, msg, wparam, lparam) -> int:
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def show(self, frame: np.ndarray) -> None:
        """
        Принимает BGR (3 канала) или BGRA (4 канала).
        Масштабирует до размера экрана и обновляет слоёное окно.
        """
        if not self._hwnd:
            return

        if frame.ndim == 3 and frame.shape[2] == 3:
            bgra = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)
        else:
            bgra = frame.copy()

        fh, fw = bgra.shape[:2]
        if fw != self._screen_w or fh != self._screen_h:
            bgra = cv2.resize(bgra, (self._screen_w, self._screen_h),
                              interpolation=cv2.INTER_LINEAR)

        h, w = bgra.shape[:2]

        # Создаём DIB section с пикселями bgra
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize        = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth       = w
        bmi.bmiHeader.biHeight      = -h   # отрицательный = top-down
        bmi.bmiHeader.biPlanes      = 1
        bmi.bmiHeader.biBitCount    = 32
        bmi.bmiHeader.biCompression = BI_RGB

        pp_bits = ctypes.c_void_p()
        hdc_screen = user32.GetDC(None)
        hdc_mem    = gdi32.CreateCompatibleDC(hdc_screen)

        h_bmp = gdi32.CreateDIBSection(
            hdc_screen, ctypes.byref(bmi),
            DIB_RGB_COLORS, ctypes.byref(pp_bits), None, 0,
        )
        if not h_bmp:
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(None, hdc_screen)
            return

        ctypes.memmove(pp_bits, bgra.ctypes.data, bgra.nbytes)

        with self._lock:
            old_bmp = gdi32.SelectObject(hdc_mem, h_bmp)

            pt_dst = _POINT(0, 0)
            pt_src = _POINT(0, 0)
            size   = _SIZE(w, h)
            blend  = BLENDFUNCTION()
            blend.BlendOp             = AC_SRC_OVER
            blend.BlendFlags          = 0
            blend.SourceConstantAlpha = 255
            blend.AlphaFormat         = AC_SRC_ALPHA

            user32.UpdateLayeredWindow(
                self._hwnd,
                hdc_screen,
                ctypes.byref(pt_dst),
                ctypes.byref(size),
                hdc_mem,
                ctypes.byref(pt_src),
                0,
                ctypes.byref(blend),
                ULW_ALPHA,
            )

            gdi32.SelectObject(hdc_mem, old_bmp)

        gdi32.DeleteObject(h_bmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)

    def close(self) -> None:
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)

    @property
    def available(self) -> bool:
        return True
