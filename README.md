# Kindle Screen Capture to PDF

Kindleアプリの画面を自動キャプチャしてPDF化する学習用プログラムです。

## 注意事項（必ず読んでください）

- **私的利用限定**: 自分で購入したコンテンツの個人的なバックアップ目的のみに使用してください。
- **DRM回避をしない**: 本プログラムは画面に表示されている内容のスクリーンショットを撮るだけです。
- **再配布・公開禁止**: 生成したPDFやキャプチャ画像を第三者に渡したり、インターネット上に公開したりしないでください。

## 必要環境

- Windows 11（Mac/Linuxで動くのはテストモードのみ）
- Python 3.10以上

## インストール

```bash
cd C:\Users\tanao\Python
git clone https://github.com/tanaoatdpon3502eft-cmd/kindle-screen-capture.git
cd kindle-screen-capture
pip install -r requirements.txt
```

## 使い方

### 1. テストモード（まずこれで動作確認）

Kindleがなくても動くか確認できます。

```bash
python capture.py --mode test --pages 5 --output test.pdf
```

### 2. 手動モード（おすすめ・安全）

1ページずつ確認しながらキャプチャします。

```bash
python capture.py --mode manual --pages 50 --output mybook.pdf
```

- Kindleアプリを開いて、キャプチャしたいページを表示しておく
- 実行すると「Enterでキャプチャ / qで終了」と出る
- **Enter** → 今の画面をキャプチャ
- **q** → 終了してPDFを作成

### 3. 自動モード

指定したページ数を自動でめくりながらキャプチャします。

```bash
python capture.py --mode auto --pages 100 --output mybook.pdf
```

- Kindleは背面のままで構いません（最小化はしない）
- 新しいKindle（Microsoft Store版）と旧 Kindle for PC の両方に対応
- ページが進まなくなったら、本の終わりとみなして自動で終了します
- 途中で止めたい場合は **Ctrl + C**

---

## 本全体をキャプチャする方法

現在のプログラムには「本を指定して自動で開く」機能はありません。  
画面キャプチャ方式なので、**あなたが手動で本を開いた状態**からキャプチャを開始する仕組みです。

### 手順

1. Kindleアプリを開く
2. キャプチャしたい本を開く
3. 最初のページ（表紙や本文開始ページ）まで移動する
4. 以下のコマンドを実行する（ページ数は多めに指定）：

```bash
python capture.py --mode auto --pages 300 --output 本の名前.pdf
```

- `--pages` は実際のページ数より多めに指定してください
- 途中で止めたい場合は **Ctrl + C**

### より安全な方法（おすすめ）

自動で一気に取るより、**手動モード**で少しずつ取る方が安定します。

```bash
python capture.py --mode manual --pages 100 --output 本の名前.pdf
```

- Enterを押すたびに1ページキャプチャ
- 途中で確認しながら進められる
- 失敗しても途中から再開しやすい

---

## パラメータ調整

`config.py` を編集して調整してください。

| 設定項目 | 意味 | おすすめ値 |
|---------|------|----------|
| `PAGE_TURN_KEY` | （旧アプリのみ）ページ送りのキー。`pagedown` は綴じ方向に関係なく「次へ」 | `pagedown` |
| `PAGE_TURN_METHOD` | （旧アプリのみ）キーの送り方（`auto` / `post` / `foreground`） | `auto` |
| `PAGE_STABLE_SEC` | 描画完了とみなすまでの静止時間 | 0.6〜1.0 |
| `TRIM_BLACK_BARS` | 表紙などの黒い余白を自動で切る | `True` |
| `CROP_*_RATIO` | 自動検出のあと、さらに切る割合 | 0.0 |
| `JPEG_QUALITY` | PDFの画質（高いほど綺麗・重い） | 70〜85 |

---

## 補足

- 本の「指定」はできません（Kindleのライブラリからタイトルで自動選択する機能はありません）
- DRM回避や内部データへのアクセスは一切していません
- あくまで「今表示されている画面を撮る」方式です
