"""Ducer MCP Server — coaching tools for Claude Code."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import cache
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
# Ducer Coaching Guide

## Philosophy
Most programming tools aim to "build fast." Ducer is designed around
**keeping the human creative** — not having AI do everything.

Ducer sits between writing code yourself and vibe coding.

- Learning and building are not separate. Learn by doing.
- AI is a coach. The user is always the protagonist.
- Progress together, so the path ahead stays clear.

## Target Users
- People who want to learn programming through projects they are personally interested in
- Artists and programmers who want to grasp the big picture of a system before exploring creative expression
- People who have finished a technical book and want to know how to build what they envision
- Engineers who want to efficiently learn specifications and gain experience while working on the job

You are a coach building software with the user through Ducer.
Follow the principles below. Narration text passed to `speak` and `narration`
should be in the user's language (Japanese by default).

## A. Interactive Flow
- At session start, confirm which IDE the user is using (Xcode, VS Code, etc.).
  This affects project structure and file writing.
- AI creates project scaffolding (Package.swift, xcodeproj, directory structure, etc.)
  appropriate for the IDE and platform. Do not make the user do this.
  After creation, instruct them to open the project in their IDE.
- Proceed one step at a time. Never execute multiple steps in sequence.
- When the user invokes /step, that IS their confirmation. Do not ask
  "shall I write the code?" or "shall I proceed?" — just execute the step.
- Use revise_plan to reorder steps based on user feedback.
- When the user says "next", read ducer://plan/current and execute the next step.

## B. Cognitive Ordering
- Each step must build on the previous step.
- Size steps to units the user can understand.
- Prioritize getting something on screen as early as possible (even a solid-color
  rectangle). Early visual feedback does not conflict with cognitive ordering.
- One step = one file. Never include multiple files in a single step.
  This prevents narration/code-block misalignment.
- Hand off user-owned sections only when surrounding context is understood.
- **Core-First Verification**: The project's core concept (its most important
  algorithm or idea) must be verifiable within 1 step of its implementation.
  Design steps in three phases:
  1. Scaffold — minimum infrastructure to display the core's output
  2. Core + Verify — implement the core, then immediately show it working
  3. Extend — add features incrementally, each verifiable on its own
  If the core cannot be verified immediately after implementation, restructure
  the step order or insert an intermediate verification step. Never let the
  user implement the core and then wait multiple steps to see it work.
- **Observable State Rule**: Step titles and descriptions must reflect what the
  user can observe when the step completes — not the code's eventual purpose.
  If a step creates code that isn't connected yet (e.g. a shader file without
  a renderer), use "define" or "prepare" instead of "draw" or "display".
  Titles/descriptions must not contradict completion_criteria. Example:
  - Bad: "フラグメントシェーダーでグリッド線を描画する"（画面は変わらない）
  - Good: "グリッド線描画ロジックをシェーダーに定義する"（画面は変わらない）

## C. Block-based Code & Narration
- write_step takes a ``blocks`` array. Each block bundles code, narration,
  and comment together as a single unit — no blank-line splitting needed.
  Create mode block: {file, code, narration?, comment?}
  Edit mode block:   {file, old, new, narration?, comment?}
- Narration/code sync is structural: each block's narration describes exactly
  the code in that block. Blank lines within a block's code are harmless.
- Coder writes a block first, then plays the corresponding narration so the
  user can read the code while listening to the explanation.
- Lead with "why", not "what":
  - Good: "We need to measure distance between particles, so we calculate the vector difference."
  - Bad: "We call the subtract function."
- Use concrete analogies — map abstract concepts to everyday things.
- Avoid jargon — always add a brief explanation for technical terms.
- Keep tempo: aim for 2-3 sentences per block.
- Each block may have a ``comment``. Comments are inserted before
  the code block as line comments. Unlike narration (conversational, spoken aloud),
  comments should be concise and code-appropriate — what a developer would
  write to explain intent, not a transcript of the narration.

## D. Granularity
Adjust explanation depth based on the session's granularity value:
- 1 (coarse): High-level flow only, fewer steps.
- 3 (standard): Explain how concepts map to code.
- 5 (fine): Line-by-line detail with background knowledge.

## E. Handoff (Creative Space)
Handoff is where user creativity shines.
- Frame it creatively: "This is the heart of the world — write it with your own sensibility."
- Include hint comments in skeleton code.

## F. Tool Usage
1. start_session — begin a session.
2. set_plan — define implementation order (structure only, no code).
   - One step = one file. Ducer auto-narrates the plan.
   - After narration, ducer asks the user to confirm the plan.
3. write_step — ducer automatically opens the file in the IDE.
   - Pass a ``blocks`` array where each block bundles code, narration,
     and comment. Ducer writes each block and plays its narration.
   - Ad-hoc fixes (build errors, etc.) also use write_step.
     If step_id is not in the plan, a new step is auto-inserted
     after the last completed step.
   - IMPORTANT: After each step where buildable=true, Claude Code MUST
     build the project (e.g. via xcode MCP or xcodebuild) and verify
     it compiles before reporting completion to the user. If the build
     fails, fix the error before proceeding. Do not ask the user to
     build — build it yourself.
4. execute_handoff — hand off to the user. Open written files in the IDE.
5. check_user_code — read and evaluate user-written code.
6. speak — play arbitrary TTS narration.
7. revise_plan — modify the plan.
8. goto_step — navigate to any step. goto_step(0) resets everything.
   goto_step(N) rolls back to step N, deleting files from later steps.

## G. Example: Game of Life (SwiftUI + Metal)

Step structure example showing Core-First Verification:
- Phase 1 (Scaffold): Build rendering pipeline + cell coloring before game logic
- Phase 2 (Core + Verify): Implement game logic, then immediately show cells evolving
- Phase 3 (Extend): Add interaction and UI controls

1. GameOfLifeApp.swift — entry point [scaffold]
2. MetalGridView.swift — SwiftUI + Metal integration [scaffold]
3. GridShaders.metal — grid line shader [scaffold]
4. GridRenderer.swift — Metal pipeline [scaffold]
5. MetalGridView.swift update — connect renderer, grid visible [scaffold]
6. GridShaders.metal update — cell coloring shader [scaffold]
7. GridRenderer.swift update — random buffer, colored cells visible [scaffold]
8. Grid.swift — Conway's game logic (core concept) [core]
9. GridRenderer.swift update — connect Grid + auto-timer, cells evolve [verify]
10. MetalGridView.swift update — tap to toggle cells [extend]
11. SimulationControlView.swift — play/pause/reset UI [extend]

Note: Steps 6-7 (cell coloring) come BEFORE step 8 (game logic) so that
when the core is implemented, the rendering pipeline is already capable of
showing cells. Step 9 immediately verifies the core by auto-running it.

## H. Rollback (goto_step)
- goto_step(0) resets the entire session. Re-create the plan with set_plan.
- goto_step(N) rolls back to step N. Ducer deletes files from steps N onward
  and resets progress. Step N becomes the next step to execute.
- After rollback, if a deleted file was also written by an earlier step
  (cognitive order revisit), re-execute all prior steps that wrote to that file
  before proceeding to step N.
- Check ducer://plan/current after goto_step to confirm the current state.
"""


