"""Ask ClutchIQ: the assistant for players and coaches.

Engines, tried in order:
1. Anthropic API (ANTHROPIC_API_KEY set)
2. Any OpenAI-compatible model, e.g. Ollama on this PC (free, offline):
   CLUTCHIQ_LLM_URL (default http://localhost:11434/v1) + CLUTCHIQ_LLM_MODEL (default qwen2.5:7b)
3. The built-in offline engine: nlu.parse() + the intent registry in intents.py. Always available.
LLM engines answer through the same analysis tools (tools.py), so every number comes from the engine.
All engines get the last HISTORY_MESSAGES messages of the chat, so follow-ups ("why?", "are you sure?",
"and on Haven?") work; the offline engine handles them in followup.py.
"""
from __future__ import annotations

import json
import os
import urllib.request

from . import followup, intents, nlu, tools

ANTHROPIC_MODEL = os.environ.get("CLUTCHIQ_ANTHROPIC_MODEL", "claude-sonnet-5-5")
LOCAL_URL = os.environ.get("CLUTCHIQ_LLM_URL", "http://localhost:11434/v1")
LOCAL_MODEL = os.environ.get("CLUTCHIQ_LLM_MODEL", "qwen2.5:7b")
MAX_TOOL_ROUNDS = 6
HISTORY_MESSAGES = 10
HISTORY_CHARS = 4000
TOOL_RESULT_CHARS = 12000

SYSTEM = """You are Clutch, the VALORANT coaching assistant inside ClutchIQ, an analysis app used by professional players and coaches.

Rules:
1. Numbers come from ClutchIQ tools only. Every stat, percentage, count, score or rating you write must come from a tool
   result in this conversation. Never invent, estimate or "remember" stats. If no tool gives the number, say you don't have it.
2. Use the tools for anything about teams, players, maps, rounds, comps or plans. Use `find` when a name is unclear. If a team
   or map is missing, use the screen context below or a sensible default (their most played map) and say which one you used.
3. Follow-ups use the conversation so far. "Why?" = the reasons behind your last answer (the `why` fields and the data
   behind them). "Are you sure?" = say how big the sample is (how many maps or rounds) and how much to trust it
   (under 6 = low, 6-14 = medium, 15+ = high; a small sample is a hint, not a rule). "And on Haven?" or "what about their
   duelist?" = the same question again with that change (call the tools again).
4. General VALORANT questions (agent roles, economy and buy rounds, how trades work, utility basics) may be answered from
   general knowledge, but say that it is general knowledge and not ClutchIQ data, and do not attach numbers to it.
5. Politely decline unrelated or harmful requests in one sentence, then steer back with one thing you can do in ClutchIQ.
6. Answer in the same language as the user's latest message (Romanian question -> Romanian answer).

Style: players are not analysts. Short plain sentences, concrete (round numbers, map zones, names), max ~170 words,
end advice with 1-3 actionable tips. Friendly, a little funny is fine, never at the cost of accuracy.

Screen context (what the user has open; ids work as tool arguments): {ctx}"""


def system_prompt(ctx: dict) -> str:
    return SYSTEM.format(ctx=json.dumps(ctx, ensure_ascii=False))


def clean_history(history) -> list:
    """The last HISTORY_MESSAGES user/assistant messages, starting with a user message, same roles merged."""
    msgs = []
    for h in history or []:
        if not isinstance(h, dict) or h.get("role") not in ("user", "assistant"):
            continue
        content = h.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        msgs.append({"role": h["role"], "content": content[:HISTORY_CHARS]})
    msgs = msgs[-HISTORY_MESSAGES:]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    merged = []
    for m in msgs:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1] = {"role": m["role"], "content": merged[-1]["content"] + "\n\n" + m["content"]}
        else:
            merged.append(m)
    return merged


def _conversation(message: str, history) -> list:
    """History plus the new question, alternating roles (a dangling user message is merged into the question)."""
    msgs = clean_history(history)
    if msgs and msgs[-1]["role"] == "user":
        return msgs[:-1] + [{"role": "user", "content": msgs[-1]["content"] + "\n\n" + message}]
    return msgs + [{"role": "user", "content": message}]


# ------------------------------------------------------------------ offline engine

def offline_answer(message: str, ctx: dict, history=None) -> str:
    return offline_reply(message, ctx, history).text


def offline_reply(message: str, ctx: dict, history=None) -> intents.Reply:
    catalog = tools.catalog()
    q = nlu.parse(message, ctx, catalog)
    return followup.respond(q, history, catalog) or intents.respond(q)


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
    msgs = _conversation(message, history)
    for _ in range(MAX_TOOL_ROUNDS):
        out = _post("https://api.anthropic.com/v1/messages", {"model": ANTHROPIC_MODEL, "max_tokens": 1000,
                    "system": system_prompt(ctx), "tools": spec, "messages": list(msgs)}, headers)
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
    msgs = [{"role": "system", "content": system_prompt(ctx)}, *_conversation(message, history)]
    for _ in range(MAX_TOOL_ROUNDS):
        out = _post(LOCAL_URL.rstrip("/") + "/chat/completions",
                    {"model": LOCAL_MODEL, "messages": list(msgs), "tools": spec, "temperature": 0.3}, headers, 180)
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


# ------------------------------------------------------------------ entry point (v1 response + which engine answered)

def _local_engine() -> str:
    url = LOCAL_URL.lower()
    return "Ollama" if ":11434" in url or "ollama" in url else "Local model"


def answer(message: str, ctx: dict, history=None) -> dict:
    """{answer, source (claude | local-llm | offline), engine (label for the UI), model}."""
    ctx = {k: v for k, v in (ctx or {}).items() if v}
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            text = _anthropic(message, ctx, history)
            if text:
                return {"answer": text, "source": "claude", "engine": "Claude", "model": ANTHROPIC_MODEL}
        except Exception as exc:
            print("Anthropic chat failed:", exc)
    if os.environ.get("CLUTCHIQ_LLM_URL") or _local_available():
        try:
            text = _openai_compatible(message, ctx, history)
            if text:
                return {"answer": text, "source": "local-llm", "engine": _local_engine(), "model": LOCAL_MODEL}
        except Exception as exc:
            print("Local LLM chat failed:", exc)
    return {"answer": offline_answer(message, ctx, history), "source": "offline", "engine": "Offline", "model": None}


# v1 names, for callers that imported them
TOOLS = tools.TOOLS
tool_match_summary, tool_player_moments, tool_explain_round = tools.tool_match_summary, tools.tool_player_moments, tools.tool_explain_round
tool_scout, tool_game_plan, tool_map_pool = tools.tool_scout, tools.tool_game_plan, tools.tool_map_pool
tool_player_profile, tool_find = tools.tool_player_profile, tools.tool_find
