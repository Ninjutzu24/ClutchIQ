"""Ask ClutchIQ: the assistant for players and coaches.

The facts come from ClutchIQ; a language model is only used for what ClutchIQ cannot answer.
1. The offline engine (nlu.parse() + followup.py + the intent registry in intents.py) reads the question
   first, with the last HISTORY_MESSAGES messages of the chat for follow-ups ("why?", "and on Haven?").
2. Route:
   - facts: it answered (a known intent, a follow-up, a role question or a glossary concept) -> its text is shown
     as it is, with no language model (a small model rewording it got numbers and subjects wrong);
   - general: another general-knowledge question (crosshair placement, peeking) -> the model answers from general
     knowledge, and the reply starts with "General VALORANT knowledge, not from the match data:";
   - tools: anything else -> the model with the chat history and the analysis tools (tools.py).
3. Number guard (guard.py): every number of a model reply must be in the tool results or the question;
   otherwise the reply is discarded (and logged) and the offline answer is shown.
Models, tried in order: Anthropic API (ANTHROPIC_API_KEY), then any OpenAI-compatible model such as Ollama on
this PC (CLUTCHIQ_LLM_URL, default http://localhost:11434/v1, + CLUTCHIQ_LLM_MODEL, default qwen2.5:7b), which
gets LOCAL_TIMEOUT seconds in total. Without a model, or when it fails, the offline answer is shown.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.request

from . import followup, glossary, guard, intents, nlu, tools
from .texts import L, T

log = logging.getLogger("clutchiq.chat")

ANTHROPIC_MODEL = os.environ.get("CLUTCHIQ_ANTHROPIC_MODEL", "claude-sonnet-5-5")
LOCAL_URL = os.environ.get("CLUTCHIQ_LLM_URL", "http://localhost:11434/v1")
LOCAL_MODEL = os.environ.get("CLUTCHIQ_LLM_MODEL", "qwen2.5:7b")
LOCAL_TIMEOUT = int(os.environ.get("CLUTCHIQ_LLM_TIMEOUT", "60"))      # seconds for the whole answer, then offline
CLAUDE_TIMEOUT = 90
MAX_TOOL_ROUNDS = 6
HISTORY_MESSAGES = 10
HISTORY_CHARS = 4000
TOOL_RESULT_CHARS = 12000

SYSTEM = """You are Clutch, the VALORANT coaching assistant inside ClutchIQ, an analysis app used by professional players and coaches.

Rules:
1. Numbers come from ClutchIQ tools only. Every stat, percentage, count, score or rating you write must come from a tool
   result in this conversation. Never invent, estimate or "remember" stats. If no tool gives the number, say you don't have it.
   Your reply is checked automatically: if it has a number that is in no tool result, it is thrown away.
2. Use the tools for anything about teams, players, maps, rounds, comps or plans. Use `find` when a name is unclear. If a team
   or map is missing, use the screen context below or a sensible default (their most played map) and say which one you used.
3. Follow-ups use the conversation so far. "Why?" = the reasons behind your last answer (the `why` fields and the data
   behind them). "Are you sure?" = say how big the sample is (how many maps or rounds) and how much to trust it
   (under 6 = low, 6-14 = medium, 15+ = high; a small sample is a hint, not a rule). "And on Haven?" or "what about their
   duelist?" = the same question again with that change (call the tools again).
4. General VALORANT questions (agent roles, economy and buy rounds, how trades work, utility basics) may be answered from
   general knowledge, but say that it is general knowledge and not ClutchIQ data, and do not attach numbers to it.
5. Politely decline unrelated or harmful requests in one sentence, then steer back with one thing you can do in ClutchIQ.
6. Answer in the same language as the user's latest message, never in another one. This turn: answer in {lang}.

Style: players are not analysts. Short plain sentences, concrete (round numbers, map zones, names), max ~170 words,
end advice with 1-3 actionable tips. Friendly, a little funny is fine, never at the cost of accuracy.

Screen context (what the user has open; ids work as tool arguments): {ctx}"""


GENERAL = """You are Clutch, the VALORANT coaching assistant inside ClutchIQ. The user asks a general VALORANT question
(agent roles, economy and buy rounds, how trades work, utility, positioning). Answer it from general game knowledge.

