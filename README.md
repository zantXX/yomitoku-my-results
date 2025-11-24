# yomitoku-my-results

[yomitoku](https://github.com/kotaro-kinoshita/yomitoku)を使ってみた結果と、そのデータを格納する。

比較として、Azure Doucment intelligenceとAzure Contents Understandingをした結果も載せる。

## yomitokuの実行

```bash
git clone https://github.com/kotaro-kinoshita/yomitoku.git
cd yomitoku
uv sync
uv run yomitoku data -v --figure --figure_letter -o results
```

## Azureの実行結果の可視化

事前準備として、`result_DI_vitual.py`に元データと別のフォルダに解析したjsonファイルを入れて、コードを修正する。


```bash
uv run ./result_DI_vitual.py
```

## LICENSE

yomitokuのライセンスである**CC BY-NC-SA 4.0.**に従う。

YomiToku © 2024 by Kotaro Kinoshita is licensed under CC BY-NC-SA 4.0.
To view a copy of this license, visit: https://creativecommons.org/licenses/by-nc-sa/4.0/