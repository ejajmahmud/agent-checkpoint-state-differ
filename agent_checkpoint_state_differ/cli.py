"""CLI entrypoint for agent-checkpoint-state-differ."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import AgentCheckpoint, CheckpointFormatError, diff_checkpoints


def _run_demo() -> Dict[str, Any]:
    base = AgentCheckpoint(
        checkpoint_id="ckpt-base",
        step_index=4,
        memory={"branch": "main", "attempt": 1},
        pending_tasks=("lint", "test"),
        tool_history=(
            {"tool": "git_status", "args": {}},
            {"tool": "pytest", "args": {"target": "tests/"}},
        ),
        workspace_files={"src/app.py": "print('v1')"},
    )
    cand = AgentCheckpoint(
        checkpoint_id="ckpt-cand",
        step_index=4,
        memory={"branch": "main", "attempt": 2},
        pending_tasks=("test", "lint"),
        tool_history=(
            {"tool": "git_status", "args": {}},
            {"tool": "pytest", "args": {"target": "tests/unit/"}},
        ),
        workspace_files={"src/app.py": "print('v2')"},
    )
    return {"demo": True, "report": diff_checkpoints(base, cand).to_dict()}


def _load_ckpt(raw: Dict[str, Any]) -> AgentCheckpoint:
    return AgentCheckpoint(
        checkpoint_id=str(raw["checkpoint_id"]),
        step_index=int(raw["step_index"]),
        memory=dict(raw.get("memory", {})),
        pending_tasks=tuple(raw.get("pending_tasks", ())),
        tool_history=tuple(dict(t) for t in raw.get("tool_history", ())),
        workspace_files=dict(raw.get("workspace_files", {})),
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-checkpoint-state-differ",
        description="Diff two serialized agent execution checkpoints to pinpoint divergence.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in checkpoint divergence demo")
    parser.add_argument("--input", type=str, help="Path to JSON file with baseline and candidate checkpoints")
    args = parser.parse_args(argv)

    if args.demo:
        print(json.dumps(_run_demo(), indent=2))
        return 0

    if not args.input:
        parser.error("Provide --input <checkpoints.json> or --demo")

    try:
        raw: Dict[str, Any] = json.loads(Path(args.input).read_text(encoding="utf-8"))
        rep = diff_checkpoints(_load_ckpt(raw["baseline"]), _load_ckpt(raw["candidate"]))
    except (OSError, KeyError, TypeError, ValueError, CheckpointFormatError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(rep.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
