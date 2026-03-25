---
name: ducer-redesign
description: .ducerファイルがあるプロジェクトでも強制的にプランを再設計する。.ducerファイルのgotchasは引き継ぐ。
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Agent, mcp__ducer__start_session, mcp__ducer__set_plan, mcp__ducer__goto_step, mcp__ducer__speak, mcp__ducer__get_session_status, mcp__ducer__load_project, mcp__ducer__get_step_content, mcp__ducer__clear_cache
---

# ducer-redesign: プランの強制再設計

`.ducer`ファイルがロードされているプロジェクトでも、プランをゼロから再設計する。
通常の `/ducer-step 0` は `.ducer`ファイルがあればそこからプランを自動復元するが、
このスキルはそれを上書きして新しいプランを設計する。

## 使い方

```
/ducer-redesign
```

## 手順

### 1. セッション状態の確認

`get_session_status` でセッション状態を確認する。セッションがなければエラーを表示して終了。

### 2. .ducerファイルからの情報収集

`.ducer`ファイルがある場合（`has_spec: true`）、再設計の文脈として以下を読み取る:

- **プロジェクト情報**: `.ducer`ファイルの `project` セクション（name, platform, language, frameworks, description, `core_concept`）
- **gotchas**: `next_step_gotchas` から全gotchasを取得し、プラン設計時に考慮する
- **user_owned**: ユーザー担当箇所があればそれも引き継ぐ

`.ducer`ファイルのパスは `get_session_status` の結果にある `spec_path` から取得し、Readツールで読む。

### 3. キャッシュクリアとリセット

1. `clear_cache(spec_path)` でこのプロジェクトのステップキャッシュをクリアする
2. `goto_step(0)` で全ステップをリセットする

### 4. プラン設計

**ゼロからプランを設計する。** 会話中に以前議論したプランや、既存の`.ducer`ファイルのステップ構成を流用してはならない。`ducer://guide` のコーチングガイド原則（特にCognitive OrderingとCore-First Verification）のみを指針にする。

設計時の入力:
- Step 2で収集したプロジェクト情報（`project`セクション、`core_concept`）
- gotchas（該当するものは新プランのステップにも反映する）
- `user_owned`（あれば適切なステップにhandoffとして組み込む）

ユーザーと対話しながらステップ構成を提案し、承認を得る。

### 5. プラン設定

承認後、`set_plan` で新プランを設定する。

### 6. .ducerファイルの更新

`.ducer`ファイルがある場合（`has_spec: true`）、`steps` セクションを新しいプランで上書きする。
- `.ducer`ファイルをReadで読み、`steps:` 以降を新しいステップ定義で置き換える
- `project`, `session`, `scaffolding`, `gotchas` セクションはそのまま維持する
- 各ステップには `id`, `title`, `description`, `rationale`, `purpose`, `owner`, `mode`, `files`, `buildable`, `completion_criteria` を含める
- `blocks`, `code`, `narration`, `comments` は含めない（再設計後はClaude生成）

## 注意事項

- .ducerファイルのgotchasは再設計後も有効（`has_spec: true` が維持されるため）
- .ducerファイルのcodeやnarrationは使わず、新しいステップ構成でコードを生成する
- ユーザーの承認なしにプランを設定しない
