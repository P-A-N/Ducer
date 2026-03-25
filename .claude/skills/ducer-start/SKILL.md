---
name: ducer-start
description: .ducerファイルからducerセッションを開始する。例: /ducer-start examples/game_of_life.ducer [/path/to/project]
allowed-tools: Bash, Read, Glob, mcp__ducer__load_project, mcp__ducer__get_session_status, mcp__ducer__speak, AskUserQuestion
---

# ducer-start: .ducerファイルからセッション開始

## 使い方

```
/ducer-start <.ducerファイルパス> [プロジェクトディレクトリ]
```

## 手順

### 1. 引数の解析

引数を空白で分割する:
- 第1引数: .ducerファイルパス（必須）
- 第2引数: プロジェクトディレクトリ（省略可能）

### 2. .ducerファイルの存在確認

ファイルパスが相対パスの場合、ducerリポジトリルート（`/Volumes/horristicSSD2T/repos/ducer/`）からの相対パスとして解決する。
.yaml/.yml/.jsonファイルも対応可能。

ファイルが存在しない場合はエラーを表示して終了。

### 3. .ducerファイルを読んでプロジェクト情報を把握

ファイルを読み込み、以下を確認する:
- `project` セクション: プロジェクト名、プラットフォーム、言語・フレームワーク
- `session` セクション: IDE、`project_path`の有無

### 4. プロジェクトディレクトリの解決（3段階）

以下の優先順位でプロジェクトディレクトリを決定する:

1. **第2引数が指定されている場合**: そのパスを`project_root`として使う（上書き）
2. **`.ducer`ファイルに`session.project_path`がある場合**: `load_project`に`project_root`を渡さず、サーバー側で`.ducer`ファイルからの相対パスとして自動解決させる
3. **どちらもない場合**: ユーザーにIDEでプロジェクトを作成してもらい、ソースファイルがあるディレクトリのパスを聞く

### 5. IDEでプロジェクト作成（ステップ4で第3ケースの場合のみ）

ユーザーにIDE（Xcode等）で新規プロジェクトを作成してもらう。
`speak` ツールで音声案内しながら以下を伝える:

- 「まず、{IDE}で新しいプロジェクトを作成してください」
- プラットフォーム・テンプレートの指定（例: iOS App, SwiftUI）
- プロジェクト名の指定
- 「作成が終わったら、プロジェクトのソースファイルがあるディレクトリのパスを教えてください」

**ユーザーの応答を待つ。**

ユーザーからパスを受け取ったら、ディレクトリの存在を確認する。
存在しない場合はエラーを表示して終了。

### 6. セッション開始

`load_project` MCPツールを呼び出す:

- **第2引数またはユーザー指定のパスがある場合**:
  ```
  load_project(
    spec_path=<.ducerファイルの絶対パス>,
    project_root=<プロジェクトディレクトリの絶対パス>
  )
  ```

- **`.ducer`ファイルの`session.project_path`を使う場合**:
  ```
  load_project(
    spec_path=<.ducerファイルの絶対パス>
  )
  ```

### 7. 結果の報告

- 成功: プロジェクト名、ステップ数を報告し、「`/ducer-step` で最初のステップを開始できます」と案内する
- resumed: 既存セッションが再開された旨を報告
- エラー: エラー内容を表示
