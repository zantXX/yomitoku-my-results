import json
import os
import pathlib
import sys
import re
from PIL import Image, ImageDraw, ImageFont
from pdf2image import convert_from_path

# ==========================================
# 設定: WindowsでPopplerのパスが通っていない場合
# ここに bin フォルダへのフルパスを指定してください
# 例: POPPLER_PATH = r"C:\Software\poppler-24.02.0\Library\bin"
POPPLER_PATH = r"C:\Program Files\poppler-25.11.0\Library\bin"
# ==========================================

def get_japanese_font(size):
    """OSに合わせて日本語フォントを読み込む"""
    font_paths = {
        "win32": ["C:\\Windows\\Fonts\\meiryo.ttc", "C:\\Windows\\Fonts\\msgothic.ttc"],
        "darwin": ["/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"],
        "linux": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"]
    }
    current_os = sys.platform
    for path in font_paths.get(current_os, []):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except IOError:
                continue
    return ImageFont.load_default()

def fix_image_orientation(pil_image, json_width, json_height):
    """
    JSONの縦横比と画像の縦横比が食い違っている場合、画像を回転させる関数
    """
    img_width, img_height = pil_image.size
    
    # JSONが縦長 (Height > Width) かどうか
    is_json_portrait = json_height > json_width
    # 画像が縦長 (Height > Width) かどうか
    is_img_portrait = img_height > img_width

    # 向きが不一致なら回転させる
    if is_json_portrait != is_img_portrait:
        print(f"  -> 向きの不一致を検出: 画像({img_width}x{img_height}) / JSON({json_width}x{json_height})")
        print("  -> 画像を-90度回転させてJSONに合わせます。")
        pil_image = pil_image.rotate(-90, expand=True)
        
    return pil_image

def parse_azure_polygon(line_data):
    """
    AzureのJSONから座標リスト(Polygon)を抽出する。
    形式1: "polygon": [x1, y1, x2, y2...] (Document Intelligence)
    形式2: "source": "D(page, x1, y1, x2, y2...)" (Content Understanding)
    """
    # パターン1: polygon配列が直接ある場合
    if "polygon" in line_data and line_data["polygon"]:
        return line_data["polygon"]
    
    # パターン2: source文字列の中に座標がある場合 ("D(1, 0.5, 0.4, ...)")
    if "source" in line_data and isinstance(line_data["source"], str):
        src = line_data["source"]
        # "D(" で始まり、数字とカンマが続くパターン
        if src.startswith("D("):
            try:
                # "D(1, x, y...)" -> "1, x, y..." -> split -> [1, x, y...]
                content = src[2:-1] # Remove "D(" and ")"
                values = [float(v) for v in content.split(',')]
                
                # 先頭のページ番号を除去して座標だけ返す
                if len(values) >= 9: # page + 8 coords
                    return values[1:] 
            except ValueError:
                pass
                
    return []

