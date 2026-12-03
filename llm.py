"""
llm.py
------
Shared Ollama client for all LLM calls.
Provides JSON-aware prompting with retry + repair logic and automatic model fallback.
"""

import json
import re
import ollama
import config

_client = None
_resolved_model = None


def _get_client():
    global _client
    if _client is None:
        _client = ollama.Client(host=config.OLLAMA_BASE_URL)
    return _client


def get_active_model() -> str:
    """
    Resolve which Ollama model to use.
    Prefers config.OLLAMA_MODEL if available locally; otherwise falls back to an
    installed local model (preferring qwen3 / qwen2.5 / gemma).
    """
    global _resolved_model
    if _resolved_model:
        return _resolved_model

    client = _get_client()
    preferred = config.OLLAMA_MODEL
    try:
        resp = client.list()
        models_raw = getattr(resp, "models", None) or (resp.get("models", []) if isinstance(resp, dict) else [])
        available = []
        for m in models_raw:
            name = getattr(m, "model", None) or getattr(m, "name", None) or (m.get("model") or m.get("name") if isinstance(m, dict) else "")
            if name:
                available.append(name)

        if not available:
            _resolved_model = preferred
            return _resolved_model

        # Exact or tag-prefix match
        for name in available:
            if name == preferred or name.startswith(preferred.split(":")[0] + ":" + preferred.split(":")[-1]):
                _resolved_model = name
                return _resolved_model

        # Fallback order of preference (skip cloud models unless nothing else exists)
        local_models = [m for m in available if "cloud" not in m.lower()]
        candidates = local_models or available
        priority_prefixes = ("qwen3", "qwen2.5", "gemma4", "gemma3", "llama")
        for prefix in priority_prefixes:
            for name in candidates:
                if name.lower().startswith(prefix):
                    print(f"  [LLM] Model '{preferred}' not found; falling back to '{name}'")
                    _resolved_model = name
                    return _resolved_model

        _resolved_model = candidates[0]
        print(f"  [LLM] Model '{preferred}' not found; falling back to '{_resolved_model}'")
        return _resolved_model
    except Exception:
        return preferred


def strip_think_tags(raw: str) -> str:
    """Strip <think>...</think> blocks emitted by reasoning models."""
    if not raw:
        return ""
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    if "<think>" in raw:
        raw = raw.split("<think>")[0].strip() or raw.split("<think>")[-1].strip()
    return raw


def call_llm(prompt: str, temperature: float = 0.3, retries: int = 2) -> str | None:
    """
    Send a prompt to Ollama and return the raw text response.
    Strips <think> tags if present.
    """
    client = _get_client()
    model = get_active_model()

    for attempt in range(retries + 1):
        try:
            response = client.generate(
                model=model,
                prompt=prompt,
                options={"temperature": temperature}
            )
            raw = strip_think_tags((response.response or "").strip())
            if not raw:
                continue
            return raw
        except Exception as e:
            err_str = str(e)
            print(f"  [LLM] Attempt {attempt + 1} failed: {err_str}")
            if "Failed to connect to Ollama" in err_str or "Connection refused" in err_str:
                break
    return None


def call_llm_json(prompt: str, temperature: float = 0.3, retries: int = 3) -> dict | list | None:
    """
    Call Ollama and parse the response as JSON.
    Retries with increasingly explicit JSON instructions on failure.
    """
    client = _get_client()
    model = get_active_model()

    for attempt in range(retries):
        extra = ""
        if attempt > 0:
            extra = (
                "\n\nIMPORTANT: Respond ONLY with valid JSON. "
                "No markdown fences, no explanation, no <think> tags. "
                "Just the raw JSON object or array."
            )

        full_prompt = prompt + extra

        try:
            response = client.generate(
                model=model,
                prompt=full_prompt,
                options={"temperature": temperature}
            )
            raw = strip_think_tags((response.response or "").strip())
            if not raw:
                continue

            extracted = _extract_json(raw)
            if extracted:
                return json.loads(extracted)
        except json.JSONDecodeError:
            if attempt < retries - 1:
                print(f"  [LLM] JSON parse failed (attempt {attempt + 1}), retrying...")
            continue
        except Exception as e:
            err_str = str(e)
            print(f"  [LLM] Attempt {attempt + 1} failed: {err_str}")
            if "Failed to connect to Ollama" in err_str or "Connection refused" in err_str:
                break
            continue

    print("  [LLM] All attempts failed to produce valid JSON.")
    return None


def _extract_json(text: str) -> str | None:
    """Try to extract a JSON object or array from text that may contain markdown fences."""
    text = text.strip()

    if text.startswith("{") or text.startswith("["):
        try:
            json.loads(text)
            return text
        except Exception:
            pass

    patterns = [
        (r"```json\s*\n?(.*?)\n?\s*```", re.DOTALL),
        (r"```\s*\n?(.*?)\n?\s*```", re.DOTALL),
    ]
    for pattern, flags in patterns:
        match = re.search(pattern, text, flags)
        if match:
            candidate = match.group(1).strip()
            if candidate.startswith("{") or candidate.startswith("["):
                return candidate

    start = -1
    for i, ch in enumerate(text):
        if ch in "{[":
            start = i
            break
    if start == -1:
        return None

    open_ch = text[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_str = False
    escape = False

    for i in range(start, len(text)):
        ch = text[i]
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]

    return None
