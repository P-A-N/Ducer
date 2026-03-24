---
name: step
description: ducerのステップを操作する。引数なしで次のステップを実行、数字を指定でそのステップに移動（ロールバック含む）。
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Agent, mcp__ducer__start_session, mcp__ducer__set_plan, mcp__ducer__write_step, mcp__ducer__goto_step, mcp__ducer__speak, mcp__ducer__get_session_status, mcp__ducer__revise_plan, mcp__ducer__execute_handoff, mcp__ducer__check_user_code, mcp__xcode__xcode
---

# step: ducerステップ操作

このスキルはducerのステップを操作します。

## 使い方

- `/step` — 次の未完了ステップを実行
- `/step N` — ステップNに移動（N以降をロールバックして再実行）
- `/step 0` — セッション全体をリセット（全ファイル削除、プランクリア）

## 手順

### 引数が `0` の場合: フルリセット

1. `goto_step(0)` を呼び出す
2. 全生成ファイルとプランが削除される
3. ユーザーに「リセット完了。新しいプランを設計しますか？」と確認する
4. ユーザーが承認したら `start_session` → プラン設計 → `set_plan` の流れで再開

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

## 重要な注意事項

- ステップ実行後は必ず**ユーザーの確認を待つ**こと（自動で次に進まない）
- ducer://guide のコーチングガイド原則に従うこと
- ロールバック後の再実行では、cognitive orderを尊重し、
  削除されたファイルに関わる過去ステップを正しい順序で再実行すること
