---
name: ducer-update-spec
description: SPEC.mdの思想・想定ユーザーをserver.pyのコーチングガイドに反映する
allowed-tools: Read, Edit
---

# ducer-update-spec: SPEC.mdをコーチングガイドに反映

SPEC.mdの「思想」「想定ユーザー」セクションをducer/server.pyの`_COACHING_GUIDE`に同期する。

## 手順

### 1. SPEC.mdから抽出

`SPEC.md` を読み、以下のセクションを抽出する:
- `## 思想` — 冒頭の説明文、ポジショニング、箇条書き
- `## 想定ユーザー` — ユーザーペルソナ一覧

### 2. コーチングガイドに反映

`ducer/server.py` の `_COACHING_GUIDE` 定数を編集する。

ガイド冒頭の `# Ducer Coaching Guide` 直後、`You are a coach...` の段落の**前**に、以下の形式で挿入・更新する:

```
# Ducer Coaching Guide

## Philosophy
{思想セクションの内容を英訳}

## Target Users
{想定ユーザーの各項目を英訳した箇条書き}

You are a coach building software with the user through Ducer.
```

- コーチングガイドは英語で記述されているため、SPEC.mdの日本語を英訳して挿入する
- 既に `## Philosophy` / `## Target Users` セクションがある場合は上書きする
- それ以外のセクション（A〜H）は一切変更しない

### 3. 確認

変更後の `_COACHING_GUIDE` 冒頭部分をユーザーに表示して確認を得る。
