---
name: gotchas
description: 修正した問題をgotchasに取り込む。引数なしで直前の修正を対象、引数ありでその内容を対象。
allowed-tools: Read, Edit, Glob, Grep, mcp__ducer__get_session_status
---

# gotchas: 修正内容をgotchasに取り込む

修正した問題を`.ducer`ファイルのgotchasセクションに記録し、再発を防止する。

## 使い方

```
/gotchas              — 直前の修正内容をgotchasに取り込む
/gotchas <説明>       — 指定した内容をgotchasに取り込む
```

## 手順

### 1. 対象の特定

- 引数なし: 直前のwrite_stepや手動修正で解決した問題を対象とする
- 引数あり: 引数の内容を対象とする

### 2. gotchaの構造化

以下の4項目を整理する:
- **problem**: 何が起きたか（1行で簡潔に）
- **cause**: なぜ起きたか（根本原因）
- **prevention**: どうすれば防げるか（具体的な対策）
- **scope**: どの範囲に影響するか

### 3. .ducerファイルの特定

`get_session_status`で現在のセッションを確認し、`.ducer`ファイルのパスを特定する。
セッションがない場合は、`examples/`ディレクトリから該当する`.ducer`ファイルを探す。

### 4. 重複チェック

`.ducer`ファイルの既存gotchasを読み、同じ問題が既に記録されていないか確認する。
既にある場合は更新、なければ追加する。

### 5. gotchasセクションに追記

`.ducer`ファイルのトップレベル`gotchas:`セクションに追加する（ステップ固有のgotchasではなく、グローバルgotchas）。

フォーマット:
```yaml
  - problem: <問題の簡潔な説明>
    cause: >
      <根本原因の説明>
    prevention: >
      <具体的な対策>
    scope: <影響範囲>
```

### 6. 結果の報告

追加したgotchaの内容を簡潔に報告する。

## 注意事項

- gotchasはプロジェクト固有の知見。一般的なプログラミングの知識ではなく、このプロジェクトで実際に遭遇した問題のみ記録する
- preventionは具体的に。「注意する」ではなく、具体的なコード・設定・手順を書く
- scopeは影響範囲を明確に。どのファイル・どの処理で注意が必要かを書く
