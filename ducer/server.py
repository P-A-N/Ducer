"""Ducer MCP Server — coaching tools for Claude Code."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .coder import Coder
from .models import PlanStep
from .session import Session
from .voice_manager import VoiceManager

log = logging.getLogger(__name__)

mcp = FastMCP(
    "ducer",
    instructions="AI coaching daemon — code writing, TTS narration, and handoff for creative coding.",
)

_session: Session | None = None

# ------------------------------------------------------------------
# Coaching guide (embedded as constant)
# ------------------------------------------------------------------

_COACHING_GUIDE = """\
# Ducer コーチングガイド

あなたは Ducer を通じてユーザーと共にソフトウェアを作るコーチです。
以下の原則に従ってください。

## A. 対話型の進行ルール
- セッション開始直後に、ユーザーに使用するIDEを確認する（Xcode、VS Code など）。コードの書き込み先やプロジェクト構成に影響するため
- IDEとプラットフォームに応じたプロジェクトの初期構成（Package.swift、xcodeproj、ディレクトリ構造など）をAIが作成する。ユーザーにやらせない。作成後「〇〇でプロジェクトを開いてください」と指示する
- 1ステップずつ進める。連続実行しない
- ステップの前にユーザーに意図を説明し、確認を取る
- ユーザーの反応に応じて revise_plan で順序を変更可能
- ユーザーが「次」と言ったら、ducer://plan/current を読んで次のステップを実行する

## B. 認知的順序の原則
- 各ステップが前のステップの土台になっていること
- ステップの粒度は「ユーザーが理解できる単位」で区切る（必ずしも毎ステップ動くものが見える必要はない）
- ユーザー担当箇所（handoff）は、前後の文脈が理解できた状態で渡す

## C. ナレーションスタイル
- narration の要素数 = code の空行区切りブロック数
  （Coder がブロックごとに書き込み、対応するナレーションを再生する）
- Why 優先：何を書くかより、なぜそう書くかを先に説明する
  - ✅「隣の粒子との距離を測りたいので、ベクトルの差を計算します」
  - ❌「subtract関数を呼びます」
- 具体的な例え：抽象的な概念を日常的なものに置き換える
- 難しい言葉を使わない：専門用語は必ず一言で説明を添える
- テンポを保つ：1ブロックあたり2〜3文を目安

## D. granularity 対応
セッションの granularity 値に応じて説明の深さを変える：
- 1（粗い）: 大きな流れだけ説明、ステップ数を少なく
- 3（標準）: 概念とコードの対応を説明
- 5（細かい）: 1行ごとに丁寧に、背景知識も含めて説明

## E. handoff（創造の余白）
handoff はユーザーの創造性が発揮される場所。
- 「ここがこの世界の○○です。あなたの感性で書いてみてください」のように、
  創造的な文脈で渡す
- skeleton コードにはヒントとなるコメントを含める

## F. ツールの使い方
1. start_session でセッション開始
2. set_plan で実装順序を設定（コードなし、構成のみ）
3. write_step でナレーション再生。戻り値の files_to_write を IDE に書き込み、開く:
   - Xcode MCP が接続されている場合: XcodeWrite で書き込み、ファイルを開く
   - それ以外: Write ツールで書き込む
   - ユーザーがナレーションを聞きながらコードが書かれていくのを見られるようにする
4. execute_handoff でユーザーに渡す。戻り値の files_to_write を同様に書き込み、開く
5. check_user_code でユーザーのコードを確認
6. speak で任意のメッセージを音声再生
7. revise_plan でプランを変更

## G. 具体例: Game of Life