Rules:
1. Start the reply with exactly: "{prefix}"
2. This is not ClutchIQ match data: write no numbers or digits at all (no stats, percentages, credits, seconds or counts).
3. Short and concrete: max ~120 words, plain sentences or 2-4 bullets, end with one practical tip.
4. If the question is not about VALORANT, decline in one sentence and offer one thing ClutchIQ can do.
5. This turn: answer in {lang}."""

LANGUAGES = {"en": "English", "ro": "Romanian"}
OPEN_INTENTS = ("help", "followup_none")      # the offline engine has no facts for these
is_general = glossary.is_general              # general VALORANT question (no team, player, map, round, 'we/their')


def system_prompt(ctx: dict, lang: str = "en") -> str:
    return SYSTEM.format(ctx=json.dumps(ctx, ensure_ascii=False), lang=LANGUAGES.get(lang, "English"))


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


# ------------------------------------------------------------------ offline engine and routing

def route(message: str, ctx: dict, history=None) -> tuple:
    """(mode, query, offline reply): mode is 'facts', 'general' or 'tools' (see the module docstring)."""
    catalog = tools.catalog()
    q = nlu.parse(message, ctx, catalog)
    r = followup.respond(q, history, catalog) or intents.respond(q)
    if r.intent not in OPEN_INTENTS:
        return "facts", q, r
    return ("general" if r.intent == "help" and is_general(q) else "tools"), q, r


def offline_answer(message: str, ctx: dict, history=None) -> str:
    return offline_reply(message, ctx, history).text


def offline_reply(message: str, ctx: dict, history=None) -> intents.Reply:
    return route(message, ctx, history)[2]


def with_general_prefix(text: str, lang: str) -> str:
    """`text` starting with the general-knowledge label of `lang` (once, whatever label the model wrote)."""
    text = text.strip()
    for t in T.values():
        p = t["general_prefix"]
        if text.lower().startswith(p.lower()):
            text = text[len(p):].lstrip()
    return L(lang)["general_prefix"] + " " + text


# ------------------------------------------------------------------ LLM engines

def _post(url: str, body: dict, headers: dict, timeout: float = 90) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _left(deadline: float) -> float:
    """Seconds left before the deadline; TimeoutError when none."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("no time left")
    return left


def _tool_json(name: str, args) -> str:
    return json.dumps(tools.run_tool(name, args), default=str)[:TOOL_RESULT_CHARS]


def _schema(props: dict) -> dict:
    return {"type": "object", "properties": {k: {"type": t} for k, t in props.items()}}


def _anthropic(system: str, msgs: list, use_tools: bool, deadline: float, seen: list) -> str | None:
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    spec = [{"name": n, "description": d, "input_schema": _schema(p)} for n, (_, d, p) in tools.TOOLS.items()]
    msgs = list(msgs)
    for _ in range(MAX_TOOL_ROUNDS):
        body = {"model": ANTHROPIC_MODEL, "max_tokens": 1000, "system": system, "messages": list(msgs)}
        out = _post("https://api.anthropic.com/v1/messages", body | ({"tools": spec} if use_tools else {}), headers, _left(deadline))
        msgs.append({"role": "assistant", "content": out["content"]})
        calls = [b for b in out["content"] if b.get("type") == "tool_use"]
        if not calls:
            return "".join(b.get("text", "") for b in out["content"])
        results = []
        for c in calls:
            seen.append(_tool_json(c["name"], c["input"]))
            results.append({"type": "tool_result", "tool_use_id": c["id"], "content": seen[-1]})
        msgs.append({"role": "user", "content": results})
    return None


def _local_available() -> bool:
    try:
        urllib.request.urlopen(LOCAL_URL.rstrip("/") + "/models", timeout=1.5)
        return True
    except Exception:
        return False


def _openai_compatible(system: str, msgs: list, use_tools: bool, deadline: float, seen: list) -> str | None:
    headers = {"authorization": "Bearer " + os.environ.get("CLUTCHIQ_LLM_KEY", "ollama")}
    spec = [{"type": "function", "function": {"name": n, "description": d, "parameters": _schema(p)}}
            for n, (_, d, p) in tools.TOOLS.items()]
    msgs = [{"role": "system", "content": system}, *msgs]
    for _ in range(MAX_TOOL_ROUNDS):
        body = {"model": LOCAL_MODEL, "messages": list(msgs), "temperature": 0.3 if use_tools else 0.1}
        out = _post(LOCAL_URL.rstrip("/") + "/chat/completions", body | ({"tools": spec} if use_tools else {}), headers, _left(deadline))
        m = out["choices"][0]["message"]
        calls = m.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            return m.get("content")
        for c in calls:
            fn = c["function"]
            args = fn.get("arguments") or "{}"
            args = json.loads(args) if isinstance(args, str) else args
            seen.append(_tool_json(fn["name"], args))
            msgs.append({"role": "tool", "tool_call_id": c.get("id", fn["name"]), "name": fn["name"], "content": seen[-1]})
    return None


