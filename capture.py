#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kindleアプリ画面を自動キャプチャしてPDF化する学習用スクリプト
"""

import argparse
import ctypes
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

# 表示スケールが100%以外でも座標がずれないよう、pyautogui等より先に設定する
if sys.platform == "win32":
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

import pyautogui
from PIL import Image, ImageChops, ImageDraw, ImageFont
from fpdf import FPDF

try:
    import config
except ImportError:
    print("[エラー] config.py が見つかりません。")
    sys.exit(1)

try:
    import win32api
    import win32con
    import win32gui
    import win32process
    import win32ui
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

Box = Tuple[int, int, int, int]  # left, top, right, bottom

VK_CODES = {"pagedown": 0x22, "pageup": 0x21, "left": 0x25, "right": 0x27, "space": 0x20, "esc": 0x1B}
EXTENDED_KEYS = {"pagedown", "pageup", "left", "right"}
PW_RENDERFULLCONTENT = 2
WM_MOUSEWHEEL = 0x020A


class KindleError(RuntimeError):
    """Kindleの検出・撮影・ページ送りに失敗した"""


def log(msg: str) -> None:
    if config.VERBOSE:
        print(f"[INFO] {msg}")


# ---------- ウィンドウの検出 ----------

def process_name(hwnd: int) -> str:
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    try:
        handle = win32api.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        try:
            return os.path.basename(win32process.GetModuleFileNameEx(handle, 0)).lower()
        finally:
            win32api.CloseHandle(handle)
    except Exception:
        return ""


def find_kindle_hwnd() -> int:
    """Kindle本体のウィンドウを、プロセス名で探す"""
    if not HAS_WIN32:
        raise KindleError("pywin32 が必要です: pip install pywin32")
    found = []

    def callback(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and process_name(hwnd) in config.KINDLE_PROCESS_NAMES:
            # 最小化中でも元の大きさで比べる
            l, t, r, b = win32gui.GetWindowPlacement(hwnd)[4]
            if r - l > 300 and b - t > 300:
                found.append(((r - l) * (b - t), hwnd))
        return True

    win32gui.EnumWindows(callback, None)
    if not found:
        raise KindleError("Kindle for PC が見つかりません。起動して本を開いてください。")
    hwnd = max(found)[1]
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
        time.sleep(1.0)
    return hwnd


def find_page_box(hwnd: int) -> Optional[Box]:
    """本文の表示領域を、ウィンドウ画像内の座標で返す（ツールバー等を除く）"""
    wl, wt, wr, wb = win32gui.GetWindowRect(hwnd)
    window_area = (wr - wl) * (wb - wt)
    rects = []

    def callback(child, _):
        if win32gui.IsWindowVisible(child):
            rects.append(win32gui.GetWindowRect(child))
        return True

    win32gui.EnumChildWindows(hwnd, callback, None)

    # 入れ子のうち、十分に大きいものの中で一番内側が本文
    big = [r for r in rects if (r[2] - r[0]) * (r[3] - r[1]) >= window_area * 0.35]
    if not big:
        return None
    left, top, right, bottom = min(big, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))

    # 本文の下端に重なっている帯（進捗バー）を除く
    page_h = bottom - top
    for l, t, r, b in rects:
        if l <= left and r >= right and b == bottom and 0 < b - t < page_h * 0.1:
            bottom = min(bottom, t)
    return (left - wl, top - wt, right - wl, bottom - wt)


# ---------- 撮影 ----------

def capture_window(hwnd: int) -> Image.Image:
    """ウィンドウ全体を撮影する。ほかのウィンドウの背面にあっても撮れる"""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    window_dc = win32gui.GetWindowDC(hwnd)
    src_dc = win32ui.CreateDCFromHandle(window_dc)
    mem_dc = src_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(src_dc, width, height)
        mem_dc.SelectObject(bitmap)
        ok = ctypes.windll.user32.PrintWindow(
            hwnd, ctypes.c_void_p(mem_dc.GetSafeHdc()), PW_RENDERFULLCONTENT)
        img = Image.frombuffer("RGB", (width, height), bitmap.GetBitmapBits(True),
                               "raw", "BGRX", 0, 1).copy()
    finally:
        mem_dc.DeleteDC()
        src_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, window_dc)
        win32gui.DeleteObject(bitmap.GetHandle())
    if not ok or img.getbbox() is None:
        raise KindleError("Kindleの画面を撮影できませんでした。")
    return img


def trim_black_bars(img: Image.Image) -> Image.Image:
    """上下左右の黒い余白を切る。黒い余白がなければそのまま返す"""
    mask = img.convert("L").point(lambda v: 255 if v > config.BLACK_THRESHOLD else 0)
    box = mask.getbbox()
    if box is None:
        return img
    w, h = img.size
    if box[2] - box[0] < w * config.MIN_KEEP_RATIO or box[3] - box[1] < h * config.MIN_KEEP_RATIO:
        return img
    return img.crop(box)


def crop_page(shot: Image.Image, page_box: Optional[Box]) -> Image.Image:
    img = shot.crop(page_box) if page_box else shot
    if config.TRIM_BLACK_BARS:
        img = trim_black_bars(img)
    w, h = img.size
    box = (int(w * config.CROP_LEFT_RATIO), int(h * config.CROP_TOP_RATIO),
           int(w * (1 - config.CROP_RIGHT_RATIO)), int(h * (1 - config.CROP_BOTTOM_RATIO)))
    return img.crop(box) if box[0] < box[2] and box[1] < box[3] else img


# ---------- ページ送り ----------

def same_page(a: Image.Image, b: Image.Image, page_box: Optional[Box]) -> bool:
    """本文と、その下の位置表示（Location）を比べる。白紙が続いても位置表示で区別できる"""
    if a.size != b.size:
        return False
    if page_box:
        area = (page_box[0], page_box[1], page_box[2], a.height)
        a, b = a.crop(area), b.crop(area)
    return ImageChops.difference(a, b).getbbox() is None


def post_key(hwnd: int, key: str) -> None:
    """フォーカスを使わず、Kindleのウィンドウへ直接キーを送る"""
    vk = VK_CODES[key]
    lparam = 1 | (win32api.MapVirtualKey(vk, 0) << 16)
    if key in EXTENDED_KEYS:
        lparam |= 1 << 24
    win32gui.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, lparam)
    time.sleep(0.05)
    # KEYUPのビット30・31を立てる（符号付き32bitとして渡す）
    win32gui.PostMessage(hwnd, win32con.WM_KEYUP, vk, ctypes.c_long(lparam | 0xC0000000).value)


def activate_window(hwnd: int) -> bool:
    """前面にする。本当に前面になったかを確かめて返す"""
    def is_front() -> bool:
        time.sleep(config.ACTIVATE_WAIT_SEC)
        return win32gui.GetForegroundWindow() == hwnd

    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    if is_front():
        return True
    # 最小化→復元でWindowsに前面化させる（最大化の状態は保たれる）
    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    time.sleep(0.3)
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    return is_front()


def send_page_turn(hwnd: int, method: str) -> None:
    if method == "post":
        post_key(hwnd, config.PAGE_TURN_KEY)
        return
    if not activate_window(hwnd):
        raise KindleError("Kindleを前面にできないため、キーを送りませんでした。")
    pyautogui.press(config.PAGE_TURN_KEY)


def wait_for_new_page(hwnd: int, before: Image.Image,
                      page_box: Optional[Box]) -> Optional[Image.Image]:
    """画面が変わり、描画が落ち着いたら新しい画像を返す。変わらなければ None"""
    deadline = time.time() + config.PAGE_CHANGE_TIMEOUT_SEC
    last, stable_since = before, time.time()
    while time.time() < deadline:
        time.sleep(0.15)
        shot = capture_window(hwnd)
        if not same_page(shot, last, page_box):
            last, stable_since = shot, time.time()
        elif (time.time() - stable_since >= config.PAGE_STABLE_SEC
              and not same_page(last, before, page_box)):
            return last
    return None if same_page(last, before, page_box) else last


# ---------- Kindleアプリごとの操作 ----------

class ClassicKindle:
    """旧 Kindle for PC（Qt製、%LOCALAPPDATA%\\Amazon\\Kindle）"""

    name = "旧 Kindle for PC"

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        self.method = "foreground" if config.PAGE_TURN_METHOD == "foreground" else "post"

    def page_box(self) -> Optional[Box]:
        return find_page_box(self.hwnd)

    def position(self) -> Optional[Tuple[str, int]]:
        return None

    def hide_toolbar(self) -> bool:
        return False

    def send_next(self) -> None:
        send_page_turn(self.hwnd, self.method)

    def switch_method(self) -> bool:
        if config.PAGE_TURN_METHOD != "auto" or self.method == "foreground":
            return False
        log("背面への送信が効かないため、前面にして送る方式に切り替えます")
        self.method = "foreground"
        return True


class StoreKindle:
    """新 Kindle（Microsoft Store版、WinUI製）

    キー・ホイールは最上位のウィンドウでは無視され、内側の入力用ウィンドウだけが受け取る。
    右綴じの本では PageDown やスペースが「前のページ」になるため、ホイールで送る。
    """

    name = "新 Kindle（Microsoft Store版）"
    INPUT_CLASS = "InputSiteWindowClass"
    TOOLBAR_ID = "aaMenuButton"
    FOOTER_ID = "FooterLabelText"
    DOCUMENT_TYPE = 50030

    def __init__(self, hwnd: int, input_hwnd: int):
        self.hwnd = hwnd
        self.input_hwnd = input_hwnd
        self.wheel = -120  # 下へ1目盛り = 次のページ
        try:
            import comtypes.client
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as uia
        except ImportError:
            raise KindleError("新しいKindleには comtypes が必要です: pip install comtypes")
        self.uia = uia
        self.automation = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=uia.IUIAutomation)

    def _find(self, prop: int, value):
        """画面の部品を1つ探す。なければ None"""
        try:
            root = self.automation.ElementFromHandle(self.hwnd)
            found = root.FindFirst(self.uia.TreeScope_Descendants,
                                   self.automation.CreatePropertyCondition(prop, value))
            return found if found else None
        except Exception:
            return None  # 描画の途中で部品が消えた

    def page_box(self) -> Optional[Box]:
        doc = self._find(self.uia.UIA_ControlTypePropertyId, self.DOCUMENT_TYPE)
        if doc is None:
            raise KindleError("本が開かれていません。Kindleで本を開いてください。")
        rect = doc.CurrentBoundingRectangle
        left, top, _, _ = win32gui.GetWindowRect(self.hwnd)
        # 右端にはページと関係のない白い縦線が出るため、数ピクセル内側を使う
        return (rect.left - left, rect.top - top, rect.right - left - 4, rect.bottom - top)

    def position(self) -> Optional[Tuple[str, int]]:
        """「ページ4/527」を ("ページ/527", 4) にする。表紙などで表示がなければ None"""
        label = self._find(self.uia.UIA_AutomationIdPropertyId, self.FOOTER_ID)
        match = re.match(r"\s*(\D*?)\s*([\d,]+)\D+([\d,]+)", label.CurrentName) if label else None
        if not match:
            return None
        return f"{match[1]}/{match[3]}", int(match[2].replace(",", ""))

    def hide_toolbar(self) -> bool:
        """本文に重なるツールバーが出ていれば消す。消したら True"""
        if self._find(self.uia.UIA_AutomationIdPropertyId, self.TOOLBAR_ID) is None:
            return False
        post_key(self.input_hwnd, "esc")
        time.sleep(1.0)
        return True

    def send_next(self) -> None:
        left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)
        x, y = (left + right) // 2, (top + bottom) // 2
        win32gui.PostMessage(self.input_hwnd, WM_MOUSEWHEEL,
                             (self.wheel & 0xFFFF) << 16,
                             ctypes.c_long(((y & 0xFFFF) << 16) | (x & 0xFFFF)).value)

    def switch_method(self) -> bool:
        """送る向きを逆にする（1回だけ）"""
        if self.wheel > 0:
            return False
        log("ページ送りの向きを逆にします")
        self.wheel = 120
        return True


def open_kindle():
    """起動中のKindleに合った操作クラスを返す"""
    hwnd = find_kindle_hwnd()
    inputs = []

    def callback(child, _):
        if win32gui.GetClassName(child) == StoreKindle.INPUT_CLASS:
            inputs.append(child)
        return True

    win32gui.EnumChildWindows(hwnd, callback, None)
    return StoreKindle(hwnd, inputs[0]) if inputs else ClassicKindle(hwnd)


def turn_page(kindle, before: Image.Image, page_box: Optional[Box]) -> Optional[Image.Image]:
    """ページを送って新しい画面を返す。送り直しても変わらなければ None"""
    for attempt in range(1 + config.PAGE_TURN_RETRIES):
        kindle.send_next()
        shot = wait_for_new_page(kindle.hwnd, before, page_box)
        # 途中でツールバーが出ただけなら「めくれた」と数えない
        if shot is not None and kindle.hide_toolbar():
            shot = capture_window(kindle.hwnd)
            if same_page(shot, before, page_box):
                shot = None
        if shot is not None:
            return shot
        log(f"画面が変わりません（{attempt + 1}回目）")
    return None


def next_page(kindle, before: Image.Image, page_box: Optional[Box],
              is_first: bool) -> Optional[Image.Image]:
    """次のページへ進む。逆に戻ってしまったら向きを直す。進めなければ None"""
    old = kindle.position()
    shot = turn_page(kindle, before, page_box)
    if shot is None:
        if not (is_first and kindle.switch_method()):
            return None
        shot = turn_page(kindle, before, page_box)
        if shot is None:
            return None

    new = kindle.position()
    if old and new and old[0] == new[0] and new[1] < old[1]:
        if not (is_first and kindle.switch_method()):
            return None
        back = turn_page(kindle, shot, page_box)  # 元のページに戻る
        return turn_page(kindle, back, page_box) if back is not None else None
    return shot


def create_dummy_image(page_num: int) -> Image.Image:
    img = Image.new("RGB", (config.DUMMY_IMAGE_WIDTH, config.DUMMY_IMAGE_HEIGHT), color=(240, 240, 235))
    draw = ImageDraw.Draw(img)
    margin = 40
    draw.rectangle([margin, margin, config.DUMMY_IMAGE_WIDTH - margin, config.DUMMY_IMAGE_HEIGHT - margin], outline=(80, 80, 80), width=3)
    text = f"Test Page {page_num}\n\nKindle Capture Simulation"
    try:
        font = ImageFont.truetype("arial.ttf", 48)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.multiline_textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (config.DUMMY_IMAGE_WIDTH - text_w) // 2
    y = (config.DUMMY_IMAGE_HEIGHT - text_h) // 2
    draw.multiline_text((x, y), text, fill=(40, 40, 40), font=font, align="center")
    return img


def images_to_pdf(image_paths: List[Path], output_pdf: Path) -> None:
    if not image_paths:
        raise ValueError("結合する画像がありません")
    pdf = FPDF(unit="mm", format=(config.PDF_PAGE_WIDTH_MM, config.PDF_PAGE_HEIGHT_MM))
    pdf.set_auto_page_break(auto=False)
    for i, img_path in enumerate(image_paths, 1):
        try:
            with Image.open(img_path) as img:
                if img.mode != "RGB":
                    img = img.convert("RGB")
                temp_jpeg = img_path.with_suffix(".tmp.jpg")
                img.save(temp_jpeg, "JPEG", quality=config.JPEG_QUALITY, optimize=True)
                img_w, img_h = img.size
                page_w = config.PDF_PAGE_WIDTH_MM
                page_h = config.PDF_PAGE_HEIGHT_MM
                landscape = img_w > img_h  # 見開きは横向きのページにする
                if landscape:
                    page_w, page_h = page_h, page_w
                margin = 5
                usable_w = page_w - 2 * margin
                usable_h = page_h - 2 * margin
                ratio = min(usable_w / img_w, usable_h / img_h)
                display_w = img_w * ratio
                display_h = img_h * ratio
                x = (page_w - display_w) / 2
                y = (page_h - display_h) / 2
                pdf.add_page(orientation="L" if landscape else "P")
                pdf.image(str(temp_jpeg), x=x, y=y, w=display_w, h=display_h)
                temp_jpeg.unlink(missing_ok=True)
            log(f"PDFページ追加: {i}/{len(image_paths)}")
        except Exception as e:
            print(f"[エラー] PDF変換失敗 ({img_path.name}): {e}")
    pdf.output(str(output_pdf))
    log(f"PDF保存完了: {output_pdf}")


def new_temp_dir() -> Path:
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    return temp_dir


def save_page(img: Image.Image, number: int, image_paths: List[Path]) -> None:
    path = Path(config.TEMP_IMAGE_DIR) / f"page_{number:04d}.png"
    img.save(path)
    image_paths.append(path)
    log(f"キャプチャ完了: {path.name} {img.size[0]}x{img.size[1]}")


def finish(image_paths: List[Path], output_pdf: Path) -> None:
    if not image_paths:
        print("キャプチャ画像がありません")
        return
    images_to_pdf(image_paths, output_pdf)
    print(f"\n[完了] {output_pdf} ({len(image_paths)}ページ)")


def run_test_mode(pages: int, output_pdf: Path) -> None:
    log("=== テストモード ===")
    new_temp_dir()
    image_paths: List[Path] = []
    for i in range(1, pages + 1):
        save_page(create_dummy_image(i), i, image_paths)
    finish(image_paths, output_pdf)


def run_manual_mode(pages: int, output_pdf: Path) -> None:
    log("=== 手動モード ===")
    print("\nEnter = キャプチャ / q = 終了")
    new_temp_dir()
    image_paths: List[Path] = []
    while len(image_paths) < pages:
        if input(f"[{len(image_paths) + 1}/{pages}] > ").strip().lower() == "q":
            break
        try:
            kindle = open_kindle()
            kindle.hide_toolbar()
            img = crop_page(capture_window(kindle.hwnd), kindle.page_box())
            save_page(img, len(image_paths) + 1, image_paths)
        except Exception as e:
            print(f"[エラー] {e}")
    finish(image_paths, output_pdf)


def run_auto_mode(pages: int, output_pdf: Path) -> None:
    log("=== 自動モード ===")
    kindle = open_kindle()
    log(f"Kindleを検出: {kindle.name}")
    print(f"\n今開いているページから最大 {pages} ページを撮影します（Ctrl+C で中断）。")
    if isinstance(kindle, StoreKindle) or config.PAGE_TURN_METHOD != "foreground":
        print("Kindleは背面のままで構いません。最小化だけはしないでください。")

    new_temp_dir()
    image_paths: List[Path] = []

    try:
        kindle.hide_toolbar()
        page_box = kindle.page_box()
        if page_box is None:
            print("[警告] 本文の領域を検出できません。ウィンドウ全体を撮影します。")
        shot = capture_window(kindle.hwnd)
        save_page(crop_page(shot, page_box), 1, image_paths)

        while len(image_paths) < pages:
            # ウィンドウの大きさやツールバーの表示が途中で変わっても追従する
            kindle.hide_toolbar()
            page_box = kindle.page_box()
            shot = capture_window(kindle.hwnd)
            new_shot = next_page(kindle, shot, page_box, is_first=len(image_paths) == 1)
            if new_shot is None:
                print("[情報] ページが進まないため終了します（本の終わり、またはダイアログ表示中）")
                break
            save_page(crop_page(new_shot, page_box), len(image_paths) + 1, image_paths)
    except KeyboardInterrupt:
        print("\n[中断] ここまでの分をPDFにします")
    except Exception as e:
        print(f"[エラー] {e} ここまでの分をPDFにします")

    finish(image_paths, output_pdf)


def cleanup_temp_images() -> None:
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    if temp_dir.exists():
        for f in temp_dir.glob("page_*"):
            try:
                f.unlink()
            except Exception:
                pass
        try:
            temp_dir.rmdir()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Kindle画面キャプチャ→PDF")
    parser.add_argument("--mode", choices=["test", "manual", "auto"], default="test")
    parser.add_argument("--pages", type=int, default=5)
    parser.add_argument("--output", type=str, default="kindle_capture.pdf")
    parser.add_argument("--no-cleanup", action="store_true")
    args = parser.parse_args()

    if args.pages < 1:
        print("--pages は1以上")
        sys.exit(1)

    output_pdf = Path(args.output)
    if output_pdf.suffix.lower() != ".pdf":
        output_pdf = output_pdf.with_suffix(".pdf")

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.05

    try:
        if args.mode == "test":
            run_test_mode(args.pages, output_pdf)
        elif args.mode == "manual":
            run_manual_mode(args.pages, output_pdf)
        elif args.mode == "auto":
            run_auto_mode(args.pages, output_pdf)
        # PDFの作成に失敗したときは、撮影した画像を残す
        if not args.no_cleanup:
            cleanup_temp_images()
    except KeyboardInterrupt:
        print("\n中断しました")
    except Exception as e:
        print(f"[致命的エラー] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
