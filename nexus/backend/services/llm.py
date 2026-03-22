"""
Multi-provider LLM client. Supports Anthropic, OpenAI, Google Gemini, and Ollama.

Each provider is wrapped to return a unified response format.
Tool calls use a common schema and are translated per-provider.
"""

from __future__ import annotations
import json
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMMessage:
    role: str  # "user", "assistant", "tool"
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""  # for role="tool" responses


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = ""  # "stop", "tool_use", "length"
    model: str = ""
    usage: dict = field(default_factory=dict)


# --- Tool schema conversion ---

def _tools_to_openai(tools: list[dict]) -> list[dict]:
    """Convert our tool defs to OpenAI function-calling format."""
    result = []
    for t in tools:
        result.append({
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            }
        })
    return result


def _tools_to_anthropic(tools: list[dict]) -> list[dict]:
    """Convert our tool defs to Anthropic format."""
    result = []
    for t in tools:
        result.append({
            "name": t["name"],
            "description": t["description"],
            "input_schema": t.get("parameters", {"type": "object", "properties": {}}),
        })
    return result


def _tools_to_gemini(tools: list[dict]) -> list[dict]:
    """Convert our tool defs to Gemini format (function declarations)."""
    declarations = []
    for t in tools:
        params = t.get("parameters", {"type": "object", "properties": {}})
        declarations.append({
            "name": t["name"],
            "description": t["description"],
            "parameters": params,
        })
    return declarations


# --- Provider implementations ---

def chat_anthropic(messages: list[LLMMessage], *, model: str, api_key: str,
                   tools: list[dict] | None = None, system: str = "") -> LLMResponse:
    """Call Anthropic Claude API."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)

    # Convert messages
    api_messages = []
    for m in messages:
        if m.role == "user":
            api_messages.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            if m.tool_calls:
                content = []
                if m.content:
                    content.append({"type": "text", "text": m.content})
                for tc in m.tool_calls:
                    content.append({
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.arguments,
                    })
                api_messages.append({"role": "assistant", "content": content})
            else:
                api_messages.append({"role": "assistant", "content": m.content})
        elif m.role == "tool":
            api_messages.append({
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}],
            })

    kwargs = {"model": model, "messages": api_messages, "max_tokens": 4096}
    if system:
        kwargs["system"] = system
    if tools:
        kwargs["tools"] = _tools_to_anthropic(tools)

    resp = client.messages.create(**kwargs)

    # Parse response
    content_text = ""
    tool_calls = []
    for block in resp.content:
        if block.type == "text":
            content_text += block.text
        elif block.type == "tool_use":
            tool_calls.append(ToolCall(id=block.id, name=block.name, arguments=block.input))

    finish = "tool_use" if tool_calls else "stop"
    return LLMResponse(
        content=content_text, tool_calls=tool_calls, finish_reason=finish,
        model=resp.model,
        usage={"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens},
    )


def chat_openai(messages: list[LLMMessage], *, model: str, api_key: str = "",
                tools: list[dict] | None = None, system: str = "",
                base_url: str = "", **_) -> LLMResponse:
    """Call OpenAI-compatible API. Works with OpenAI, LM Studio, vLLM, LocalAI, etc."""
    import openai

    client_kwargs = {}
    if api_key:
        client_kwargs["api_key"] = api_key
    if base_url:
        client_kwargs["base_url"] = base_url
    if not api_key and not base_url:
        client_kwargs["api_key"] = api_key  # will use OPENAI_API_KEY env var
    if not api_key and base_url:
        client_kwargs["api_key"] = "not-needed"  # local servers don't need a key

    client = openai.OpenAI(**client_kwargs)

    # Convert messages
    api_messages = []
    if system:
        api_messages.append({"role": "system", "content": system})
    for m in messages:
        if m.role == "user":
            api_messages.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            msg = {"role": "assistant", "content": m.content or None}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)}}
                    for tc in m.tool_calls
                ]
            api_messages.append(msg)
        elif m.role == "tool":
            api_messages.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})

    kwargs = {"model": model, "messages": api_messages}
    if tools:
        kwargs["tools"] = _tools_to_openai(tools)

    resp = client.chat.completions.create(**kwargs)
    choice = resp.choices[0]

    tool_calls = []
    if choice.message.tool_calls:
        for tc in choice.message.tool_calls:
            tool_calls.append(ToolCall(
                id=tc.id, name=tc.function.name,
                arguments=json.loads(tc.function.arguments),
            ))

    finish = "tool_use" if tool_calls else choice.finish_reason
    return LLMResponse(
        content=choice.message.content or "",
        tool_calls=tool_calls, finish_reason=finish, model=resp.model,
        usage={"input_tokens": resp.usage.prompt_tokens, "output_tokens": resp.usage.completion_tokens} if resp.usage else {},
    )


def chat_gemini(messages: list[LLMMessage], *, model: str, api_key: str,
                tools: list[dict] | None = None, system: str = "") -> LLMResponse:
    """Call Google Gemini API."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    # Build contents
    contents = []
    for m in messages:
        if m.role == "user":
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=m.content)]))
        elif m.role == "assistant":
            parts = []
            if m.content:
                parts.append(types.Part.from_text(text=m.content))
            for tc in m.tool_calls:
                parts.append(types.Part.from_function_call(
                    name=tc.name, args=tc.arguments
                ))
            contents.append(types.Content(role="model", parts=parts))
        elif m.role == "tool":
            # Find the tool call name from the previous assistant message
            tc_name = ""
            for prev in reversed(messages):
                if prev.role == "assistant" and prev.tool_calls:
                    for tc in prev.tool_calls:
                        if tc.id == m.tool_call_id:
                            tc_name = tc.name
                            break
                    if tc_name:
                        break
            try:
                result_data = json.loads(m.content)
            except (json.JSONDecodeError, TypeError):
                result_data = {"result": m.content}
            contents.append(types.Content(
                role="user",
                parts=[types.Part.from_function_response(name=tc_name or "unknown", response=result_data)]
            ))

    # Build config
    config_kwargs = {}
    if system:
        config_kwargs["system_instruction"] = system
    if tools:
        declarations = _tools_to_gemini(tools)
        config_kwargs["tools"] = [types.Tool(function_declarations=[
            types.FunctionDeclaration(**d) for d in declarations
        ])]

    config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None

    resp = client.models.generate_content(
        model=model, contents=contents, config=config,
    )

    content_text = ""
    tool_calls = []
    if resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
        for part in resp.candidates[0].content.parts:
            if part.text:
                content_text += part.text
            elif part.function_call:
                fc = part.function_call
                tool_calls.append(ToolCall(
                    id=f"call_{fc.name}_{len(tool_calls)}",
                    name=fc.name,
                    arguments=dict(fc.args) if fc.args else {},
                ))

    finish = "tool_use" if tool_calls else "stop"
    return LLMResponse(
        content=content_text, tool_calls=tool_calls, finish_reason=finish,
        model=model,
        usage={"input_tokens": resp.usage_metadata.prompt_token_count,
               "output_tokens": resp.usage_metadata.candidates_token_count} if resp.usage_metadata else {},
    )