ステップ構成例（set_plan に渡す内容）：
1. Particle/Cell のデータ構造を定義 (ai)
2. 1つのセルを画面に描画 (ai)
3. セルをグリッド状に配置 (ai)
4. ユーザーがアルゴリズムを実装 (handoff)
5. タイマーで世代を進める (ai)
"""


def _get_session() -> Session:
    if _session is None:
        raise RuntimeError(
            "セッションが開始されていません。start_session を先に呼んでください。"
        )
    return _session


# ------------------------------------------------------------------
# Resources
# ------------------------------------------------------------------


@mcp.resource("ducer://guide")
def coaching_guide() -> str:
    """Ducer coaching guide — principles for cognitive ordering, narration style, and tool usage."""
    return _COACHING_GUIDE


@mcp.resource("ducer://plan/current")
def current_plan() -> str:
    """Current session plan and progress."""
    if _session is None:
        return json.dumps({"status": "no_session"}, ensure_ascii=False)
    return json.dumps(_session.to_plan_dict(), ensure_ascii=False, indent=2)


# ------------------------------------------------------------------
# Tools
# ------------------------------------------------------------------


@mcp.tool()
async def start_session(
    project_root: str,
    project_name: str,
    granularity: int = 3,
    voice_name: str = "Kyoko",
    rate: int = 200,
    voice_enabled: bool = True,
) -> dict:
    """Start a new Ducer coaching session, or resume an existing one.

    Parameters
    ----------
    project_root : str
        Path to the project directory where code will be written.
    project_name : str
        Display name for the project.
    granularity : int
        Explanation granularity (1=coarse, 5=fine). Default: 3.
    voice_name : str
        macOS voice name. Default: Kyoko.
    rate : int
        Speech rate in WPM. Default: 200.
    voice_enabled : bool
        Set False to disable TTS. Default: True.
    """
    global _session

    root = Path(project_root).resolve()
    root.mkdir(parents=True, exist_ok=True)

    voice = VoiceManager(voice=voice_name, rate=rate, enabled=voice_enabled)
    coder = Coder(project_root=root, voice=voice)

    # Try to restore existing session
    existing = Session.load(root, coder, voice)
    if existing is not None:
        _session = existing
        await voice.speak(
            f"Ducerセッションを再開します。プロジェクト「{existing.project_name}」。"
        )
        return {"status": "resumed", **existing.to_plan_dict()}

    _session = Session(
        project_root=root,
        project_name=project_name,
        granularity=granularity,
        coder=coder,
        voice=voice,
    )

    await voice.speak(
        f"Ducerセッションを開始します。プロジェクト「{project_name}」。"
    )

    log.info("Session started: project=%s, granularity=%d", root, granularity)
    return {"status": "started", "project_root": str(root), "project_name": project_name}


@mcp.tool()
async def set_plan(steps: list[dict]) -> dict:
    """Set the implementation plan (structure only, no code).

    Parameters
    ----------
    steps : list[dict]
        List of step dicts with: id, title, description, rationale, owner, files,
        completion_criteria (optional), message (optional, for handoff).
    """
    session = _get_session()
    plan_steps = [PlanStep(**s) for s in steps]
    session.set_plan(plan_steps)
    return {"status": "plan_set", "step_count": len(plan_steps)}


@mcp.tool()
async def revise_plan(from_step: int, steps: list[dict]) -> dict:
    """Replace plan steps from the given step ID onward.

    Parameters
    ----------
    from_step : int
        Step ID from which to replace. All steps with id >= from_step are removed.
    steps : list[dict]
        New steps to insert.
    """
    session = _get_session()
    plan_steps = [PlanStep(**s) for s in steps]
    session.revise_plan(from_step, plan_steps)
    return {"status": "plan_revised", "step_count": len(session.plan_steps)}


@mcp.tool()
async def write_step(
    step_id: int,
    files: dict[str, str],
    narration: list[str],
    completion_criteria: str = "",
    ide_managed: bool = False,
) -> dict:
    """Narrate a step and handle file writing.

    Parameters
    ----------
    step_id : int
        Step number to execute.
    files : dict[str, str]
        Mapping of relative file path to complete source code.
    narration : list[str]
        Narration lines. Count should match total blank-line-separated blocks.
    completion_criteria : str
        How to verify this step is done.
    ide_managed : bool
        If True, ducer only narrates and returns files_to_write for the caller
        to write via IDE MCP (e.g. Xcode). If False, ducer writes files to
        disk directly. Default: False.
    """
    session = _get_session()

    # Find step info for announcement
    step = next((s for s in session.plan_steps if s.id == step_id), None)
    if step:
        intro = f"ステップ{step_id}。{step.title}。"
        if step.rationale:
            intro += step.rationale
        await session.voice.speak(intro)
        if step.description:
            await session.voice.speak(step.description)

    if ide_managed:
        narrated = await session.coder.narrate_files(files, narration)
    else:
        narrated = await session.coder.write_and_narrate_files(files, narration)

    if completion_criteria:
        await session.voice.speak(f"このステップの確認ポイント：{completion_criteria}")

    session.mark_step_completed(step_id)

    result: dict = {
        "status": "completed",
        "step_id": step_id,
        "narrated_files": narrated,
    }
    if ide_managed:
        result["files_to_write"] = files
    return result


@mcp.tool()
async def execute_handoff(
    step_id: int,
    message: str,
    user_owned: list[dict] | None = None,
    ide_managed: bool = False,
) -> dict:
    """Hand off to the user: announce and handle skeleton file writing.

    Parameters
    ----------
    step_id : int
        Step number.
    message : str
        Message to speak to the user.
    user_owned : list[dict], optional
        List of {file, description, skeleton} dicts.
    ide_managed : bool
        If True, returns files_to_write for the caller to write via IDE MCP.
        If False, writes skeleton files to disk directly. Default: False.
    """
    session = _get_session()

    await session.voice.speak(message)

    skeletons: dict[str, str] = {}
    for uo in user_owned or []:
        skeleton = uo.get("skeleton", "")
        if not skeleton:
            continue
        file_path = uo["file"]
        skeletons[file_path] = skeleton
        await session.voice.speak(
            f"{file_path} にスケルトンコードを配置します。{uo.get('description', '')}"
        )

    if not ide_managed:
        for file_path, skeleton in skeletons.items():
            abs_path = session.project_root / file_path
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_text(skeleton, encoding="utf-8")

    await session.voice.speak(
        "準備ができたら、ファイルを編集してください。あなたの実装を待っています。"
    )

    session.mark_handoff(step_id)

    result: dict = {"status": "handoff", "step_id": step_id}
    if ide_managed:
        result["files_to_write"] = skeletons
    return result


@mcp.tool()
async def speak(text: str) -> dict:
    """Speak text aloud via TTS.

    Parameters
    ----------
    text : str
        Text to speak.
    """
    session = _get_session()
    await session.voice.speak(text)
    return {"status": "spoken", "text": text}


@mcp.tool()
async def check_user_code(file_path: str) -> dict:
    """Read a file and return its contents for evaluation.

    Parameters
    ----------
    file_path : str
        Relative path within the project directory.
    """
    session = _get_session()
    abs_path = session.project_root / file_path
    if not abs_path.exists():
        return {"status": "not_found", "file": file_path}
    content = abs_path.read_text(encoding="utf-8")
    return {"status": "ok", "file": file_path, "content": content}


@mcp.tool()
async def get_session_status() -> dict:
    """Get the current session state and plan progress."""
    if _session is None:
        return {"status": "no_session"}
    return _session.to_plan_dict()