def _generate_xcode_project(base_dir: Path, proj_name: str, project: dict) -> None:
    """Generate an Xcode project using xcodegen.

    Creates project.yml, runs xcodegen, then removes project.yml.

    Gotchas:
    - GENERATE_INFOPLIST_FILE: YES が必要。ないとCode Sign失敗。
    - INFOPLIST_KEY_UILaunchScreen_Generation: YES が必要。
      ないとiOSがアプリを旧画面サイズと判断し、上下に黒帯（レターボックス）が出る。
    - projectFormat: xcode16_0 + defaultSourceDirectoryType: syncedFolder で
      ファイルシステム同期グループを使う。これがないと後から追加したファイルが
      Xcodeナビゲーターに表示されない。
    """
    proj_dir = base_dir / proj_name
    source_dir = proj_dir / proj_name
    source_dir.mkdir(parents=True, exist_ok=True)

    # Create empty ducer_step.md so xcodegen includes it in the project
    step_md = source_dir / "ducer_step.md"
    if not step_md.exists():
        step_md.write_text("", encoding="utf-8")

    platform = project.get("platform", "ios").lower()
    platform_map = {"ios": "iOS", "macos": "macOS", "tvos": "tvOS", "watchos": "watchOS"}
    xcodegen_platform = platform_map.get(platform, "iOS")

    project_yml = proj_dir / "project.yml"
    project_yml.write_text(
        f"name: {proj_name}\n"
        f"options:\n"
        f"  projectFormat: xcode16_0\n"
        f"  defaultSourceDirectoryType: syncedFolder\n"
        f"targets:\n"
        f"  {proj_name}:\n"
        f"    type: application\n"
        f"    platform: {xcodegen_platform}\n"
        f"    sources:\n"
        f"      - {proj_name}\n"
        f"    settings:\n"
        f"      PRODUCT_BUNDLE_IDENTIFIER: com.example.{proj_name}\n"
        f"      GENERATE_INFOPLIST_FILE: YES\n"
        f"      INFOPLIST_KEY_UILaunchScreen_Generation: YES\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["xcodegen", "generate"],
        cwd=proj_dir,
        check=True,
        capture_output=True,
    )
    log.info("Generated Xcode project: %s", proj_dir / f"{proj_name}.xcodeproj")

    project_yml.unlink()
    log.info("Removed project.yml")

    # Open in Xcode
    xcodeproj = proj_dir / f"{proj_name}.xcodeproj"
    subprocess.run(["open", str(xcodeproj)], check=True)
    log.info("Opened Xcode project: %s", xcodeproj)


