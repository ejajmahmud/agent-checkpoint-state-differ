"""Structured differ for serialized agent checkpoints across memory, queues, tools, and files."""
import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


class CheckpointFormatError(ValueError):
    """Raised when serialized checkpoint structures are invalid."""


@dataclass(frozen=True)
class AgentCheckpoint:
    """Serialized snapshot of an agent execution state at a given step."""

    checkpoint_id: str
    step_index: int
    memory: Dict[str, Any] = field(default_factory=dict)
    pending_tasks: Tuple[str, ...] = ()
    tool_history: Tuple[Dict[str, Any], ...] = ()
    workspace_files: Dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MemoryDiff:
    """Recursive key-path diff over agent memory state."""

    added: Dict[str, Any]
    removed: Dict[str, Any]
    changed: Dict[str, Dict[str, Any]]

    @property
    def is_empty(self) -> bool:
        return not (self.added or self.removed or self.changed)

    def to_dict(self) -> Dict[str, Any]:
        return {"added": self.added, "removed": self.removed, "changed": self.changed}


@dataclass(frozen=True)
class QueueDiff:
    """Diff over pending task queues distinguishing drops/adds vs reordering."""

    added_tasks: Tuple[str, ...]
    removed_tasks: Tuple[str, ...]
    order_changed: bool

    @property
    def is_empty(self) -> bool:
        return not (self.added_tasks or self.removed_tasks or self.order_changed)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "added_tasks": list(self.added_tasks),
            "removed_tasks": list(self.removed_tasks),
            "order_changed": self.order_changed,
        }


@dataclass(frozen=True)
class ToolDivergence:
    """Pinpoints the earliest diverging tool call in execution history."""

    diverged: bool
    divergence_index: Optional[int]
    baseline_call: Optional[Dict[str, Any]]
    candidate_call: Optional[Dict[str, Any]]
    field_diffs: Dict[str, Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "diverged": self.diverged,
            "divergence_index": self.divergence_index,
            "baseline_call": self.baseline_call,
            "candidate_call": self.candidate_call,
            "field_diffs": self.field_diffs,
        }


@dataclass(frozen=True)
class WorkspaceDiff:
    """Diff over workspace file SHA-256 hashes."""

    added_files: Tuple[str, ...]
    removed_files: Tuple[str, ...]
    modified_files: Dict[str, Dict[str, str]]

    @property
    def is_empty(self) -> bool:
        return not (self.added_files or self.removed_files or self.modified_files)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "added_files": list(self.added_files),
            "removed_files": list(self.removed_files),
            "modified_files": self.modified_files,
        }


@dataclass(frozen=True)
class CheckpointDiffReport:
    """Complete state diff report between baseline and candidate checkpoints."""

    baseline_id: str
    candidate_id: str
    equivalent: bool
    first_divergence_kind: str
    first_divergence_step: Optional[int]
    memory_diff: MemoryDiff
    queue_diff: QueueDiff
    tool_diff: ToolDivergence
    workspace_diff: WorkspaceDiff
    summary: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "baseline_id": self.baseline_id,
            "candidate_id": self.candidate_id,
            "equivalent": self.equivalent,
            "first_divergence_kind": self.first_divergence_kind,
            "first_divergence_step": self.first_divergence_step,
            "memory_diff": self.memory_diff.to_dict(),
            "queue_diff": self.queue_diff.to_dict(),
            "tool_diff": self.tool_diff.to_dict(),
            "workspace_diff": self.workspace_diff.to_dict(),
            "summary": list(self.summary),
        }


def _flatten_dict(data: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    for k, v in sorted(data.items()):
        path = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict) and v:
            flat.update(_flatten_dict(v, path))
        else:
            flat[path] = v
    return flat


def _diff_memory(base_mem: Dict[str, Any], cand_mem: Dict[str, Any]) -> MemoryDiff:
    fb = _flatten_dict(base_mem)
    fc = _flatten_dict(cand_mem)
    added = {k: fc[k] for k in sorted(fc.keys() - fb.keys())}
    removed = {k: fb[k] for k in sorted(fb.keys() - fc.keys())}
    changed = {
        k: {"before": fb[k], "after": fc[k]}
        for k in sorted(fb.keys() & fc.keys())
        if fb[k] != fc[k]
    }
    return MemoryDiff(added=added, removed=removed, changed=changed)


def _diff_queue(base_q: Sequence[str], cand_q: Sequence[str]) -> QueueDiff:
    base_list = [str(x) for x in base_q]
    cand_list = [str(x) for x in cand_q]
    added = tuple(x for x in cand_list if x not in base_list)
    removed = tuple(x for x in base_list if x not in cand_list)
    common_base = [x for x in base_list if x in cand_list]
    common_cand = [x for x in cand_list if x in base_list]
    order_changed = common_base != common_cand
    return QueueDiff(added_tasks=added, removed_tasks=removed, order_changed=order_changed)


