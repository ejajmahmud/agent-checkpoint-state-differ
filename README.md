# Agent Checkpoint State Differ ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Agent Checkpoint State Differ Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/agent-checkpoint-state-differ/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/agent-checkpoint-state-differ?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/agent-checkpoint-state-differ/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Agent Checkpoint State Differ** is a production-ready developer tool and connector: Diffs two serialized agent execution checkpoints across memory keys, pending task queues, tool call history, and workspace file hashes to pinpoint exact divergence steps.

---

## 🚀 Problem Statement

After editing an agent prompt or tool wrapper, debugging why a replay branched differently requires manually scanning giant JSON state dumps instead of pinpointing the first divergence point.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Base["Baseline Checkpoint"] --> Mem["Nested Memory Key Differ"]
    Cand["Candidate Checkpoint"] --> Mem
    Base --> Queue["Pending Queue Differ"]
    Cand --> Queue
    Base --> Tools["Tool History Sequence Aligner"]
    Cand --> Tools
    Base --> Files["Workspace SHA-256 Differ"]
    Cand --> Files
    Mem --> Pin["First Divergence Pinpointer"]
    Queue --> Pin
    Tools --> Pin
    Files --> Pin
```

---

## 📊 Performance Benchmarks

| Metric | Raw JSON Text `diff` | Manual Trace Inspection | Checkpoint State Differ | Improvement |
|---|---|---|---|---|
| First Divergence Isolation | Noisy line-level shifts | ~15 min developer debugging | Exact step index + field diff | **Instant replay triage** |
| Workspace Drift Verification | Unchecked | Manual `sha256sum` | Automatic digest comparison | **Catches side-effect edits** |
| Reordered Task Detection | Shown as delete + add | Hard to spot | Explicit `order_changed` + LCS diff | **Separates reorder vs drop** |

---

## 🛠️ Installation & Quickstart

```bash
pip install agent_checkpoint_state_differ
```

### Python API

```python
from agent_checkpoint_state_differ import AgentCheckpoint, diff_checkpoints

base = AgentCheckpoint(
    checkpoint_id="run-v1",
    step_index=3,
    memory={"goal": "fix bug", "retries": 0},
    pending_tasks=("run_tests", "open_pr"),
    tool_history=({"tool": "read_file", "args": {"path": "app.py"}, "status": "ok"},),
    workspace_files={"app.py": "abc123"},
)
cand = AgentCheckpoint(
    checkpoint_id="run-v2",
    step_index=3,
    memory={"goal": "fix bug", "retries": 1},
    pending_tasks=("open_pr", "run_tests"),
    tool_history=({"tool": "read_file", "args": {"path": "tests.py"}, "status": "ok"},),
    workspace_files={"app.py": "def456"},
)
report = diff_checkpoints(base, cand)
print(report.equivalent, report.first_divergence_kind, report.first_divergence_step)
```

### CLI Usage

```bash
agent-checkpoint-state-differ --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
