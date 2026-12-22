# config.py
# Kindle画面キャプチャ用の設定ファイル

# ========== 基本設定 ==========
WINDOW_TITLE_KEYWORD = "Kindle"
PAGE_TURN_KEY = "right"
DRAW_WAIT_SEC = 1.2
CAPTURE_INTERVAL_SEC = 0.4

# ========== トリミング設定 ==========
CROP_TOP_RATIO = 0.08
CROP_BOTTOM_RATIO = 0.05
CROP_LEFT_RATIO = 0.03
CROP_RIGHT_RATIO = 0.03

# ========== PDF設定 ==========
PDF_PAGE_WIDTH_MM = 210
PDF_PAGE_HEIGHT_MM = 297
JPEG_QUALITY = 75

# ========== テストモード用 ==========
DUMMY_IMAGE_WIDTH = 1200
DUMMY_IMAGE_HEIGHT = 1600

# ========== その他 ==========
TEMP_IMAGE_DIR = "captured_images"
VERBOSE = True

# ウィンドウを前面にする時の待ち時間（秒）
ACTIVATE_WAIT_SEC = 0.8
