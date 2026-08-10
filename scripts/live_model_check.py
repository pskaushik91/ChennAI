"""Live per-model capability probe for every allow-listed model (P50/P51).

Deliberately NOT part of `make gate`. The gate is bounded product-behaviour smoke against the
configured model; this is a different concern — it asks the provider whether each model the UI
offers can still do what the agent loop needs. Folding it in would quietly widen a budget
`tests/CLAUDE.md` pins.

For each model in ALLOWED_MODELS it asserts:
  1. a plain call succeeds and the provider's echoed `resp.model` confirms which model served it;
  2. a call WITH a function tool succeeds and returns `finish_reason="tool_calls"` — the agent loop
     is useless otherwise;
  3. for any model carrying quirks, the NEGATIVE case: the same tool call without those kwargs must
     fail. That is what keeps `model_call_kwargs` load-bearing rather than decorative, and it is the
     canary if a provider ever stops needing it.

The echo is matched by PREFIX, not equality: nano echoes a dated alias (gpt-5.4-nano-2026-03-17)
while Luna echoes gpt-5.6-luna exactly.

No endpoint or key is hard-coded — the client comes from the one platform factory. Model names are
printed on purpose: the root LLM/secrets and acceptance rules require acceptance to name the model
actually used, and `redact_text`
does not treat model names as secrets.

Run: `make model-check`
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chennai_platform.shared.config import ALLOWED_MODELS, load_config  # noqa: E402
from chennai_platform.shared.llm import get_async_llm_client, model_call_kwargs  # noqa: E402

PING_TOOL = [{
    "type": "function",
    "function": {
        "name": "get_utilization",
        "description": "Return the NSE utilization percentage for a counterparty.",
        "parameters": {
            "type": "object",
            "properties": {"counterparty_id": {"type": "string"}},
            "required": ["counterparty_id"],
        },
    },
}]
TOOL_PROMPT = [{"role": "user", "content": "Get the utilization for counterparty GS_001_NYC."}]
PLAIN_PROMPT = [{"role": "user", "content": "Reply with the single word: ready."}]

failures: list[str] = []


def _fail(msg: str) -> None:
    print(f"  ✗ {msg}")
    failures.append(msg)


def _served(resp, model: str) -> bool:
    """Did the provider actually serve the model we asked for? (dated aliases count.)"""
    got = getattr(resp, "model", "") or ""
    return got == model or got.startswith(model)


async def check_model(llm, model: str) -> None:
    kwargs = model_call_kwargs(model)
    shown = ", ".join(f"{k}={v!r}" for k, v in kwargs.items()) or "no extra kwargs"
    print(f"\n{model}  ({shown})")

    # 1. plain call — proves the model exists and is reachable
    try:
        resp = await llm.chat.completions.create(
            model=model, temperature=0, messages=PLAIN_PROMPT, **kwargs)
    except Exception as e:
        _fail(f"{model}: plain call failed — {type(e).__name__}: {str(e)[:200]}")
        return
    if not _served(resp, model):
        _fail(f"{model}: provider served {getattr(resp, 'model', '?')!r} instead")
        return
    print(f"  ✓ plain call served by {resp.model}")

    # 2. tool call — the capability the tool-first loop actually depends on
    try:
        resp = await llm.chat.completions.create(
            model=model, temperature=0, messages=TOOL_PROMPT,
            tools=PING_TOOL, tool_choice="auto", **kwargs)
    except Exception as e:
        _fail(f"{model}: TOOL call failed — {type(e).__name__}: {str(e)[:200]}. "
              f"Every specialist would fail for a user who selected this model.")
        return
    choice = resp.choices[0]
    names = [t.function.name for t in (choice.message.tool_calls or [])]
    if choice.finish_reason != "tool_calls" or "get_utilization" not in names:
        _fail(f"{model}: tool call did not produce a tool_calls response "
              f"(finish_reason={choice.finish_reason}, tools={names})")
        return
    if not _served(resp, model):
        _fail(f"{model}: tool call served by {getattr(resp, 'model', '?')!r} instead")
        return
    print(f"  ✓ tool call served by {resp.model} -> finish_reason=tool_calls, called {names[0]}")

    # 3. negative control — only meaningful for a model that declares quirks
    if not kwargs:
        print("  · no quirks declared, so no negative case to check")
        return
    try:
        await llm.chat.completions.create(
            model=model, temperature=0, messages=TOOL_PROMPT,
            tools=PING_TOOL, tool_choice="auto")  # deliberately WITHOUT model_call_kwargs
    except Exception as e:
        print(f"  ✓ negative control: without {shown} the same tool call raises "
              f"{type(e).__name__} — the quirk is still required")
    else:
        _fail(f"{model}: the tool call SUCCEEDED without {shown}. The provider no longer needs "
              f"this quirk — revisit MODEL_CALL_KWARGS in platform/chennai_platform/shared/llm.py "
              f"and P50 rather than leaving dead compensation in every call site.")


async def main() -> None:
    cfg = load_config()  # values never printed
    models = sorted(ALLOWED_MODELS)
    print(f"Live model check — allow-listed models: {', '.join(models)}")
    print(f"Configured default model: {cfg.openai_model}")

    llm = get_async_llm_client()
    try:
        for model in models:
            await check_model(llm, model)
    finally:
        await llm.close()

    if failures:
        print(f"\n✗ MODEL CHECK FAILED ({len(failures)} problem(s)):")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)

    print(f"\n✓ MODEL CHECK PASSED — every allow-listed model was served by the provider and can "
          f"drive a tool call: {', '.join(models)}")


if __name__ == "__main__":
    asyncio.run(main())
