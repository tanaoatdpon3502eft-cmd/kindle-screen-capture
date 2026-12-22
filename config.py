# config.py
# Kindle画面キャプチャ用の設定ファイル

# ========== 基本設定 ==========
WINDOW_TITLE_KEYWORD = "Kindle"
PAGE_TURN_KEY = "right"          # "right" / "space" / "pagedown" など
DRAW_WAIT_SEC = 1.5              # ページめくり後の待ち時間（重要）
CAPTURE_INTERVAL_SEC = 0.3

# ========== トリミング設定（黒師対策） ==========
# Kindle for PCは左右に黒い余白が出やすいので大きめに設定
CROP_TOP_RATIO = 0.02
CROP_BOTTOM_RATIO = 0.02
CROP_LEFT_RATIO = 0.18           # 左の黒師用（必要に応じて調整）
CROP_RIGHT_RATIO = 0.18          # 右の黒師用

# ========== PDF設定 ==========
PDF_PAGE_WIDTH_MM = 210
PDF_PAGE_HEIGHT_MM = 297
JPEG_QUALITY = 80

# ========== テストモード用 ==========
DUMMY_IMAGE_WIDTH = 1200
DUMMY_IMAGE_HEIGHT = 1600

# ========== その他 ==========
TEMP_IMAGE_DIR = "captured_images"
VERBOSE = True
ACTIVATE_WAIT_SEC = 0.6          # ウィンドウを前面にした後の待ち
