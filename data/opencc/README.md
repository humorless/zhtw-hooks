# OpenCC 原始字表

這個目錄的檔案取自 OpenCC，沒有任何修改。

- 來源 repo：<https://github.com/BYVoid/OpenCC>
- tag：`ver.1.4.2`
- 目錄：`data/dictionary`
- 檔案：`STCharacters.txt`、`TSCharacters.txt`、`TWVariants.txt`
- 授權：Apache-2.0，全文見 `LICENSE`
- Copyright Carbo Kuo and contributors

`scripts/gen_tables.py` 讀取這些檔案，產生 `data/simplified.json` 與 `data/traditional_only.txt`。
