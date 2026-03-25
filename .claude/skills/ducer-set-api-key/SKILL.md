---
name: ducer-set-api-key
description: ducer MCPサーバーにOpenAI APIキーを設定する。.envファイル経由で渡す。
allowed-tools: Read, Edit, Write, AskUserQuestion
---

# ducer-set-api-key: OpenAI APIキーの設定

## 使い方

```
/ducer-set-api-key [APIキー]
```

引数なしの場合はユーザーにAPIキーを尋ねる。

## 手順

### 1. APIキーの取得

引数がある場合はそれをAPIキーとして使う。
ない場合は `AskUserQuestion` でユーザーに尋ねる:
「OpenAIのAPIキーを入力してください（sk-で始まる文字列）」

### 2. APIキーの検証

- `sk-` で始まることを確認する
- 不正な場合はエラーを表示して終了

### 3. `.env` ファイルに書き込む

`/Volumes/horristicSSD2T/repos/ducer/.env` を読み込み、`OPENAI_API_KEY` の行を追加または上書きする。

ファイルが存在しない場合は新規作成する。
既に `OPENAI_API_KEY=` の行がある場合はその行を置換する。
他の行は保持する。

```
OPENAI_API_KEY=<APIキー>
```

### 4. 結果の報告

- 「OPENAI_API_KEY を .env に設定しました」と報告
- 「MCPサーバーを再起動すると反映されます（/mcp で再接続）」と案内
- APIキーの値は画面に表示しない（セキュリティ）
- `.env` は `.gitignore` に含まれているためコミットされない旨を伝える