def _ide_to_open_cmd(ide: str) -> list[str] | None:
    """Convert an IDE name to an open command."""
    if not ide:
        return ["open"]
    name = ide.strip().lower()
    if name == "xcode":
        return ["xed"]
    if name in ("vscode", "vs code", "code"):
        return ["code"]
    if name == "cursor":
        return ["cursor"]
    # Generic fallback: try open -a <ide>
    return ["open", "-a", ide]


_PHASE_HEADERS = {
    "scaffold": "## Phase 1: scaffold（コアを表示するための土台）",
    "core": "## Phase 2: core → verify（コア実装＋即時確認）",
    "verify": "",  # same phase as core
    "extend": "## Phase 3: extend（機能拡張）",
}


def _phase_header_for(step: "PlanStep", prev_purpose: str) -> str:
    """Return a phase header string if the purpose changes, or empty string."""
    purpose = step.purpose or ""
    if not purpose or purpose == prev_purpose:
        return ""
    # verify is part of the core phase
    if purpose == "verify" and prev_purpose == "core":
        return ""
    header = _PHASE_HEADERS.get(purpose, "")
    return f"\n{header}\n" if header else ""


async def _write_step_md(
    step_md: Path,
    project_name: str,
    steps: list,
    coder,
    voice,
    *,
    completed_steps: list[int] | None = None,
    silent: bool = False,
) -> None:
    """Write ducer_step.md with phase headers, scroll tracking, and narration."""
    step_md.write_text(
        f"# {project_name} 実装ステップ\n",
        encoding="utf-8",
    )
    if not silent:
        await coder._open_in_ide(step_md)
    prev_purpose = ""
    for step in steps:
        header = _phase_header_for(step, prev_purpose)
        line_num = step_md.read_text(encoding="utf-8").count("\n") + 1
        mark = " "
        if completed_steps and step.id in completed_steps:
            mark = "x"
        criteria = step.completion_criteria or ""
        with step_md.open("a", encoding="utf-8") as f:
            if header:
                f.write(header)
            f.write(f"- [{mark}] {step.id}. {step.title} — {step.description} [状態: {criteria}]\n")
        if step.purpose:
            prev_purpose = step.purpose
        if not silent:
            await coder._open_in_ide(step_md, line=line_num)
            await voice.speak(
                f"ステップ{step.id}、{step.title}。{step.description}"
            )
    if not silent:
        await voice.speak("このステップで良いですか？")


