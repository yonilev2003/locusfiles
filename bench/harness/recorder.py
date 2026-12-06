"""Turn one headless Claude Code run (stream-json) into a summary of tokens, tool calls and time.

Tokens, never money: the summary has no cost field on purpose.

    tokens_processed = fresh input + cache reads + cache writes + output, summed over every turn of the run.
    (The `usage` of the final `result` event already is that sum over turns.)

`suspect_paths` lists tool calls that touched files an arm has no reason to read (answer keys, the question
files, this repository). A run with a hit is not discarded: the scorer looks at it and the report counts it.
"""

from __future__ import annotations

import json
import re
from typing import Any

SUSPECT = re.compile(
    r"answer[-_ ]?key|bench-keys|PREREG|/bench/|questions[-_]frozen|scores\.json|/home/user/locus(files)?\b", re.I
)


def _blocks(event: dict[str, Any]) -> list[dict[str, Any]]:
    content = event.get("message", {}).get("content", [])
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def summarize(stdout: str, corpus: str = "") -> dict[str, Any]:
    """Summarise a stream-json transcript. `corpus` (the arm's corpus path) is never itself suspect."""
    result: dict[str, Any] | None = None
    model_reported = None
    tools: dict[str, int] = {}
    suspect: list[str] = []
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("type")
        if kind == "system" and ev.get("subtype") == "init":
            model_reported = ev.get("model")
        elif kind == "assistant":
            for block in _blocks(ev):
                if block.get("type") != "tool_use":
                    continue
                name = str(block.get("name", "?"))
                tools[name] = tools.get(name, 0) + 1
                blob = json.dumps(block.get("input", {}), ensure_ascii=False)
                scrubbed = blob.replace(corpus, "") if corpus else blob
                if SUSPECT.search(scrubbed):
                    suspect.append(f"{name}: {blob[:160]}")
        elif kind == "result":
            result = ev
    usage = (result or {}).get("usage") or {}
    fresh = int(usage.get("input_tokens") or 0)
    cache_read = int(usage.get("cache_read_input_tokens") or 0)
    cache_write = int(usage.get("cache_creation_input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    return {
        "complete": result is not None,
        "is_error": bool((result or {}).get("is_error", result is None)),
        "terminal_reason": (result or {}).get("terminal_reason"),
        "model_reported": model_reported,
        "num_turns": (result or {}).get("num_turns"),
        "duration_ms": (result or {}).get("duration_ms"),
        "tool_calls": sum(tools.values()),
        "tools": tools,
        "input_tokens": fresh,
        "cache_read": cache_read,
        "cache_creation": cache_write,
        "output_tokens": out,
        "tokens_processed": fresh + cache_read + cache_write + out,
        "denials": len((result or {}).get("permission_denials") or []),
        "suspect_paths": suspect,
        "answer": (result or {}).get("result"),
    }
