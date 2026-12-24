"""One place that sends a prompt to an AI and gets a pydantic object back.

AI_PROVIDER picks who answers the fix writer and the judge:
- "openai" (default): the OpenAI API (needs OPENAI_API_KEY).
- "copilot": GitHub Copilot through the Copilot SDK (microsoft-copilot-sdk). It runs on
  your Copilot plan's AI credits instead of an OpenAI bill. Auth comes from
  COPILOT_GITHUB_TOKEN (or GH_TOKEN / GITHUB_TOKEN, or your `gh` login when run outside
  Docker). See "Running on GitHub Copilot instead of OpenAI" in README.md.

Triage can use Copilot too (TRIAGE_PROVIDER in triage/decision.py), via ask_copilot().

The Copilot SDK is really an agent with tools (shell, files, web). We only want text in
and JSON out, because the input comes from possibly hacked machines, so every session
turns all tools off, replaces the agent's system prompt with ours, and runs in an empty
temporary folder that is deleted afterwards.
"""

import asyncio
import os
import tempfile

from openai import OpenAI
from pydantic import BaseModel

from usage import record

AI_PROVIDER = os.getenv("AI_PROVIDER", "openai").strip().lower()  # openai or copilot
COPILOT_MODEL = os.getenv("COPILOT_MODEL", "auto")  # Student and Free plans can only use "auto"
COPILOT_TIMEOUT = 300  # seconds to wait for one answer (a fix script can take a while)


def ask(purpose, model, instructions, text, schema, effort, client_id):
    """Ask the configured AI (AI_PROVIDER) and return an instance of `schema`.

    `model` and `effort` are the OpenAI settings; the Copilot path uses COPILOT_MODEL.
    """
    if AI_PROVIDER == "copilot":
        return ask_copilot(purpose, instructions, text, schema, client_id)
    response = OpenAI().responses.parse(
        model=model,
        instructions=instructions,
        input=text,
        reasoning={"effort": effort},
        text_format=schema,
    )
    record(purpose, model, response.usage.input_tokens, response.usage.output_tokens, client_id)
    return response.output_parsed


def ask_copilot(purpose, instructions, text, schema, client_id):
    """Ask GitHub Copilot and return an instance of `schema`. Tries once more if the reply doesn't fit."""
    try:
        return asyncio.run(_copilot_call(purpose, instructions, text, schema, client_id))
    except ValueError:  # no answer, or JSON that doesn't fit the schema (ValidationError)
        return asyncio.run(_copilot_call(purpose, instructions, text, schema, client_id))


async def _copilot_call(purpose, instructions, text, schema, client_id):
    """One Copilot session: no tools, our instructions as the whole system prompt, JSON answer."""
    from copilot import CopilotClient, RuntimeConnection  # only needed when Copilot is used

    usage = []  # one entry per model call Copilot makes for us

    def on_event(event):
        if type(event.data).__name__ == "AssistantUsageData":
            usage.append(event.data)

    with tempfile.TemporaryDirectory(prefix="boombox-copilot-") as folder:
        # A separate runtime process (not in-process), so a crash in it can't take the API down.
        runtime = RuntimeConnection.for_spawned_stdio(base_directory=folder, working_directory=folder)
        async with CopilotClient(mode="empty", runtime=runtime) as client:
            async with await client.create_session(
                model=COPILOT_MODEL,
                system_message={"mode": "replace", "content": instructions},
                tools={"available_tools": []},  # no shell, files, web or anything else
                working_directory=folder,
                enable_config_discovery=False,
            ) as session:
                session.on(on_event)
                try:
                    reply = await session.send_and_wait(
                        text, response_schema=strict_schema(schema), timeout=COPILOT_TIMEOUT
                    )
                finally:
                    save_copilot_usage(purpose, usage, client_id)
    if reply is None:
        raise ValueError("Copilot finished without an answer")
    return schema.model_validate_json(reply.data.content)


def strict_schema(schema):
    """The JSON schema of a pydantic model, with every object closed (OpenAI models require it)."""

    def close(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
            for value in node.values():
                close(value)
        elif isinstance(node, list):
            for value in node:
                close(value)

    result = schema.model_json_schema()
    close(result)
    return result


def save_copilot_usage(purpose, usage, client_id):
    """Record a Copilot call's tokens, and its cost in dollars (Copilot AI credits are $0.01 each)."""
    if not usage:
        record(purpose, f"copilot/{COPILOT_MODEL}", 0, 0, client_id)
        return
    nano_credits = sum((u.copilot_usage.total_nano_aiu or 0) for u in usage if u.copilot_usage)
    record(
        purpose,
        f"copilot/{usage[-1].model}",  # with "auto", the model Copilot actually picked
        sum(u.input_tokens or 0 for u in usage),
        sum(u.output_tokens or 0 for u in usage),
        client_id,
        cost_usd=nano_credits / 1e9 * 0.01,
    )


def keys_missing():
    """Names of the settings the configured providers still need (empty if ready)."""
    missing = []
    if AI_PROVIDER != "copilot" and not os.getenv("OPENAI_API_KEY"):
        missing.append("OPENAI_API_KEY")
    if os.getenv("TRIAGE_PROVIDER", "jev").strip().lower() != "copilot" and not os.getenv("TYPESAFE_API_KEY"):
        missing.append("TYPESAFE_API_KEY")
    return missing


class _Check(BaseModel):
    """Used by `python ai.py` to check Copilot works."""
    answer: int


if __name__ == "__main__":
    print(ask_copilot("check", "Answer with the JSON asked for.", "What is 2+2?", _Check, None))