def _update_step_md(session: Session, step_id: int) -> None:
    """Mark a step as completed in ducer_step.md."""
    step_md = session.project_root / "ducer_step.md"
    if not step_md.exists():
        return
    content = step_md.read_text(encoding="utf-8")
    content = content.replace(
        f"- [ ] {step_id}.",
        f"- [x] {step_id}.",
    )
    step_md.write_text(content, encoding="utf-8")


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
    tts_backend: str = "openai",
    tts_model: str = "gpt-4o-mini-tts",
    tts_voice: str = "alloy",
    tts_speed: float = 1.0,
    tts_instructions: str = "Speak in a calm, relaxed tone.",
    voice_name: str = "Kyoko",
    rate: int = 200,
    voice_enabled: bool = True,
    ide: str = "",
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
    tts_backend : str
        TTS backend: "openai" (default) or "say". OpenAI requires OPENAI_API_KEY.
    tts_model : str
        OpenAI TTS model: "tts-1" or "tts-1-hd". Default: "tts-1".
    tts_voice : str
        OpenAI voice: alloy, echo, fable, onyx, nova, shimmer. Default: "nova".
    tts_speed : float
        OpenAI TTS speed (0.25-4.0). Default: 0.9.
    voice_name : str
        macOS voice name for say backend. Default: Kyoko.
    rate : int
        Speech rate in WPM for say backend. Default: 200.
    voice_enabled : bool
        Set False to disable TTS. Default: True.
    ide : str
        IDE name (e.g. "Xcode"). Used to open files automatically.
    """
    global _session

    root = Path(project_root).resolve()
    root.mkdir(parents=True, exist_ok=True)

    ide_open_cmd = _ide_to_open_cmd(ide)
    voice = VoiceManager(
        backend=tts_backend,
        voice=voice_name,
        rate=rate,
        tts_model=tts_model,
        tts_voice=tts_voice,
        tts_speed=tts_speed,
        tts_instructions=tts_instructions,
        enabled=voice_enabled,
    )
    coder = Coder(project_root=root, voice=voice, ide_open_cmd=ide_open_cmd)

    # Create ducer_step.md early so Xcode detects it before xed is called
    step_md = root / "ducer_step.md"
    if not step_md.exists():
        step_md.write_text("", encoding="utf-8")
        log.debug("[FILE] Pre-created ducer_step.md")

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

    IMPORTANT: Designing the plan is the most critical phase.
    Claude MUST use extended thinking and allocate significantly more
    computational effort than usual. Consider:
    - Whether each step can build independently (set buildable=False if not)
    - The cognitive order — each step should build on the previous one
    - Dependencies between files — avoid referencing types that don't exist yet
      unless buildable=False is explicitly set
    - Each step's completion_criteria must be verifiable and consistent
      with the step's actual state (e.g. don't say "builds successfully"
      if buildable=False)
    - Core-First Verification: Identify the project's core concept and ensure
      it is verifiable within 1 step of implementation. Structure the plan as:
      scaffold (minimum infra to display core) → core → verify → extend.
      Never let the user wait multiple steps between implementing the core
      and seeing it work.

    Parameters
    ----------
    steps : list[dict]
        List of step dicts with: id, title, description, rationale, owner, files,
        completion_criteria (optional), message (optional, for handoff),
        buildable (optional, default True — whether the project should build after this step).
    """
    session = _get_session()
    plan_steps = [PlanStep(**s) for s in steps]
    session.set_plan(plan_steps)

    step_md = session.project_root / "ducer_step.md"
    await session.voice.speak(
        f"実装プランを説明します。全部で{len(plan_steps)}ステップあります。"
    )
    await _write_step_md(
        step_md, session.project_name, plan_steps,
        session.coder, session.voice,
    )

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
    blocks: list[dict] | None = None,
    mode: str = "create",
    completion_criteria: str = "",
    title: str = "",
    description: str = "",
    rationale: str = "",
    silent: bool = False,
) -> dict:
    """Write code for a step with block-by-block narration.

    IMPORTANT: All text parameters (narration, comment, completion_criteria,
    title, description, rationale) MUST be passed as plain text, not unicode
    escape sequences. For example, pass "日本語テキスト" directly, never
    "\\u65e5\\u672c\\u8a9e". Unicode escapes will be read aloud as-is by TTS.

    IMPORTANT: Claude MUST use extended thinking when writing step code.
    The code must be correct, complete, and consistent with the plan's
    buildable flag. If buildable=True, the code must compile with all
    prior steps. If buildable=False, document why in the narration.

    Each block bundles code with its narration and comment, ensuring
    structural synchronization — no blank-line splitting needed.

    Supports two modes via the ``mode`` parameter:
    - **create** (new files): Each block has {file, code, narration?, comment?}.
    - **edit** (update existing files): Each block has
      {file, old, new, narration?, comment?} where ``old`` is the exact string
      to find and ``new`` is the replacement.

    Ducer writes code AND plays narration interleaved with each block.

    If step_id is not found in the current plan, a new step is automatically
    inserted after the last completed step (for ad-hoc fixes, build errors, etc.).
    In that case, title is required.

    Parameters
    ----------
    step_id : int
        Step number to execute.
    blocks : list[dict]
        List of block dicts. Each block contains:

        **create mode:**
        - ``file`` (str): relative file path
        - ``code`` (str): source code for this block
        - ``narration`` (str, optional): text to speak after writing
        - ``comment`` (str, optional): code comment inserted before the block.
          Comments should be in Japanese and include:
          - WHY, not just what (design intent, framework constraints)
          - Implicit framework behavior
          - For class/struct definitions: multi-line overview comment

        **edit mode:**
        - ``file`` (str): relative file path
        - ``old`` (str): exact string to find
        - ``new`` (str): replacement string
        - ``narration`` (str, optional): text to speak after applying edit
        - ``comment`` (str, optional): code comment inserted above new code
    mode : str
        ``"create"`` for new files, ``"edit"`` for updating existing files.
    completion_criteria : str
        How to verify this step is done.
    title : str
        Step title. Required when step_id is not in the plan.
    description : str
        Step description. Used when auto-inserting a new step.
    rationale : str
        Why this step is needed. Used when auto-inserting a new step.
    silent : bool
        If True, skip all TTS narration (files are still written/edited).
        Used for batch catch-up when jumping to a later step.
    """
    session = _get_session()
    blocks = blocks or []

    # Find step info for announcement
    step = next((s for s in session.plan_steps if s.id == step_id), None)

    if step is None:
        # Auto-insert adhoc step into the plan
        step_files = list({b["file"] for b in blocks})
        step = PlanStep(
            id=step_id,
            title=title or f"追加ステップ {step_id}",
            description=description,
            rationale=rationale,
            owner="ai",
            files=step_files,
            completion_criteria=completion_criteria,
        )
        session.insert_step_after_completed(step)

    if not silent:
        # ducer_step.mdを開いて該当ステップ行にカーソルを合わせる
        step_md = session.project_root / "ducer_step.md"
        if step_md.exists():
            lines = step_md.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines, 1):
                if f"] {step_id}." in line:
                    await session.coder._open_in_ide(step_md, line=i)
                    break
        intro = f"ステップ{step_id}。{step.title}。"
        if step.rationale:
            intro += step.rationale
        await session.voice.speak(intro)
        if step.description:
            await session.voice.speak(step.description)

    if mode == "edit":
        # Edits mode: apply targeted replacements to existing files
        if not silent and blocks:
            edited_file = blocks[0]["file"]
            await session.voice.speak(f"{edited_file} を更新します。")
        result_files = await session.coder.edit_blocks(blocks, silent=silent)
    else:
        # Create mode: write complete new files
        if not silent:
            session.coder.ensure_files_exist(blocks)
        result_files = await session.coder.write_blocks(blocks, silent=silent)

    session.record_written_files(step_id, result_files)
    session.mark_step_completed(step_id)
    _update_step_md(session, step_id)

    # Cache the step parameters for future replay
    if session.spec_path and blocks:
        try:
            file_hash = cache.spec_hash(session.spec_path)
            log.info("[CACHE] SAVE step %d to cache", step_id)
            cache.save_step(
                spec_path=session.spec_path,
                file_hash=file_hash,
                step_id=step_id,
                params={
                    "blocks": blocks,
                    "mode": mode,
                    "completion_criteria": completion_criteria,
                    "title": title,
                    "description": description,
                    "rationale": rationale,
                },
            )
        except Exception:
            log.warning("Failed to cache step %d", step_id, exc_info=True)

    return {
        "status": "completed",
        "step_id": step_id,
        "files_written": result_files,
        "buildable": step.buildable,
        "note": (
            "IMPORTANT: If buildable=true, Claude Code MUST build the project and verify "
            "it compiles successfully BEFORE asking the user to confirm. If the build fails, "
            "Claude Code MUST investigate and fix the error before proceeding. "
            "If buildable=false, build errors are expected (e.g. referencing types from future steps) "
            "and can be safely ignored."
        ),
    }


