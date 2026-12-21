"""Unit tests for agent-checkpoint-state-differ."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agent_checkpoint_state_differ import (
    AgentCheckpoint,
    CheckpointFormatError,
    diff_checkpoints,
)
from agent_checkpoint_state_differ.cli import main as cli_main


class TestAgentCheckpointStateDiffer(unittest.TestCase):
    def test_identical_checkpoints_are_equivalent(self) -> None:
        c1 = AgentCheckpoint("b", 2, {"nested": {"a": 1}}, ("t1", "t2"), ({"tool": "ls"},), {"f.py": "content"})
        c2 = AgentCheckpoint("c", 2, {"nested": {"a": 1}}, ("t1", "t2"), ({"tool": "ls"},), {"f.py": "content"})
        rep = diff_checkpoints(c1, c2)
        self.assertTrue(rep.equivalent)
        self.assertEqual(rep.first_divergence_kind, "none")
        self.assertIsNone(rep.first_divergence_step)

    def test_pinpoints_tool_history_divergence_and_arg_diff(self) -> None:
        b = AgentCheckpoint("b", 5, tool_history=({"tool": "read", "p": "a.py"}, {"tool": "edit", "p": "a.py"}))
        c = AgentCheckpoint("c", 5, tool_history=({"tool": "read", "p": "a.py"}, {"tool": "edit", "p": "b.py"}))
        rep = diff_checkpoints(b, c)
        self.assertFalse(rep.equivalent)
        self.assertEqual(rep.first_divergence_kind, "tool_history")
        self.assertEqual(rep.first_divergence_step, 1)
        self.assertIn("p", rep.tool_diff.field_diffs)

    def test_diffs_nested_memory_queue_reordering_and_workspace_hashes(self) -> None:
        b = AgentCheckpoint(
            "b",
            3,
            memory={"cfg": {"temp": 0.2}, "old": True},
            pending_tasks=("a", "b"),
            workspace_files={"m.py": "x=1", "del.py": "y=2"},
        )
        c = AgentCheckpoint(
            "c",
            3,
            memory={"cfg": {"temp": 0.7}, "new": 42},
            pending_tasks=("b", "a", "c"),
            workspace_files={"m.py": "x=2", "add.py": "z=3"},
        )
        rep = diff_checkpoints(b, c)
        self.assertIn("cfg.temp", rep.memory_diff.changed)
        self.assertIn("new", rep.memory_diff.added)
        self.assertIn("old", rep.memory_diff.removed)
        self.assertTrue(rep.queue_diff.order_changed)
        self.assertEqual(rep.queue_diff.added_tasks, ("c",))
        self.assertIn("m.py", rep.workspace_diff.modified_files)
        self.assertEqual(rep.workspace_diff.added_files, ("add.py",))
        self.assertEqual(rep.workspace_diff.removed_files, ("del.py",))

    def test_invalid_checkpoint_raises_error(self) -> None:
        with self.assertRaises(CheckpointFormatError):
            diff_checkpoints(AgentCheckpoint("", 0), AgentCheckpoint("c", 0))
        with self.assertRaises(CheckpointFormatError):
            diff_checkpoints(AgentCheckpoint("b", -1), AgentCheckpoint("c", 0))

    def test_cli_demo_and_input(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        self.assertFalse(json.loads(buf.getvalue())["report"]["equivalent"])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ckpts.json"
            p.write_text(
                json.dumps(
                    {
                        "baseline": {"checkpoint_id": "b1", "step_index": 1, "memory": {"k": 1}},
                        "candidate": {"checkpoint_id": "c1", "step_index": 1, "memory": {"k": 1}},
                    }
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = cli_main(["--input", str(p)])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(out.getvalue())["equivalent"])
