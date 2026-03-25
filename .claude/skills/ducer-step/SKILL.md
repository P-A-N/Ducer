---
name: ducer-step
description: ducerのステップを操作する。引数なしで次のステップを実行、数字を指定でそのステップに移動（ロールバック含む）。
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Agent, mcp__ducer__start_session, mcp__ducer__set_plan, mcp__ducer__write_step, mcp__ducer__goto_step, mcp__ducer__speak, mcp__ducer__get_session_status, mcp__ducer__revise_plan, mcp__ducer__execute_handoff, mcp__ducer__check_user_code, mcp__ducer__load_project, mcp__ducer__get_step_content, mcp__ducer__replay_step, mcp__ducer__clear_cache, mcp__xcode__xcode
---

# ducer-step: ducerステップ操作

このスキルはducerのステップを操作します。

## 使い方

- `/ducer-step` — 次の未完了ステップを実行
- `/ducer-step N` — ステップNに移動（N以降をロールバックして再実行）
- `/ducer-step 0` — セッション全体をリセット（全ファイル削除、プランクリア）

## 手順

### 引数が `0` の場合: フルリセット

1. `goto_step(0)` を呼び出す
2. 全生成ファイルとプランが削除される
3. `get_session_status` で `has_spec` を確認する
4. **`.ducer`ファイルがある場合（`has_spec: true`）:**
   - `load_project(spec_path, project_root)` で`.ducer`ファイルを読み込む
   - 再設計は行わない（`.ducer`ファイルの定義をそのまま使う）
   - サーバー側がstep.md作成・IDEで開く・ステップ読み上げ・「このステップで良いですか？」の確認を自動で行う
   - ユーザーが承認したら、そのままステップ1の実行に進む（「引数なしの場合」のフローを実行する）
5. **`.ducer`ファイルがない場合:**
   - ユーザーに「リセット完了。新しいプランを設計しますか？」と確認する
   - ユーザーが承認したら `start_session` → プラン設計 → `set_plan` の流れで再開

### 引数が `N`（1以上）の場合: ステップNに移動

1. `get_session_status` で現在の進捗を確認する
2. ステップNが**未完了**（まだそこまで進んでいない）場合:
   - そのステップまで順にスキップせず、現在の次のステップから順に実行する
3. ステップNが**完了済み**（既に通過済み）場合:
   - `goto_step(N)` を呼び出してロールバック
   - ロールバック結果の `files_deleted` を確認する
   - 削除されたファイルの中に、ステップN**より前**で書かれたものがあれば、
     該当する過去ステップを先に `write_step` で再実行する
   - 再実行完了後、ステップNを `write_step` で実行する
4. **ステップ実行後、ユーザーの確認を待つ**（自動的に次のステップに進まない）

### 引数なしの場合: 次のステップを実行

1. `get_session_status` で現在の進捗を確認する
2. `next_step` が存在すれば、そのステップを `write_step` で実行する
3. `next_step` がなければ「全ステップ完了です」と報告する
4. **ステップ実行後、ユーザーの確認を待つ**

## ステップ完了後の検証フロー

1. **ビルド検証**: `buildable=true` のステップでは必ずXcodeビルドを実行して成功を確認する
2. **実行確認依頼**: ビルド成功後、ユーザーに「シミュレータで実行して、実行時エラーがないか確認してください」と伝える
   - コンパイルは通るが実行時にクラッシュするバグ（配列範囲外アクセス等）を検出するため
3. **ユーザーの確認を待つ**: 実行確認の結果を受けてから次のステップに進む

## .ducerファイル連携（.ducerファイルがロードされている場合）

`get_session_status` の結果に `has_spec: true` がある場合、.ducerファイルがロードされている。以下のフローに従う:

### gotchasの確認
1. `next_step_gotchas` に含まれるgotchasを**全て確認**してからコードを書く
2. gotchasの `prevention` に記述された回避策を必ずコードに反映する
3. gotchasはグローバル（プロジェクト全体）とステップ固有の2種類がマージされている

### コード取得と実行（キャッシュ優先）
1. **まずキャッシュを試す**: `replay_step(step_id)` を呼ぶ
   - `status: "replayed"` なら成功。トークン消費ゼロで完了。ビルド検証に進む。
   - `status: "miss"` ならキャッシュなし。以下のフォールバックに進む。
2. `next_step_has_code` が `true` の場合:
   - `get_step_content(step_id)` で.ducerファイルからmode/blocksを取得する
   - 取得した `blocks` と `mode` をそのまま `write_step` に渡す（自分で生成しない）
   - write_step成功時にサーバー側で自動的にキャッシュされる
3. `next_step_has_code` が `false` または `has_spec` がない場合:
   - 通常通りコードを生成し、`blocks` 配列を構築してから `write_step` に渡す
   - gotchasがあれば考慮する
   - description, rationale, completion_criteria を参考にコードを設計する
   - create mode の各 block: `{file, code, narration?, comment?}`
   - edit mode の各 block: `{file, old, new, narration?, comment?}`
   - write_step成功時にサーバー側で自動的にキャッシュされる

## 重要な注意事項

- ステップ実行後は必ず**ユーザーの確認を待つ**こと（自動で次に進まない）
- ducer://guide のコーチングガイド原則に従うこと
- ロールバック後の再実行では、cognitive orderを尊重し、
  削除されたファイルに関わる過去ステップを正しい順序で再実行すること
- **ステップの境界を厳守する**: 過去ステップを再実行する際、そのステップで
  定義されたコードのみを書くこと。後のステップで行う変更を先取りして
  マージしてはいけない。例えばステップ4（パイプライン構築）を再実行する時に
  ステップ8（バッファ転送）の変更を含めると、ステップ8が空になり
  ステップの意味が破綻する。各ステップは独立した差分として維持する。
- **1ステップ = 1ファイル**: ステップが複数ファイルを対象としている場合、
  実行前にステップを分割する。新規ファイル作成と既存ファイル編集を
  同じwrite_stepに混ぜてはいけない（filesとeditsの同時使用は不可）。
