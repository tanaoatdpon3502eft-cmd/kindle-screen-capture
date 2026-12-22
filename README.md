# Kindle Screen Capture to PDF

Kindleアプリの画面を自動キャプチャしてPDF化する学習用プログラムです。

## 注意事項（必ず読んでください）

- **私的利用限定**: 自分で購入したコンテンツの個人的なバックアップ目的のみに使用してください。
- **DRM回避をしない**: 本プログラムは画面に表示されている内容のスクリーンショットを撮るだけです。
- **再配布・公開禁止**: 生成したPDFやキャプチャ画像を第三者に渡したり、インターネット上に公開したりしないでください。

## 必要環境

- Windows 11（Mac/Linuxでも動作可能）
- Python 3.10以上

## インストール

```bash
pip install -r requirements.txt
```

## 使い方

### 1. テストモード（Kindle不要）
```bash
python capture.py --mode test --pages 5 --output test.pdf
```

### 2. 手動モード
```bash
python capture.py --mode manual --pages 30 --output mybook.pdf
```

### 3. 自動モード
```bash
python capture.py --mode auto --pages 50 --output mybook.pdf
```

## パラメータ調整

`config.py` を編集して調整してください。
