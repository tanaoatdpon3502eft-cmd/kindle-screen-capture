# config.py

# ========== Kindleの検出 ==========
# タイトルではなくプロセス名で探す（ブラウザやエクスプローラーの誤検出を防ぐ）
KINDLE_PROCESS_NAMES = ("kindle.exe",)

# ========== ページ送り ==========
# 新しいKindle（Microsoft Store版）はホイールで送り、向きも自動で判定するため、
# 次の PAGE_TURN_KEY と PAGE_TURN_METHOD は旧 Kindle for PC でだけ使う。
# "pagedown" は綴じ方向に関係なく「次のページ」。
# "left" / "right" は本の綴じ方向で意味が逆になる（縦書き・右綴じの本は left が「次」）。
PAGE_TURN_KEY = "pagedown"
# "auto"      : 背面のまま送信。最初の1回が効かなければ foreground に切り替える
# "post"      : 背面のまま送信のみ
# "foreground": 前面にしてからキー入力
PAGE_TURN_METHOD = "auto"
PAGE_CHANGE_TIMEOUT_SEC = 6.0   # 画面が変わるのを待つ上限
PAGE_STABLE_SEC = 0.6           # この時間、画面が変わらなければ描画完了とみなす
PAGE_TURN_RETRIES = 2           # 変わらないときに送り直す回数（超えたら本の終わりとみなす）

# ========== トリミング ==========
TRIM_BLACK_BARS = True          # 表紙などの黒い余白を自動で切る
BLACK_THRESHOLD = 16            # この明るさ以下を「黒」とみなす (0-255)
MIN_KEEP_RATIO = 0.2            # 残る幅・高さがこの割合未満なら切らない（真っ黒なページ対策）
# 自動検出のあとにさらに切りたいときだけ設定する（0.02 = 2%）
CROP_TOP_RATIO = 0.0
CROP_BOTTOM_RATIO = 0.0
CROP_LEFT_RATIO = 0.0
CROP_RIGHT_RATIO = 0.0

# ========== PDF ==========
PDF_PAGE_WIDTH_MM = 210
PDF_PAGE_HEIGHT_MM = 297
JPEG_QUALITY = 80

# ========== その他 ==========
DUMMY_IMAGE_WIDTH = 1200
DUMMY_IMAGE_HEIGHT = 1600
TEMP_IMAGE_DIR = "captured_images"
VERBOSE = True
ACTIVATE_WAIT_SEC = 0.5
