"""standin.py: Moeen's scripted stand-in model. Rules that imitate a model on ERP requests, so every test runs
offline with no key. Its answers are NOT a model's answers; the evaluation measures a real model.

Built up step by step: step 1 only answers a plain conversation.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import llm


def completion(model: str, content: str | None = None, tool_calls: list | None = None, prompt: Any = None) -> dict:
    """A Chat Completions response, with usage counted by the open tokenizer."""
    finish = "tool_calls" if tool_calls else "stop"
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = [{"id": f"call_{i + 1}_" + hashlib.md5(json.dumps(tc, sort_keys=True).encode()).hexdigest()[:6],
                              "type": "function",
                              "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"], ensure_ascii=False)}}
                             for i, tc in enumerate(tool_calls)]
    pt = llm.count_tokens(prompt)
    ct = llm.count_tokens(content or json.dumps(tool_calls or [], ensure_ascii=False))
    return {"id": "scripted-" + hashlib.md5(json.dumps(prompt, default=str).encode()).hexdigest()[:10],
            "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "finish_reason": finish, "message": msg}],
            "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}}


def reply(messages: list[dict], model: str = "scripted-stand-in", tools: list | None = None,
          response_format: dict | None = None, **_) -> dict:
    system = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "system")
    users = [m for m in messages if m["role"] == "user"]
    user = str(users[-1]["content"]) if users else ""
    prompt = {"messages": messages, "tools": tools}
    intro = re.search(r"Introduce yourself as:\s*\"([^\"]+)\"", system)
    if re.search(r"who are you|what are you|من أنت", user, re.I):
        return completion(model, intro.group(1) if intro else "I am a helpful assistant.", prompt=prompt)
    return completion(model, "I can help with purchase requests, invoices, leave, expenses, IT support, meetings, "
                             "tasks and correspondence.", prompt=prompt)
