# Прозрачный оверлей поверх всех окон.
# macOS  — PyObjC (Cocoa NSWindow + Core Graphics / Quartz).
# Windows — Win32 API через ctypes (UpdateLayeredWindow).
# Fallback — обычное окно OpenCV для отладки.

import sys
import threading
import numpy as np
import cv2

try:
    import objc
    from AppKit import (
        NSApplication,
        NSWindow,
        NSView,
        NSBorderlessWindowMask,
        NSWindowCollectionBehaviorCanJoinAllSpaces,
        NSWindowCollectionBehaviorStationary,
        NSBackingStoreBuffered,
    )
    import Quartz
    _PYOBJC_AVAILABLE = True
except ImportError:
    _PYOBJC_AVAILABLE = False


# ---------------------------------------------------------------------------
# Fallback: обычное окно OpenCV (для отладки без macOS-зависимостей)
# ---------------------------------------------------------------------------

class FallbackOverlay:
    """Показывает кадр в обычном окне OpenCV (не поверх всех окон)."""

    WINDOW = "AirType [preview]"

    def __init__(self):
        cv2.namedWindow(self.WINDOW, cv2.WINDOW_NORMAL)

    def show(self, frame: np.ndarray) -> None:
        cv2.imshow(self.WINDOW, frame)

    def close(self) -> None:
        cv2.destroyWindow(self.WINDOW)

    @property
    def available(self) -> bool:
        return True


# ---------------------------------------------------------------------------
# Нативный macOS оверлей через PyObjC + Core Graphics
# ---------------------------------------------------------------------------

if _PYOBJC_AVAILABLE:
    class _OverlayView(NSView):
        """NSView, рисует BGRA-кадр через CGContext с корректной прозрачностью."""

        def initWithFrame_(self, frame):
            self = objc.super(_OverlayView, self).initWithFrame_(frame)
            if self is None:
                return None
            self._cg_image = None
            self._cf_data  = None   # держим CFData живым пока жив CGImage
            self._lock = threading.Lock()
            return self

        def isOpaque(self):
            return False

        def update_frame(self, frame: np.ndarray):
            """Принимает BGR (3 канала) или BGRA (4 канала)."""
            import Foundation

            if frame.shape[2] == 4:
                rgba = frame[:, :, [2, 1, 0, 3]].copy()   # BGRA → RGBA
            else:
                rgba = cv2.cvtColor(frame, cv2.COLOR_BGR2RGBA)

            h, w = rgba.shape[:2]
            raw = rgba.tobytes()

            # CFData держит байты живыми на стороне ObjC
            cf_data  = Foundation.NSData.dataWithBytes_length_(raw, len(raw))
            provider = Quartz.CGDataProviderCreateWithCFData(cf_data)
            cs       = Quartz.CGColorSpaceCreateDeviceRGB()
            cg_img   = Quartz.CGImageCreate(
                w, h, 8, 32, w * 4, cs,
                Quartz.kCGBitmapByteOrderDefault | Quartz.kCGImageAlphaLast,
                provider, None, False, Quartz.kCGRenderingIntentDefault,
            )

            with self._lock:
                self._cg_image = cg_img
                self._cf_data  = cf_data

            self.setNeedsDisplay_(True)

        def drawRect_(self, __rect):
            with self._lock:
                cg_img = self._cg_image

            import AppKit
            ctx    = AppKit.NSGraphicsContext.currentContext().CGContext()
            bounds = self.bounds()
            bw, bh = bounds.size.width, bounds.size.height

            # Полная очистка до прозрачного
            Quartz.CGContextClearRect(ctx, bounds)

            if cg_img is None:
                return

            # AppKit уже настраивает CTM в drawRect_, дополнительный флип не нужен
            Quartz.CGContextDrawImage(
                ctx,
                Quartz.CGRectMake(0, 0, bw, bh),
                cg_img,
            )


    class NativeOverlay:
        """
        Прозрачный NSWindow поверх всех окон.
        ignoresMouseEvents = True — клики проходят насквозь.
        """

        def __init__(self, width: int, height: int):
            self._app = NSApplication.sharedApplication()
            import AppKit

            screen       = AppKit.NSScreen.mainScreen()
            screen_frame = screen.frame()
            self._screen_w = int(screen_frame.size.width)
            self._screen_h = int(screen_frame.size.height)
            self._scale    = screen.backingScaleFactor()

            self._win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                screen_frame,
                NSBorderlessWindowMask,
                NSBackingStoreBuffered,
                False,
            )
            self._win.setFrame_display_(screen_frame, False)
            self._win.setBackgroundColor_(AppKit.NSColor.clearColor())
            self._win.setOpaque_(False)
            self._win.setIgnoresMouseEvents_(True)
            # Выше строки меню
            self._win.setLevel_(
                Quartz.CGWindowLevelForKey(Quartz.kCGMainMenuWindowLevelKey) + 1
            )
            self._win.setCollectionBehavior_(
                NSWindowCollectionBehaviorCanJoinAllSpaces
                | NSWindowCollectionBehaviorStationary
            )
            self._win.setHasShadow_(False)

            view_rect  = self._win.contentView().bounds()
            self._view = _OverlayView.alloc().initWithFrame_(view_rect)
            self._win.setContentView_(self._view)
            self._win.orderFront_(None)

            wf = self._win.frame()
            vb = self._view.bounds()
            print(f"[overlay] screen.frame:  {self._screen_w}×{self._screen_h} pt")
            print(f"[overlay] window.frame:  {int(wf.size.width)}×{int(wf.size.height)} pt")
            print(f"[overlay] view.bounds:   {int(vb.size.width)}×{int(vb.size.height)} pt")
            print(f"[overlay] backingScale:  {self._scale}")

        def show(self, frame: np.ndarray) -> None:
            self._view.update_frame(frame)
            import Foundation
            Foundation.NSRunLoop.currentRunLoop().runUntilDate_(
                Foundation.NSDate.dateWithTimeIntervalSinceNow_(0.0)
            )

        def close(self) -> None:
            self._win.orderOut_(None)

        @property
        def available(self) -> bool:
            return True


def make_overlay(width: int, height: int):
    """Фабрика: возвращает нативный оверлей под текущую ОС или fallback."""
    if sys.platform == 'win32':
        try:
            from overlay_windows import WindowsOverlay
            return WindowsOverlay(width, height)
        except Exception as e:
            print(f"[overlay] WindowsOverlay не удался ({e}), переключаюсь на fallback")
    elif _PYOBJC_AVAILABLE:
        try:
            ov = NativeOverlay(width, height)
            print(f"[overlay] Нативный оверлей: {ov._screen_w}×{ov._screen_h} pt")
            return ov
        except Exception as e:
            print(f"[overlay] NativeOverlay не удался ({e}), переключаюсь на fallback")
    else:
        print("[overlay] PyObjC не найден, используется fallback")
    return FallbackOverlay()
