---
name: ducer-replay
description: キャッシュからステップ1〜Nまでナレーション付きで連続再生する。引数なしで全ステップ。
allowed-tools: mcp__ducer__get_session_status, mcp__ducer__load_project, mcp__ducer__replay_step, mcp__ducer__get_step_content, mcp__ducer__write_step, mcp__ducer__goto_step
---

# ducer-replay: ステップ連続再生

キャッシュを使って、ステップ1から指定ステップまでナレーション付きで連続再生する。
キャッシュミスのステップは通常の write_step でフォールバック実行し、自動的にキャッシュに保存される。

## 使い方

- `/ducer-replay` — ステップ1から最終ステップまで全て連続再生
- `/ducer-replay N` — ステップ1からステップNまで連続再生

## 手順

### 1. セッション確認

`get_session_status` でセッション状態を確認する。セッションがなければエラー表示して終了。

### 2. ロールバック

`goto_step(1)` で全ステップをステップ1の状態に戻す。

### 3. 再生対象の決定

- 引数Nが指定されている場合: ステップ1〜Nを再生対象とする
- 引数なしの場合: `all_steps` の全ステップを再生対象とする

### 4. 連続再生

再生対象の各ステップについて、順番に以下を実行する:

1. `replay_step(step_id)` を呼ぶ（ナレーションあり = silent省略）
2. `status: "replayed"` なら次のステップへ進む
3. `status: "miss"` の場合:
   - `get_step_content(step_id)` でコード取得
   - `write_step` で実行（ナレーションあり）
   - 自動的にキャッシュに保存される
4. 次のステップへ進む（ユーザー確認は不要、連続再生なので）

### 5. 完了報告

全ステップの再生が完了したら、再生したステップ数とキャッシュヒット/ミスの内訳を報告する。

## 注意事項

- ビルド検証はスキップする（再生モードなので）
- ユーザー確認なしで連続実行する（これが通常の `/ducer-step` との違い）
- handoff ステップ（owner: "handoff"）はスキップする
