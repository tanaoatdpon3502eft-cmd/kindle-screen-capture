#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kindleアプリ画面を自動キャプチャしてPDF化する学習用スクリプト

【注意】
- 本プログラムは画面に表示されている内容のスクリーンショットを撮るだけです。
- DRM回避・暗号化解除・コンテンツの不正抽出は一切行いません。
- 私的利用（個人のバックアップ）の範囲内でご利用ください。
- 生成したPDFの再配布・公開は禁止です。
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
    print("[エラー] config.py が見つかりません。同じフォルダに配置してください。")
    sys.exit(1)

try:
    import pygetwindow as gw
    HAS_PYGETWINDOW = True
except ImportError:
    HAS_PYGETWINDOW = False
    print("[警告] pygetwindow が利用できません。フルスクリーンキャプチャにフォールバックします。")

try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False
    print("[警告] mss が利用できません。pyautogui のスクリーンショットを使用します。")


def log(msg: str) -> None:
    if config.VERBOSE:
        print(f"[INFO] {msg}")


def find_kindle_window() -> Optional[Tuple[int, int, int, int]]:
    if not HAS_PYGETWINDOW:
        return None
    try:
        windows = gw.getWindowsWithTitle(config.WINDOW_TITLE_KEYWORD)
        if not windows:
            return None
        target = max(windows, key=lambda w: w.width * w.height)
        if target.width <= 0 or target.height <= 0:
            return None
        if target.isMinimized:
            target.restore()
            time.sleep(0.5)
        try:
            target.activate()
        except Exception:
            pass
        time.sleep(0.3)
        return (target.left, target.top, target.width, target.height)
    except Exception as e:
        print(f"[警告] ウィンドウ検出中にエラー: {e}")
        return None


def capture_region(region: Optional[Tuple[int, int, int, int]]) -> Image.Image:
    if HAS_MSS:
        with mss.mss() as sct:
            if region is None:
                monitor = sct.monitors[1]
                shot = sct.grab(monitor)
            else:
                left, top, width, height = region
                monitor = {"left": left, "top": top, "width": width, "height": height}
                shot = sct.grab(monitor)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            return img
    else:
        if region is None:
            return pyautogui.screenshot()
        else:
            left, top, width, height = region
            return pyautogui.screenshot(region=(left, top, width, height))


def crop_image(img: Image.Image) -> Image.Image:
    w, h = img.size
    left = int(w * config.CROP_LEFT_RATIO)
    top = int(h * config.CROP_TOP_RATIO)
    right = int(w * (1.0 - config.CROP_RIGHT_RATIO))
    bottom = int(h * (1.0 - config.CROP_BOTTOM_RATIO))
    if left >= right or top >= bottom:
        print("[警告] トリミング比率が大きすぎます。元画像を返します。")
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
    try:
        pyautogui.press(config.PAGE_TURN_KEY)
    except Exception as e:
        print(f"[警告] キー送信に失敗: {e}")


def images_to_pdf(image_paths: List[Path], output_pdf: Path) -> None:
    if not image_paths:
        raise ValueError("結合する画像がありません。")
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
            print(f"[エラー] 画像のPDF変換に失敗 ({img_path.name}): {e}")
            continue
    pdf.output(str(output_pdf))
    log(f"PDF保存完了: {output_pdf}")


def run_test_mode(pages: int, output_pdf: Path) -> None:
    log("=== テストモード開始 ===")
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []
    for i in range(1, pages + 1):
        img = create_dummy_image(i)
        img = crop_image(img)
        path = temp_dir / f"page_{i:04d}.png"
        img.save(path)
        image_paths.append(path)
        log(f"ダミー画像生成: {path.name}")
    images_to_pdf(image_paths, output_pdf)
    print(f"\n[完了] テストPDFを生成しました → {output_pdf}")