def _local_engine() -> str:
    url = LOCAL_URL.lower()
    return "Ollama" if ":11434" in url or "ollama" in url else "Local model"


def _engines() -> list:
    """(label, model, source, function, timeout) of the models that can answer, in order."""
    out = []
    if os.environ.get("ANTHROPIC_API_KEY"):
        out.append(("Claude", ANTHROPIC_MODEL, "claude", _anthropic, CLAUDE_TIMEOUT))
    if os.environ.get("CLUTCHIQ_LLM_URL") or _local_available():
        out.append((_local_engine(), LOCAL_MODEL, "local-llm", _openai_compatible, LOCAL_TIMEOUT))
    return out


def engine_info() -> dict:
    """Which model will think about the next question (for "Thinking with Ollama…" in the chat)."""
    for label, model, _, _, timeout in _engines():
        return {"engine": label, "model": model, "timeout": timeout}
    return {"engine": "Offline", "model": None, "timeout": None}


def _prompt(mode: str, message: str, ctx: dict, history, lang: str) -> tuple:
    """(system prompt, messages, use tools) for a route the offline engine cannot answer."""
    name = LANGUAGES.get(lang, "English")
    if mode == "general":
        return GENERAL.format(lang=name, prefix=L(lang)["general_prefix"]), _conversation(message, history), False
    return system_prompt(ctx, lang), _conversation(message, history), True


def _is_timeout(exc: Exception) -> bool:
    return isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError) or "timed out" in str(exc)


# ------------------------------------------------------------------ entry point (v1 response + which engine answered)

def answer(message: str, ctx: dict, history=None) -> dict:
    """{answer, source (claude | local-llm | offline), engine (label for the UI), model, mode (facts | general | tools |
    offline), intent (of the offline answer), fallback (None | guard | timeout | error: why a model's reply was not used),
    rejected_engine, unverified}."""
    ctx = {k: v for k, v in (ctx or {}).items() if v}
    start = time.monotonic()                       # the time budget covers the whole answer, offline facts included
    try:
        mode, q, offline = route(message, ctx, history)
        lang = q.lang
    except Exception as exc:                       # e.g. cache not built: the model can still try with its tools
        log.warning("offline engine failed: %s", exc)
        mode, offline, lang = "tools", None, nlu.detect_lang(message)
    if mode == "facts":                            # ClutchIQ knows the answer: shown as it is, no model
        return dict(_offline(message, ctx, history, offline), mode="facts")
    failure = None
    for label, model, source, run, timeout in _engines():
        system, msgs, use_tools = _prompt(mode, message, ctx, history, lang)
        seen: list = []
        try:
            text = run(system, msgs, use_tools, start + timeout, seen)
        except Exception as exc:
            failure = ("timeout" if _is_timeout(exc) else "error", label)
            log.warning("%s chat %s: %s", label, "timed out" if failure[0] == "timeout" else "failed", exc)
            continue
        if not text or not text.strip():
            failure = ("error", label)
            continue
        if mode == "general":
            text = with_general_prefix(text, lang)
        bad = guard.unverified(text, message, *seen)
        if bad:
            log.warning("number guard rejected the %s reply (%s) to %r: %s not in the data. Reply: %r",
                        label, mode, message, ", ".join(bad), text[:500])
            return _offline(message, ctx, history, offline, ("guard", label), bad)
        return {"answer": text.strip(), "source": source, "engine": label, "model": model, "mode": mode,
                "intent": offline.intent if offline else None, "fallback": None, "rejected_engine": None, "unverified": []}
    return _offline(message, ctx, history, offline, failure)


def _offline(message, ctx, history, offline, failure=None, bad=()) -> dict:
    reply = offline or offline_reply(message, ctx, history)
    return {"answer": reply.text, "source": "offline", "engine": "Offline", "model": None, "mode": "offline", "intent": reply.intent,
            "fallback": failure[0] if failure else None, "rejected_engine": failure[1] if failure else None, "unverified": list(bad)}


# v1 names, for callers that imported them
TOOLS = tools.TOOLS
tool_match_summary, tool_player_moments, tool_explain_round = tools.tool_match_summary, tools.tool_player_moments, tools.tool_explain_round
tool_scout, tool_game_plan, tool_map_pool = tools.tool_scout, tools.tool_game_plan, tools.tool_map_pool
tool_player_profile, tool_find = tools.tool_player_profile, tools.tool_find