def load_azure_json(json_path):
    """
    異なるAzureサービスのJSON構造を吸収して、ページ情報のリストを返す
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        # パターン1: Azure Document Intelligence (prebuilt-layoutなど)
        # 構造: analyzeResult -> pages
        if "analyzeResult" in data and "pages" in data["analyzeResult"]:
            return data["analyzeResult"]["pages"]
            
        # パターン2: Azure AI Content Understanding
        # 構造: result -> contents -> [0] -> pages
        if "result" in data and "contents" in data["result"]:
            contents = data["result"]["contents"]
            if len(contents) > 0 and "pages" in contents[0]:
                return contents[0]["pages"]
                
        # 該当なし
        print("警告: 対応しているAzure JSON形式(Document Intelligence / Content Understanding)ではありません。")
        return []
        
    except Exception as e:
        print(f"JSON読み込みエラー: {e}")
        return []

def draw_overlay_on_image(pil_image, page_data):
    """
    1枚のPIL画像に対し、JSONのページデータ(page_data)を使って描画を行うヘルパー関数
    """
    # 1. JSON上のサイズ（インチまたはピクセル）を取得
    json_width = page_data.get('width', 0)
    json_height = page_data.get('height', 0)
    
    if json_width == 0 or json_height == 0:
        print("  -> 警告: JSONのwidth/heightが0です。描画をスキップします。")
        return pil_image

    # 2. 画像の向きをJSONに合わせる
    pil_image = fix_image_orientation(pil_image, json_width, json_height)

    # 3. 描画準備
    draw = ImageDraw.Draw(pil_image)
    img_width, img_height = pil_image.size
    
    # 座標変換レート (Pixel / JSON単位)
    scale_x = img_width / json_width
    scale_y = img_height / json_height
    
    # フォントサイズ計算
    font_size = max(20, int(img_width / 120))
    font = get_japanese_font(font_size)
    
    # 行データの取得
    ocr_lines = page_data.get('lines', [])
    
    for line in ocr_lines:
        text = line.get("content", "")
        # 共通関数でポリゴンを取得
        polygon = parse_azure_polygon(line)
        
        if len(polygon) >= 8:
            # 座標変換 (JSON単位 -> Pixel)
            pixel_points = []
            for i in range(0, len(polygon), 2):
                x = polygon[i] * scale_x
                y = polygon[i+1] * scale_y
                pixel_points.append((x, y))
            
            # 枠線描画
            draw.polygon(pixel_points, outline=(0, 255, 0), width=3)
            
            # テキスト描画 (左上座標を使用)
            start_x = pixel_points[0][0]
            start_y = pixel_points[0][1] - font_size
            
            # 画像の上端にはみ出さないように調整
            if start_y < 0:
                start_y = pixel_points[0][1] + 5

            # テキスト背景(白)とテキスト(青)
            text_bbox = draw.textbbox((start_x, start_y), text, font=font)
            draw.rectangle(text_bbox, fill=(255, 255, 255))
            draw.text((start_x, start_y), text, fill=(0, 0, 255), font=font)
            
    return pil_image

def process_document(input_path, json_path, output_prefix):
    """
    入力ファイル(PDF or 画像)とJSONを読み込み、ページごとにOCR結果を描画して保存
    """
    # 1. JSON読み込み (共通関数を使用)
    all_pages_data = load_azure_json(json_path)
    
    if not all_pages_data:
        print("  -> 有効なページデータが見つかりませんでした。スキップします。")
        return

    # 2. 入力ファイルの形式判定と画像化
    file_ext = os.path.splitext(input_path)[1].lower()
    input_images = [] # (page_number, image_obj) のリスト

    try:
        if file_ext == '.pdf':
            print(f"PDFを読み込んでいます: {input_path}")
            # PDFを画像リストに変換
            if POPPLER_PATH and os.path.exists(POPPLER_PATH):
                pil_images = convert_from_path(input_path, dpi=200, poppler_path=POPPLER_PATH)
            else:
                # パス指定がない、または見つからない場合はデフォルト設定で試行
                pil_images = convert_from_path(input_path, dpi=200)
            
            for i, img in enumerate(pil_images):
                input_images.append((i + 1, img)) # ページ番号は1始まり
                
        elif file_ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']:
            print(f"画像を読み込んでいます: {input_path}")
            img = Image.open(input_path).convert("RGB")
            input_images.append((1, img)) # 画像は1ページ目とみなす
        else:
            print("未対応のファイル形式です。PDFまたは画像を指定してください。")
            return
            
    except Exception as e:
        print(f"画像変換/読み込みエラー: {e}")
        if file_ext == '.pdf' and "poppler" in str(e).lower():
            print("ヒント: Popplerがインストールされていないか、パスが通っていない可能性があります。")
        return

    # 3. ページごとの処理ループ
    for page_num, pil_image in input_images:
        # このページ番号に対応するJSONデータを探す
        target_page_data = None
        for p_data in all_pages_data:
            # JSONのページ番号を取得 (キーがなければ 1ページ目と仮定)
            p_num = p_data.get('pageNumber', 1)
            if p_num == page_num:
                target_page_data = p_data
                break
        
        if target_page_data:
            print(f"Page {page_num} を処理中...")
            # 描画実行
            result_image = draw_overlay_on_image(pil_image, target_page_data)
            
            # 保存 (ページ番号付き)
            output_filename = f"{output_prefix}_page_{page_num:02d}.jpg"
            result_image.save(output_filename, "JPEG", quality=90)
            print(f"保存完了: {output_filename}")
        else:
            print(f"警告: Page {page_num} に対応するJSONデータが見つかりませんでした。")

# ==========================================
# 実行部分
# ==========================================
if __name__ == "__main__":

    json_data_folder = "results_ContentsUnderstanding/"
    source_data_folder = "data/"
    
    # フォルダの存在確認
    if not os.path.exists(source_data_folder):
        print(f"エラー: データフォルダ '{source_data_folder}' が見つかりません。")
        sys.exit(1)
    if not os.path.exists(json_data_folder):
        print(f"エラー: JSONフォルダ '{json_data_folder}' が見つかりません。")
        sys.exit(1)

    source_file_names = [
        pathlib.Path(f).name for f in os.listdir(source_data_folder) 
        if f.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.pdf'))
    ]

    # ソースファイルに対応するJSONファイルが存在するものだけ処理対象とする
    file_names = []
    print("以下のファイルについてOCR結果の描画を行います:")
    for fn in source_file_names:
        json_path = os.path.join(json_data_folder, fn + ".json")
        if os.path.exists(json_path):
            file_names.append(fn)
            print(" - " + fn)
        else:
            # 拡張子なしのパターンも確認 (test.pdf -> test.json)
            json_path_no_ext = os.path.join(json_data_folder, os.path.splitext(fn)[0] + ".json")
            if os.path.exists(json_path_no_ext):
                print(f" [Skip] {fn} (完全一致する名前のJSONがありません。ファイル名を確認してください)")

    if not file_names:
        print("処理対象のファイルが見つかりませんでした。")
        sys.exit(0)
        
    input("\n準備ができたら Enter キーを押してください...")

    for file_name in file_names:
        # 入力ファイル
        input_file = os.path.join(source_data_folder, file_name)
        
        # OCR結果のJSON
        json_file = os.path.join(json_data_folder, file_name + ".json")
        
        # 出力ファイルの接頭辞
        output_base = os.path.join(json_data_folder, file_name + "_result")

        print(f"\n--- {file_name} の処理を開始 ---")
        if os.path.exists(input_file) and os.path.exists(json_file):
            process_document(input_file, json_file, output_base)
        else:
            print(f"エラー: ファイルが見つかりません。({file_name})")