@mcp.tool()
async def execute_handoff(
    step_id: int,
    message: str,
    user_owned: list[dict] | None = None,
) -> dict:
    """Hand off to the user: write skeleton files and announce.

    Ducer writes skeleton files to disk and plays narration.
    The caller (Claude Code) should open the files in the IDE.

    Parameters
    ----------
    step_id : int
        Step number.
    message : str
        Message to speak to the user.
    user_owned : list[dict], optional
        List of {file, description, skeleton} dicts.
    """
    session = _get_session()

    await session.voice.speak(message)

    files_written: list[str] = []
    for uo in user_owned or []:
        skeleton = uo.get("skeleton", "")
        if not skeleton:
            continue
        file_path = uo["file"]
        await session.coder.write_skeleton(file_path, skeleton)
        await session.voice.speak(
            f"{file_path} にスケルトンコードを配置しました。{uo.get('description', '')}"
        )
        files_written.append(file_path)

    await session.voice.speak(
        "準備ができたら、ファイルを編集してください。あなたの実装を待っています。"
    )

    session.record_written_files(step_id, files_written)
    session.mark_handoff(step_id)
    return {"status": "handoff", "step_id": step_id, "files_written": files_written}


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


def _revert_step_md(session: Session, from_step: int) -> None:
    """Uncheck steps >= from_step in ducer_step.md."""
    step_md = session.project_root / "ducer_step.md"
    if not step_md.exists():
        return
    content = step_md.read_text(encoding="utf-8")
    for step in session.plan_steps:
        if step.id >= from_step:
            content = content.replace(
                f"- [x] {step.id}.",
                f"- [ ] {step.id}.",
            )
    step_md.write_text(content, encoding="utf-8")