def run_manual_mode(pages: int, output_pdf: Path) -> None:
    log("=== 手動モード開始 ===")
    print("操作方法:")
    print("  Enter → 現在の画面をキャプチャして次へ")
    print("  q     → 終了してPDFを生成")
    print("-" * 40)
    region = find_kindle_window()
    if region:
        log(f"Kindleウィンドウを検出: {region}")
    else:
        log("Kindleウィンドウ未検出 → フルスクリーンでキャプチャします")
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []
    count = 0
    while count < pages:
        user_input = input(f"[{count + 1}/{pages}] Enterでキャプチャ / qで終了 > ").strip().lower()
        if user_input == "q":
            break
        try:
            img = capture_region(region)
            img = crop_image(img)
            path = temp_dir / f"page_{count + 1:04d}.png"
            img.save(path)
            image_paths.append(path)
            count += 1
            log(f"キャプチャ完了: {path.name}")
        except Exception as e:
            print(f"[エラー] キャプチャ失敗: {e}")
    if image_paths:
        images_to_pdf(image_paths, output_pdf)
        print(f"\n[完了] PDFを生成しました → {output_pdf} （{len(image_paths)}ページ）")
    else:
        print("[情報] キャプチャされた画像がありません。PDFは生成されませんでした。")


def run_auto_mode(pages: int, output_pdf: Path) -> None:
    log("=== 自動モード開始 ===")
    print(f"{pages} ページを自動キャプチャします。")
    print("3秒後に開始します。Kindleアプリを前面にしてください...")
    time.sleep(3)
    region = find_kindle_window()
    if region:
        log(f"Kindleウィンドウを検出: {region}")
    else:
        log("Kindleウィンドウ未検出 → フルスクリーンでキャプチャします")
        print("[注意] フルスクリーンになるため、他のウィンドウが写り込む可能性があります。")
    temp_dir = Path(config.TEMP_IMAGE_DIR)
    temp_dir.mkdir(exist_ok=True)
    image_paths = []
    for i in range(1, pages + 1):
        try:
            img = capture_region(region)
            img = crop_image(img)
            path = temp_dir / f"page_{i:04d}.png"
            img.save(path)
            image_paths.append(path)
            log(f"キャプチャ完了: {path.name} ({i}/{pages})")
            if i < pages:
                send_page_turn()
                time.sleep(config.DRAW_WAIT_SEC)
                time.sleep(config.CAPTURE_INTERVAL_SEC)
        except KeyboardInterrupt:
            print("\n[中断] ユーザーにより中断されました。")
            break
        except Exception as e:
            print(f"[エラー] ページ {i} の処理中に失敗: {e}")
            continue
    if image_paths:
        images_to_pdf(image_paths, output_pdf)
        print(f"\n[完了] PDFを生成しました → {output_pdf} （{len(image_paths)}ページ）")
    else:
        print("[情報] キャプチャされた画像がありません。PDFは生成されませんでした。")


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
    parser = argparse.ArgumentParser(
        description="Kindleアプリの画面をキャプチャしてPDF化する学習用ツール",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  python capture.py --mode test --pages 5 --output test.pdf
  python capture.py --mode manual --pages 20 --output mybook.pdf
  python capture.py --mode auto --pages 50 --output mybook.pdf
        """,
    )
    parser.add_argument("--mode", choices=["test", "manual", "auto"], default="test", help="動作モード")
    parser.add_argument("--pages", type=int, default=5, help="キャプチャするページ数")
    parser.add_argument("--output", type=str, default="kindle_capture.pdf", help="出力PDFファイル名")
    parser.add_argument("--no-cleanup", action="store_true", help="一時画像フォルダを削除しない")
    args = parser.parse_args()
    if args.pages < 1:
        print("[エラー] --pages は 1 以上を指定してください。")
        sys.exit(1)
    output_pdf = Path(args.output)
    if output_pdf.suffix.lower() != ".pdf":
        output_pdf = output_pdf.with_suffix(".pdf")
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.1
    try:
        if args.mode == "test":
            run_test_mode(args.pages, output_pdf)
        elif args.mode == "manual":
            run_manual_mode(args.pages, output_pdf)
        elif args.mode == "auto":
            run_auto_mode(args.pages, output_pdf)
    except KeyboardInterrupt:
        print("\n[中断] 処理を中断しました。")
    except Exception as e:
        print(f"[致命的エラー] {e}")
        sys.exit(1)
    finally:
        if not args.no_cleanup:
            cleanup_temp_images()
            log("一時ファイルを削除しました。")


if __name__ == "__main__":
    main()