def _diff_tools(base_hist: Sequence[Dict[str, Any]], cand_hist: Sequence[Dict[str, Any]]) -> ToolDivergence:
    limit = min(len(base_hist), len(cand_hist))
    for idx in range(limit):
        b_call = base_hist[idx]
        c_call = cand_hist[idx]
        if b_call != c_call:
            field_diffs: Dict[str, Dict[str, Any]] = {}
            for key in sorted(set(b_call.keys()) | set(c_call.keys())):
                if b_call.get(key) != c_call.get(key):
                    field_diffs[str(key)] = {"before": b_call.get(key), "after": c_call.get(key)}
            return ToolDivergence(True, idx, b_call, c_call, field_diffs)

    if len(base_hist) != len(cand_hist):
        b_extra = base_hist[limit] if limit < len(base_hist) else None
        c_extra = cand_hist[limit] if limit < len(cand_hist) else None
        return ToolDivergence(
            True,
            limit,
            b_extra,
            c_extra,
            {"length": {"before": len(base_hist), "after": len(cand_hist)}},
        )
    return ToolDivergence(False, None, None, None, {})


def _normalize_hash(value: str) -> str:
    s = str(value)
    if len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s):
        return s.lower()
    if s.startswith("sha256:"):
        return s[7:].lower()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _diff_workspace(base_ws: Dict[str, str], cand_ws: Dict[str, str]) -> WorkspaceDiff:
    norm_b = {k: _normalize_hash(v) for k, v in base_ws.items()}
    norm_c = {k: _normalize_hash(v) for k, v in cand_ws.items()}
    added = tuple(sorted(norm_c.keys() - norm_b.keys()))
    removed = tuple(sorted(norm_b.keys() - norm_c.keys()))
    modified = {
        k: {"before_sha256": norm_b[k], "after_sha256": norm_c[k]}
        for k in sorted(norm_b.keys() & norm_c.keys())
        if norm_b[k] != norm_c[k]
    }
    return WorkspaceDiff(added_files=added, removed_files=removed, modified_files=modified)


def diff_checkpoints(baseline: AgentCheckpoint, candidate: AgentCheckpoint) -> CheckpointDiffReport:
    """Compare two agent checkpoints and pinpoint the earliest divergence point."""
    if not baseline.checkpoint_id.strip() or not candidate.checkpoint_id.strip():
        raise CheckpointFormatError("checkpoint_id must be non-empty for both checkpoints.")
    if baseline.step_index < 0 or candidate.step_index < 0:
        raise CheckpointFormatError("step_index must be non-negative.")

    mem_diff = _diff_memory(baseline.memory, candidate.memory)
    q_diff = _diff_queue(baseline.pending_tasks, candidate.pending_tasks)
    tool_diff = _diff_tools(baseline.tool_history, candidate.tool_history)
    ws_diff = _diff_workspace(baseline.workspace_files, candidate.workspace_files)

    summary: List[str] = []
    if tool_diff.diverged:
        summary.append(f"Tool history diverged at call index {tool_diff.divergence_index}")
    if not ws_diff.is_empty:
        summary.append(
            f"Workspace changed (+{len(ws_diff.added_files)}/-{len(ws_diff.removed_files)}/~{len(ws_diff.modified_files)})"
        )
    if not q_diff.is_empty:
        summary.append("Pending task queue diverged")
    if not mem_diff.is_empty:
        summary.append(
            f"Memory keys changed (+{len(mem_diff.added)}/-{len(mem_diff.removed)}/~{len(mem_diff.changed)})"
        )

    if tool_diff.diverged:
        first_kind = "tool_history"
        first_step = tool_diff.divergence_index
    elif not ws_diff.is_empty:
        first_kind = "workspace_files"
        first_step = min(baseline.step_index, candidate.step_index)
    elif not q_diff.is_empty:
        first_kind = "pending_tasks"
        first_step = min(baseline.step_index, candidate.step_index)
    elif not mem_diff.is_empty:
        first_kind = "memory"
        first_step = min(baseline.step_index, candidate.step_index)
    else:
        first_kind = "none"
        first_step = None

    equivalent = first_kind == "none"
    return CheckpointDiffReport(
        baseline_id=baseline.checkpoint_id.strip(),
        candidate_id=candidate.checkpoint_id.strip(),
        equivalent=equivalent,
        first_divergence_kind=first_kind,
        first_divergence_step=first_step,
        memory_diff=mem_diff,
        queue_diff=q_diff,
        tool_diff=tool_diff,
        workspace_diff=ws_diff,
        summary=tuple(summary),
    )