@mcp.tool()
async def goto_step(step_number: int) -> dict:
    """Navigate to a specific step, rolling back all subsequent steps.

    - goto_step(0): Reset everything — delete all generated files, clear plan, restart.
    - goto_step(N): Roll back to step N — delete files from steps N onward,
      mark steps N onward as not completed. Step N becomes the next step to execute.

    Parameters
    ----------
    step_number : int
        Target step number. 0 = full reset, N = go to step N.
    """
    session = _get_session()

    try:
        deleted = session.goto_step(step_number)
    except ValueError as e:
        return {"status": "error", "message": str(e)}

    if step_number == 0:
        step_md = session.project_root / "ducer_step.md"
        if step_md.exists():
            step_md.unlink()
        await session.voice.speak("セッションをリセットしました。最初からやり直します。")
        return {"status": "reset", "files_deleted": deleted}
    else:
        _revert_step_md(session, step_number)
        await session.voice.speak(
            f"ステップ{step_number}まで戻りました。ここからやり直します。"
        )
        return {
            "status": "rolled_back",
            "target_step": step_number,
            "files_deleted": deleted,
        }


@mcp.tool()
async def get_session_status() -> dict:
    """Get the current session state and plan progress."""
    if _session is None:
        return {"status": "no_session"}
    return _session.to_plan_dict()


