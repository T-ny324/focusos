"""Smoke test for the tutor MCP server: start a session, log two attempts, end it, print mastery.

By default it boots a throwaway FocusOS instance (scratch data dir, port 8399) so nothing is
written to the real database, then launches `backend.mcp_server` over stdio pointed at it and
drives it with the MCP Python client — the same path Claude Desktop uses.

    uv run python scripts/tutor_smoke.py            # scratch instance (safe)
    uv run python scripts/tutor_smoke.py --live     # against the running app on :8321 (real data)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent
SCRATCH_PORT = 8399


def wait_for(url: str, seconds: float = 30) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if httpx.get(url, timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"FocusOS did not answer at {url} within {seconds:.0f}s")


def start_scratch_instance(data_dir: Path) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "FOCUSOS_DATA_DIR": str(data_dir),
        "FOCUSOS_PORT": str(SCRATCH_PORT),
        "FOCUSOS_LLM_PROVIDER": "none",
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(SCRATCH_PORT),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_for(f"http://127.0.0.1:{SCRATCH_PORT}/api/health")
    return proc


def first_text(result: Any) -> str:
    blocks = result.content or []
    return str(getattr(blocks[0], "text", "")) if blocks else ""


def text_of(result: Any) -> Any:
    """Structured content when the tool returned one, else the first text block parsed as JSON."""
    structured = getattr(result, "structured_content", None)
    if structured:
        # The SDK wraps non-object returns (lists, scalars) as {"result": ...}.
        if isinstance(structured, dict) and set(structured) == {"result"}:
            return structured["result"]
        return structured
    text = first_text(result)
    return json.loads(text) if text else None


async def drive(api_url: str) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "backend.mcp_server"],
        cwd=str(ROOT),
        env={**os.environ, "FOCUSOS_API_URL": api_url},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        print("tools:", ", ".join(t.name for t in tools.tools))

        async def call(name: str, **args: Any) -> Any:
            res = await session.call_tool(name, args)
            if res.is_error:
                raise SystemExit(f"{name} failed: {first_text(res) or res}")
            return text_of(res)

        started = await call("start_session", mode="diagnostic", goal="smoke test")
        sid = started["tutor_session_id"]
        print("start_session ->", started)
        a1 = await call(
            "log_attempt",
            tutor_session_id=sid,
            area="Prob",
            topic="Conditional/Bayes",
            item="Two children, one is a boy born on Tuesday",
            result="right_idea_flawed",
            hint_rung=2,
            time_seconds=540,
            target_seconds=420,
            error_tags=["CONDITIONING", "SPEED"],
            notes="Set up the sample space but forgot the Tuesday weighting.",
        )
        print("log_attempt ->", a1)
        # No tutor_session_id: the server attaches the attempt to the open session.
        a2 = await call(
            "log_attempt",
            area="Code",
            topic="Two pointers/sliding window",
            item="Longest substring without repeating characters",
            result="correct",
            hint_rung=0,
            time_seconds=300,
            target_seconds=600,
            error_tags=[],
            notes="Clean.",
        )
        print("log_attempt (no tutor_session_id) ->", a2)
        if a2["tutor_session_id"] != sid:
            raise SystemExit(f"attempt went to session {a2['tutor_session_id']}, expected {sid}")
        ended = await call(  # no tutor_session_id here either: ends the open session
            "end_session",
            gains="Bayes with weighted conditions; sliding window template is solid.",
            habits_observed="Rushes the setup step.",
            next_session_plan=["Redo the Tuesday-boy variant", "2 more sliding-window problems"],
        )
        print("end_session ->", json.dumps(ended, indent=2))
        if ended["tutor_session_id"] != sid or not ended["ended_at"]:
            raise SystemExit("end_session did not close the open session")
        mastery = await call("get_mastery")
        print("get_mastery ->")
        for row in mastery:
            if row["level"] > 0 or row["last_seen"]:
                print(
                    f"  {row['area']:5} {row['topic']:32} level {row['level']} ({row['label']}) "
                    f"last {row['last_seen']} due {row['next_due']}"
                )
        due = await call("get_due_items", as_of_date="2099-01-01")
        print("get_due_items (far future) ->", [(d["attempt_id"], d["next_due"]) for d in due])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="use the running app on :8321 (writes real data)"
    )
    args = parser.parse_args()

    if args.live:
        api_url = os.environ.get("FOCUSOS_API_URL", "http://127.0.0.1:8321/api")
        wait_for(f"{api_url}/health", 5)
        asyncio.run(drive(api_url))
        return

    data_dir = Path(tempfile.mkdtemp(prefix="focusos-smoke-"))
    proc = start_scratch_instance(data_dir)
    try:
        api_url = f"http://127.0.0.1:{SCRATCH_PORT}/api"
        subprocess.run(
            [sys.executable, "-m", "backend.cli", "seed"],
            cwd=ROOT,
            env={**os.environ, "FOCUSOS_DATA_DIR": str(data_dir)},
            check=True,
            stdout=subprocess.DEVNULL,
        )
        asyncio.run(drive(api_url))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(data_dir, ignore_errors=True)
    print("ok (scratch instance stopped, nothing written to data/focusos.db)")


if __name__ == "__main__":
    main()
