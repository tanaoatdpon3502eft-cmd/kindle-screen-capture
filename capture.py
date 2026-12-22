#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kindleアプリ画面を自動キャプチャしてPDF化する学習用スクリプト

【注意】
- 画面に表示されている内容のスクリーンショットのみ
- DRM回避は一切行わない
- 私的利用限定
"""

import argparse
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import pyautogui
from PIL import Image, ImageDraw, ImageFont
from fpdf import FPDF

try:
    import config
except ImportError:
    print("[エラー] config.py が見つかりません。")
    sys.exit(1)

HAS_WIN32 = False
try:
    import win32gui
    import win32con
    HAS_WIN32 = True
except ImportError:
    pass

try:
    import pygetwindow as gw
    HAS_PYGETWINDOW = True
except ImportError:
    HAS_PYGETWINDOW = False
    print("[警告] pygetwindow が使えません。")

try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False


def log(msg: str) -> None:
    if config.VERBOSE:
        print(f"[INFO] {msg}")


def get_kindle_hwnd() -> Optional[int]:
    """Kindleウィンドウのhwndを取得"""
    if not HAS_WIN32:
        return None
    hwnds = []
    def callback(hwnd, extra):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if config.WINDOW_TITLE_KEYWORD.lower() in title.lower():
                # 大きさでフィルタ（小さいウィンドウを除外）
                try:
                    rect = win32gui.GetWindowRect(hwnd)
                    w = rect[2] - rect[0]
                    h = rect[3] - rect[1]
                    if w > 200 and h > 200:
                        extra.append((hwnd, w * h))
                except Exception:
                    pass
        return True
    win32gui.EnumWindows(callback, hwnds)
    if not hwnds:
        return None
    # 最も大きいものを選択
    hwnds.sort(key=lambda x: x[1], reverse=True)
    return hwnds[0][0]


def force_activate_window(hwnd: int) -> bool:
    """Windowsで強制的にウィンドウを前面にする"""
    if not HAS_WIN32 or not hwnd:
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        win32gui.BringWindowToTop(hwnd)
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(config.ACTIVATE_WAIT_SEC)
        return True
    except Exception as e:
        print(f"[警告] アクティブ化失敗: {e}")
        return False


def find_kindle_window() -> Optional[Tuple[int, int, int, int]]:
    """Kindleウィンドウを検出し、前面にして領域を返す"""
    if not HAS_PYGETWINDOW:
        return None

    try:
        windows = gw.getWindowsWithTitle(config.WINDOW_TITLE_KEYWORD)
        if not windows:
            log("Kindleウィンドウが見つかりませんでした")
            return None

        target = max(windows, key=lambda w: w.width * w.height)
        if target.width <= 100 or target.height <= 100:
            log("検出したウィンドウが小さすぎます")
            return None

        # hwndを取得して強制アクティブ化
        hwnd = None
        if HAS_WIN32:
            if hasattr(target, "_hWnd"):
                hwnd = target._hWnd
            else:
                hwnd = get_kindle_hwnd()
            if hwnd:
                force_activate_window(hwnd)

        if not hwnd:
            try:
                if target.isMinimized:
                    target.restore()
                target.activate()
                time.sleep(config.ACTIVATE_WAIT_SEC)
            except Exception:
                pass

        left = max(0, target.left)
        top = max(0, target.top)
        width = target.width
        height = target.height

        screen_w, screen_h = pyautogui.size()
        if left + width > screen_w:
            width = screen_w - left
        if top + height > screen_h:
            height = screen_h - top

        if width < 100 or height < 100:
            return None

        return (left, top, width, height)

    except Exception as e:
        print(f"[警告] ウィンドウ検出エラー: {e}")
        return None


def ensure_kindle_active() -> None:
    """ページ送り前にKindleを必ず前面にする"""
    if HAS_WIN32:
        hwnd = get_kindle_hwnd()
        if hwnd:
            force_activate_window(hwnd)
            return
    # フォールバック
    find_kindle_window()


def capture_region(region: Optional[Tuple[int, int, int, int]]) -> Image.Image:
    if HAS_MSS:
        with mss.mss() as sct:
            if region is None:
                monitor = sct.monitors[1]
                shot = sct.grab(monitor)
            else:
                left, top, width, height = region
                monitor = {"left": int(left), "top": int(top), "width": int(width), "height": int(height)}
                shot = sct.grab(monitor)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            return img
    else:
        if region is None:
            return pyautogui.screenshot()
        left, top, width, height = region
        return pyautogui.screenshot(region=(left, top, width, height))


def crop_image(img: Image.Image) -> Image.Image:
    w, h = img.size
    left = int(w * config.CROP_LEFT_RATIO)
    top = int(h * config.CROP_TOP_RATIO)
    right = int(w * (1.0 - config.CROP_RIGHT_RATIO))
    bottom = int(h * (1.0 - config.CROP_BOTTOM_RATIO))
    if left >= right or top >= bottom:
        return img
    return img.crop((left, top, right, bottom))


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


def send_page_turn() -> None:
    """ページ送り（必ず前面化してから送信）"""
    ensure_kindle_active()
    try:
        pyautogui.press(config.PAGE_TURN_KEY)
    except Exception as e:
        print(f"[警告] キー送信失敗: {e}")


def images_to_pdf(image_paths: List[Path], output_pdf: Path) -> None:
    if not image_paths:
        raise ValueError("結合する画像がありません")
    pdf = FPDF(unit="mm", format="A4")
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
                margin = 5
                usable_w = page_w - 2 * margin
                usable_h = page_h - 2 * margin
                ratio = min(usable_w / img_w, usable_h / img_h)
                display_w = img_w * ratio
                display_h = img_h * ratio
                x = (page_w - display_w) / 2
                y = (page_h - display_h) / 2
                pdf.add_page()
                pdf.image(str(temp_jpeg), x=x, y=y, w=display_w, h=display_h)
                temp_jpeg.unlink(missing_ok=True)
            log(f"PDFページ追加: {i}/{len(image_paths)}")
        except Exception as e:
            print(f"[エラー] PDF変換失敗 ({img_path.name}): {e}")
    pdf.output(str(output_pdf))
    log(f"PDF保存完了: {output_pdf}")


def run_test_mode(pages: int, output_pdf: Path) -> None:
    log("=== テストモード ===")
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []
    for i in range(1, pages + 1):
        img = create_dummy_image(i)
        img = crop_image(img)
        path = temp_dir / f"page_{i:04d}.png"
        img.save(path)
        image_paths.append(path)
    images_to_pdf(image_paths, output_pdf)
    print(f"\n[完了] {output_pdf}")


def run_manual_mode(pages: int, output_pdf: Path) -> None:
    log("=== 手動モード ===")
    print("\n【操作方法】")
    print("  Enter → 現在の画面をキャプチャ")
    print("  q     → 終了してPDF作成")
    print("-" * 40)

    region = find_kindle_window()
    if not region:
        print("[!] Kindleウィンドウが検出できません。フルスクリーンで撮影します。")

    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []
    count = 0

    while count < pages:
        user_input = input(f"[{count+1}/{pages}] Enter=キャプチャ / q=終了 > ").strip().lower()
        if user_input == "q":
            break
        try:
            region = find_kindle_window() or region
            img = capture_region(region)
            img = crop_image(img)
            path = temp_dir / f"page_{count+1:04d}.png"
            img.save(path)
            image_paths.append(path)
            count += 1
            log(f"キャプチャ完了: {path.name}")
        except Exception as e:
            print(f"[エラー] {e}")

    if image_paths:
        images_to_pdf(image_paths, output_pdf)
        print(f"\n[完了] {output_pdf} ({len(image_paths)}ページ)")
    else:
        print("[情報] キャプチャされた画像がありません")


def run_auto_mode(pages: int, output_pdf: Path) -> None:
    log("=== 自動モード ===")
    print(f"\n{pages} ページを自動キャプチャします。")
    print("▶ Kindleアプリを開いて、キャプチャしたいページを表示しておいてください。")
    print("▶ 5秒後にKindleウィンドウを前面にして撮影を開始します。")
    print("   (ターミナルはそのままでOKです)")
    time.sleep(5)

    region = find_kindle_window()
    if not region:
        print("[!] Kindleウィンドウが検出できませんでした。フルスクリーンで撮影します。")
        time.sleep(2)

    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []

    for i in range(1, pages + 1):
        try:
            # 毎回アクティブ化（重要）
            region = find_kindle_window() or region

            img = capture_region(region)
            img = crop_image(img)
            path = temp_dir / f"page_{i:04d}.png"
            img.save(path)
            image_paths.append(path)
            log(f"キャプチャ完了: {path.name} ({i}/{pages})")

            if i < pages:
                # ページ送り前に必ず前面化
                send_page_turn()
                time.sleep(config.DRAW_WAIT_SEC)

        except KeyboardInterrupt:
            print("\n[中断] Ctrl+C で中断されました")
            break
        except Exception as e:
            print(f"[エラー] ページ {i}: {e}")
            continue

    if image_paths:
        images_to_pdf(image_paths, output_pdf)
        print(f"\n[完了] {output_pdf} ({len(image_paths)}ページ)")
    else:
        print("[情報] キャプチャされた画像がありません")


def cleanup_temp_images() -> None:
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    if temp_dir.exists():
        for f in temp_dir.glob("*"):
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
    except KeyboardInterrupt:
        print("\n中断しました")
    except Exception as e:
        print(f"[致命的エラー] {e}")
        sys.exit(1)
    finally:
        if not args.no_cleanup:
            cleanup_temp_images()


if __name__ == "__main__":
    main()
