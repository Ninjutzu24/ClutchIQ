"""Ask ClutchIQ: the assistant for players and coaches.

Engines, tried in order:
1. Anthropic API (ANTHROPIC_API_KEY set)
2. Any OpenAI-compatible model, e.g. Ollama on this PC (free, offline):
   CLUTCHIQ_LLM_URL (default http://localhost:11434/v1) + CLUTCHIQ_LLM_MODEL (default qwen2.5:7b)
3. The built-in offline engine: nlu.parse() + the intent registry in intents.py. Always available.
LLM engines answer through the same analysis tools (tools.py), so every number comes from the engine.
"""
from __future__ import annotations

import json
import os
import urllib.request

from . import intents, nlu, tools

ANTHROPIC_MODEL = os.environ.get("CLUTCHIQ_ANTHROPIC_MODEL", "claude-sonnet-5-5")
LOCAL_URL = os.environ.get("CLUTCHIQ_LLM_URL", "http://localhost:11434/v1")
LOCAL_MODEL = os.environ.get("CLUTCHIQ_LLM_MODEL", "qwen2.5:7b")
MAX_TOOL_ROUNDS = 6
HISTORY_TURNS = 6
TOOL_RESULT_CHARS = 12000

SYSTEM = """You are ClutchIQ, the assistant coach inside a VALORANT analysis app used by professional players.
Answer in the SAME LANGUAGE as the user's message. Players are not analysts: short plain sentences, concrete
(round numbers, map zones, names), max ~170 words, finish with 1-3 actionable tips. Use tools to get numbers and only
quote numbers that tools returned. If a team or map is missing, make a sensible choice (most played map) and say so.
You may be friendly and a little funny, but stay useful. Screen context: {ctx}"""


# ------------------------------------------------------------------ offline engine

def offline_answer(message: str, ctx: dict) -> str:
    return offline_reply(message, ctx).text


def offline_reply(message: str, ctx: dict) -> intents.Reply:
    return intents.respond(nlu.parse(message, ctx, tools.catalog()))


# ------------------------------------------------------------------ LLM engines (tool calling)

def _post(url: str, body: dict, headers: dict, timeout: int = 90) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _tool_json(name: str, args) -> str:
    return json.dumps(tools.run_tool(name, args), default=str)[:TOOL_RESULT_CHARS]


def _schema(props: dict) -> dict:
    return {"type": "object", "properties": {k: {"type": t} for k, t in props.items()}}


def _anthropic(message: str, ctx: dict, history) -> str | None:
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    spec = [{"name": n, "description": d, "input_schema": _schema(p)} for n, (_, d, p) in tools.TOOLS.items()]
    msgs = [*(history or [])[-HISTORY_TURNS:], {"role": "user", "content": message}]
    for _ in range(MAX_TOOL_ROUNDS):
        out = _post("https://api.anthropic.com/v1/messages", {"model": ANTHROPIC_MODEL, "max_tokens": 1000,
                    "system": SYSTEM.format(ctx=json.dumps(ctx)), "tools": spec, "messages": msgs}, headers)
        msgs.append({"role": "assistant", "content": out["content"]})
        calls = [b for b in out["content"] if b.get("type") == "tool_use"]
        if not calls:
            return "".join(b.get("text", "") for b in out["content"])
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": c["id"],
                                                   "content": _tool_json(c["name"], c["input"])} for c in calls]})
    return None


def _local_available() -> bool:
    try:
        urllib.request.urlopen(LOCAL_URL.rstrip("/") + "/models", timeout=1.5)
        return True
    except Exception:
        return False


def _openai_compatible(message: str, ctx: dict, history) -> str | None:
    headers = {"authorization": "Bearer " + os.environ.get("CLUTCHIQ_LLM_KEY", "ollama")}
    spec = [{"type": "function", "function": {"name": n, "description": d, "parameters": _schema(p)}}
            for n, (_, d, p) in tools.TOOLS.items()]
    msgs = [{"role": "system", "content": SYSTEM.format(ctx=json.dumps(ctx))}, *(history or [])[-HISTORY_TURNS:],
            {"role": "user", "content": message}]
    for _ in range(MAX_TOOL_ROUNDS):
        out = _post(LOCAL_URL.rstrip("/") + "/chat/completions",
                    {"model": LOCAL_MODEL, "messages": msgs, "tools": spec, "temperature": 0.3}, headers, 180)
        m = out["choices"][0]["message"]
        calls = m.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            return m.get("content")
        for c in calls:
            fn = c["function"]
            args = fn.get("arguments") or "{}"
            args = json.loads(args) if isinstance(args, str) else args
            msgs.append({"role": "tool", "tool_call_id": c.get("id", fn["name"]), "name": fn["name"],
                         "content": _tool_json(fn["name"], args)})
    return None


# ------------------------------------------------------------------ entry point (same response as v1)

def answer(message: str, ctx: dict, history=None) -> dict:
    ctx = {k: v for k, v in (ctx or {}).items() if v}
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            text = _anthropic(message, ctx, history)
            if text:
                return {"answer": text, "source": "claude"}
        except Exception as exc:
            print("Anthropic chat failed:", exc)
    if os.environ.get("CLUTCHIQ_LLM_URL") or _local_available():
        try:
            text = _openai_compatible(message, ctx, history)
            if text:
                return {"answer": text, "source": "local-llm"}
        except Exception as exc:
            print("Local LLM chat failed:", exc)
    return {"answer": offline_answer(message, ctx), "source": "offline"}


# v1 names, for callers that imported them
TOOLS = tools.TOOLS
tool_match_summary, tool_player_moments, tool_explain_round = tools.tool_match_summary, tools.tool_player_moments, tools.tool_explain_round
tool_scout, tool_game_plan, tool_map_pool = tools.tool_scout, tools.tool_game_plan, tools.tool_map_pool
tool_player_profile, tool_find = tools.tool_player_profile, tools.tool_find