def chat_ollama(messages: list[LLMMessage], *, model: str,
                tools: list[dict] | None = None, system: str = "",
                base_url: str = "http://localhost:11434", **_) -> LLMResponse:
    """Call Ollama local API."""
    import ollama as ollama_lib

    client = ollama_lib.Client(host=base_url)

    # Convert messages
    api_messages = []
    if system:
        api_messages.append({"role": "system", "content": system})
    for m in messages:
        if m.role == "user":
            api_messages.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            msg = {"role": "assistant", "content": m.content}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {"function": {"name": tc.name, "arguments": tc.arguments}}
                    for tc in m.tool_calls
                ]
            api_messages.append(msg)
        elif m.role == "tool":
            api_messages.append({"role": "tool", "content": m.content})

    kwargs = {"model": model, "messages": api_messages}
    if tools:
        kwargs["tools"] = _tools_to_openai(tools)  # Ollama uses OpenAI-compatible format

    resp = client.chat(**kwargs)

    tool_calls = []
    if resp.message.tool_calls:
        for i, tc in enumerate(resp.message.tool_calls):
            tool_calls.append(ToolCall(
                id=f"call_{tc.function.name}_{i}",
                name=tc.function.name,
                arguments=dict(tc.function.arguments) if tc.function.arguments else {},
            ))

    finish = "tool_use" if tool_calls else "stop"
    return LLMResponse(
        content=resp.message.content or "",
        tool_calls=tool_calls, finish_reason=finish, model=model,
    )


# --- Unified dispatch ---

PROVIDERS = {
    "anthropic": chat_anthropic,
    "openai": chat_openai,
    "gemini": chat_gemini,
    "ollama": chat_ollama,
    "lmstudio": chat_openai,        # LM Studio is OpenAI-compatible
    "openai_compatible": chat_openai, # Generic OpenAI-compatible (vLLM, LocalAI, etc.)
}

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-20250514",
    "openai": "gpt-4o",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.1",
    "lmstudio": "",       # LM Studio serves whatever model is loaded
    "openai_compatible": "",
}

DEFAULT_BASE_URLS = {
    "ollama": "http://localhost:11434",
    "lmstudio": "http://localhost:1234/v1",
    "openai_compatible": "http://localhost:8080/v1",
}


def chat(messages: list[LLMMessage], *, provider: str, model: str = "",
         api_key: str = "", tools: list[dict] | None = None,
         system: str = "", **kwargs) -> LLMResponse:
    """Unified LLM chat interface. Dispatches to the correct provider."""
    fn = PROVIDERS.get(provider)
    if not fn:
        raise ValueError(f"Unknown provider: {provider}. Supported: {list(PROVIDERS.keys())}")

    if not model:
        model = DEFAULT_MODELS.get(provider, "")

    call_kwargs = {"messages": messages, "model": model, "tools": tools, "system": system}

    # Pass API key for cloud providers
    if provider in ("anthropic", "openai", "gemini"):
        call_kwargs["api_key"] = api_key
    elif provider in ("lmstudio", "openai_compatible"):
        # OpenAI-compatible local servers
        call_kwargs["api_key"] = api_key  # often empty, that's fine
        call_kwargs["base_url"] = kwargs.get("base_url") or DEFAULT_BASE_URLS.get(provider, "")
    elif provider == "ollama":
        call_kwargs["base_url"] = kwargs.get("base_url") or DEFAULT_BASE_URLS["ollama"]

    return fn(**call_kwargs)