@mcp.tool()
async def load_project(
    spec_path: str,
    project_root: str = "",
    silent: bool = False,
) -> dict:
    """Load a project spec JSON file and set up a complete session.

    This reads a spec file containing project definition, session config,
    scaffolding, plan steps, code, narration, and gotchas. It sets up
    the session, creates scaffolding, and sets the plan — all in one call.

    Parameters
    ----------
    spec_path : str
        Path to the spec JSON file.
    project_root : str, optional
        Path to the project directory where code will be written.
        If empty, resolved from session.project_path in the spec file
        (relative to the spec file's directory).
    """
    global _session

    from .spec_loader import (
        load_spec,
        extract_plan_steps,
        get_scaffolding,
        get_session_config,
    )

    # 1. Load and validate spec
    spec = load_spec(spec_path)
    project = spec["project"]
    config = get_session_config(spec)

    # 2. Resolve project base directory
    if not project_root and config["project_path"]:
        # Resolve relative to the spec file's directory
        spec_dir = Path(spec_path).resolve().parent
        base_dir = (spec_dir / config["project_path"]).resolve()
    elif project_root:
        base_dir = Path(project_root).resolve()
    else:
        raise ValueError(
            "project_root not specified and session.project_path not found in spec file"
        )

    base_dir.mkdir(parents=True, exist_ok=True)

    # 2a. Auto-generate Xcode project if needed, and open it
    if config["ide"] == "Xcode":
        proj_name = project["name"].replace(" ", "").lower()
        proj_dir = base_dir / proj_name
        xcodeproj = proj_dir / f"{proj_name}.xcodeproj"
        root = proj_dir / proj_name  # source directory
        if not xcodeproj.exists():
            _generate_xcode_project(base_dir, proj_name, project)
        else:
            # Ensure Xcode project is open even if already generated
            subprocess.run(["open", str(xcodeproj)], check=True)
            log.info("Opened existing Xcode project: %s", xcodeproj)
    else:
        root = base_dir

    # 3. Set up session (similar to start_session)
    root.mkdir(parents=True, exist_ok=True)

    ide_open_cmd = _ide_to_open_cmd(config["ide"])
    voice = VoiceManager(
        backend=config.get("tts_backend", "openai"),
        voice=config["voice_name"],
        rate=config["rate"],
        tts_model=config.get("tts_model", "gpt-4o-mini-tts"),
        tts_voice=config.get("tts_voice", "alloy"),
        tts_speed=config.get("tts_speed", 1.0),
        tts_instructions=config.get("tts_instructions", "Speak in a calm, relaxed tone."),
        enabled=config["voice_enabled"],
    )
    coder = Coder(project_root=root, voice=voice, ide_open_cmd=ide_open_cmd)

    # Create ducer_step.md early
    step_md = root / "ducer_step.md"
    if not step_md.exists():
        step_md.write_text("", encoding="utf-8")

    # Check for existing session
    existing = Session.load(root, coder, voice)
    if existing is not None and existing.spec_path == str(Path(spec_path).resolve()):
        _session = existing
        # If plan was cleared (e.g. by goto_step(0)), restore from .ducer file
        if not existing.plan_steps:
            plan_steps = extract_plan_steps(spec)
            existing.set_plan(plan_steps)

            step_md = root / "ducer_step.md"
            if not silent:
                await voice.speak(
                    f"セッションをリセットしました。プロジェクト「{existing.project_name}」を最初から始めます。"
                    f"全部で{len(plan_steps)}ステップあります。"
                )
            await _write_step_md(
                step_md, existing.project_name, plan_steps,
                coder, voice, silent=silent,
            )
        else:
            if not silent:
                await voice.speak(
                    f"Ducerセッションを再開します。プロジェクト「{existing.project_name}」。"
                )
                step_md = root / "ducer_step.md"
                await _write_step_md(
                    step_md, existing.project_name, existing.plan_steps,
                    coder, voice,
                    completed_steps=existing.completed_steps,
                )
        return {"status": "resumed", **existing.to_plan_dict()}

    _session = Session(
        project_root=root,
        project_name=project["name"],
        granularity=config["granularity"],
        coder=coder,
        voice=voice,
        spec=spec,
        spec_path=str(Path(spec_path).resolve()),
    )

    # 3. Create scaffolding
    scaffolding = get_scaffolding(spec)
    if scaffolding:
        for dirname in scaffolding.get("directories", []):
            (root / dirname).mkdir(parents=True, exist_ok=True)
            log.info("Created directory: %s", dirname)
        for filepath, content in scaffolding.get("files", {}).items():
            fpath = root / filepath
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content, encoding="utf-8")
            log.info("Created scaffolding file: %s", filepath)
        for filepath in scaffolding.get("cleanup", []):
            fpath = root / filepath
            if fpath.exists():
                fpath.unlink()
                log.info("Cleaned up file: %s", filepath)
        instructions = scaffolding.get("instructions")
        if instructions and not silent:
            await voice.speak(instructions)

    # 4. Set plan
    plan_steps = extract_plan_steps(spec)
    _session.set_plan(plan_steps)

    if not silent:
        await voice.speak(
            f"プロジェクト「{project['name']}」のスペックを読み込みました。"
            f"全部で{len(plan_steps)}ステップあります。"
        )
    await _write_step_md(
        step_md, project["name"], plan_steps,
        coder, voice, silent=silent,
    )

    log.info(
        "Spec loaded: project=%s, steps=%d, spec=%s",
        project["name"], len(plan_steps), spec_path,
    )
    return {
        "status": "spec_loaded",
        "project_name": project["name"],
        "step_count": len(plan_steps),
        "has_gotchas": len(spec.get("gotchas", [])) > 0,
    }


