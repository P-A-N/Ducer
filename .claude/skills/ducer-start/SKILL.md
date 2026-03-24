---
name: ducer-start
description: .ducerファイルからducerセッションを開始する。例: /ducer-start examples/game_of_life.ducer /path/to/project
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

ファイルを読み込み、`project` セクションから以下を確認する:
- プロジェクト名
- プラットフォーム（ios, macos, web等）
- 言語・フレームワーク
- IDE（`session.ide`）

### 4. IDEでプロジェクト作成をユーザーに依頼

ユーザーにIDE（Xcode等）で新規プロジェクトを作成してもらう。
`speak` ツールで音声案内しながら以下を伝える:

- 「まず、{IDE}で新しいプロジェクトを作成してください」
- プラットフォーム・テンプレートの指定（例: iOS App, SwiftUI）
- プロジェクト名の指定
- 保存先の指定（第2引数があればそのパス、なければユーザーに任せる）
- 「作成が終わったら、プロジェクトのソースファイルがあるディレクトリのパスを教えてください」

**ユーザーの応答を待つ。**

### 5. プロジェクトディレクトリの確認

- 第2引数で指定済みの場合: そのパスを使う
- ユーザーが教えてくれた場合: そのパスを使う

ディレクトリが存在しない場合はエラーを表示して終了。

### 6. セッション開始

`load_project` MCPツールを呼び出す:

```
load_project(
  spec_path=<.ducerファイルの絶対パス>,
  project_root=<プロジェクトディレクトリの絶対パス>
)
```

### 7. 結果の報告

- 成功: プロジェクト名、ステップ数、gotchasの有無を報告し、「`/step` で最初のステップを開始できます」と案内する
- resumed: 既存セッションが再開された旨を報告
- エラー: エラー内容を表示