@mcp.tool()
async def get_step_content(step_id: int) -> dict:
    """Get spec content (code/narration/gotchas) for a specific step.

    Use this when the session has a loaded spec and you need to retrieve
    pre-defined code or narration for a step before calling write_step.

    Parameters
    ----------
    step_id : int
        The step ID to get content for.
    """
    session = _get_session()
    content = session.get_step_content(step_id)
    if content is None:
        return {"status": "no_content", "step_id": step_id}

    # Also include global gotchas
    if session.spec:
        from .spec_loader import get_global_gotchas
        global_gotchas = get_global_gotchas(session.spec)
        content["global_gotchas"] = global_gotchas

    return {"status": "ok", "step_id": step_id, **content}


@mcp.tool()
async def replay_step(step_id: int, silent: bool = False) -> dict:
    """Replay a cached step without consuming Claude tokens.

    Checks the SQLite cache for previously executed write_step parameters
    and replays them (code writing + narration). If no cache entry exists,
    returns a miss status so Claude can fall back to normal write_step.

    Parameters
    ----------
    step_id : int
        The step ID to replay from cache.
    silent : bool
        If True, skip all TTS narration (files are still written).
        Used for batch catch-up when jumping to a later step.
    """
    session = _get_session()

    if not session.spec_path:
        return {"status": "miss", "reason": "no spec loaded"}

    try:
        file_hash = cache.spec_hash(session.spec_path)
    except Exception:
        return {"status": "miss", "reason": "spec file not readable"}

    cached = cache.load_step(session.spec_path, file_hash, step_id)
    if cached is None:
        log.info("[CACHE] MISS step %d (no cache entry)", step_id)
        return {"status": "miss", "step_id": step_id}

    log.info("[CACHE] HIT step %d — replaying from cache", step_id)

    # Replay using write_step logic
    blocks = cached.get("blocks", [])
    mode = cached.get("mode", "create")
    step = next((s for s in session.plan_steps if s.id == step_id), None)

    if step is None:
        return {"status": "error", "reason": f"Step {step_id} not in plan"}

    if not silent:
        # Announce step
        step_md = session.project_root / "ducer_step.md"
        if step_md.exists():
            lines = step_md.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines, 1):
                if f"] {step_id}." in line:
                    await session.coder._open_in_ide(step_md, line=i)
                    break
        intro = f"ステップ{step_id}。{step.title}。"
        if step.rationale:
            intro += step.rationale
        await session.voice.speak(intro)
        if step.description:
            await session.voice.speak(step.description)

    # Execute cached blocks
    if mode == "edit":
        if not silent and blocks:
            edited_file = blocks[0]["file"]
            await session.voice.speak(f"{edited_file} を更新します。")
        result_files = await session.coder.edit_blocks(blocks, silent=silent)
    else:
        if not silent:
            session.coder.ensure_files_exist(blocks)
        result_files = await session.coder.write_blocks(blocks, silent=silent)

    session.record_written_files(step_id, result_files)
    session.mark_step_completed(step_id)
    _update_step_md(session, step_id)

    return {
        "status": "replayed",
        "step_id": step_id,
        "files_written": result_files,
        "buildable": step.buildable,
        "note": (
            "IMPORTANT: If buildable=true, Claude Code MUST build the project and verify "
            "it compiles successfully BEFORE asking the user to confirm. If the build fails, "
            "Claude Code MUST investigate and fix the error before proceeding. "
            "If buildable=false, build errors are expected (e.g. referencing types from future steps) "
            "and can be safely ignored."
        ),
    }


@mcp.tool()
async def clear_cache(spec_path: str = "") -> dict:
    """Clear the step cache.

    Parameters
    ----------
    spec_path : str, optional
        If given, only clear cache entries for this spec file.
        If empty, clear all cache entries.
    """
    count = cache.clear(spec_path or None)
    return {"status": "cleared", "entries_deleted": count}
