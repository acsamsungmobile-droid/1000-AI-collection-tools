"""Optional custom AI API (OpenAI-compatible).

The app works fully offline with its own rule parser. If the user wants a
smarter sentence reader, they can connect any service that speaks the
OpenAI chat format (OpenAI, OpenRouter, Groq, Ollama, LM Studio, ...).

The settings stay on this computer in the app data folder. The API key is
never written to projects, logs or the README.
"""

from __future__ import annotations

import json
import os
import stat
import urllib.error
import urllib.request

from . import paths

CONFIG_NAME = "custom_ai.json"
TIMEOUT = 25

# Ready-made settings for the services most people use. The dialog shows these
# names so the user does not have to type a long address from memory.
PROVIDERS = [
    {
        "id": "ollama",
        "name": "Ollama on this computer (free, works offline)",
        "base_url": "http://localhost:11434/v1",
        "model": "llama3.1",
        "key_needed": False,
        "note": "Install Ollama from ollama.com. In a terminal run: ollama pull llama3.1. "
                "Leave the API key empty. The window must stay open while the app uses it.",
    },
    {
        "id": "lmstudio",
        "name": "LM Studio on this computer (free, works offline)",
        "base_url": "http://localhost:1234/v1",
        "model": "",
        "key_needed": False,
        "note": "Install LM Studio from lmstudio.ai. Load a small model and start the server. "
                "Copy the model name from the LM Studio server tab. No key is needed.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter (free models with an account)",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openrouter/free",
        "key_needed": True,
        "note": "Make a free account at openrouter.ai, then make a key on the Keys page. "
                "Free model names end with ':free'. openrouter/free picks a free model for you.",
    },
    {
        "id": "groq",
        "name": "Groq (free tier with an account)",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "",
        "key_needed": True,
        "note": "Make a free account at console.groq.com and make an API key. "
                "Copy a model name from the console (for example a small Llama model).",
    },
    {
        "id": "openai",
        "name": "OpenAI (paid)",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "key_needed": True,
        "note": "Make an account at platform.openai.com, add credit and make an API key. "
                "This service is not free. gpt-4o-mini is the cheapest small model.",
    },
]

# What the local parser can do. The API is asked to rewrite the sentence with
# these words only, so its answer is checked by the same safe local rules.
LOCAL_COMMANDS = (
    "make it N seconds; cut the first N seconds; cut the last N seconds; "
    "make each photo N seconds; trim all videos to N seconds; "
    "start the song at N seconds; music volume N%; louder; quieter; "
    "remove the music; loop the song; mute the clips; "
    "N x speed; slow motion; faster; make it vertical; make it square; make it landscape; "
    "warm look; cool look; golden hour look; rose look; ocean look; soft matte look; "
    "high contrast; cinematic; vintage; vivid; black and white; brighten; darker; sharpen; blur; "
    "mirror the clip; add text 'WORDS' at the end; add text 'WORDS' in gold; "
    "add a N second fade; fade in; fade out; crossfade between all clips; "
    "slide left between clips; fade to white between clips; wipe right between clips; "
    "zoom; pan; keep only the first N clips; remove the last clip; reverse the order; "
    "remove all effects; remove all text; use the spa reel template; quick template; calm template; square template"
)


class CustomAiError(Exception):
    """A problem with the custom API that can be shown to the user."""


def config_path() -> str:
    return os.path.join(paths.work_dir(), CONFIG_NAME)


def default_config() -> dict:
    return {"base_url": "https://api.openai.com/v1", "api_key": "", "model": ""}


def normalize_base_url(base_url: str) -> str:
    """Make a pasted address usable.

    People paste the full chat address or forget the https:// part. This keeps
    the part that the app needs, so a correct pasted address always works.
    """
    base = (base_url or "").strip()
    if not base:
        return ""
    for suffix in ("/chat/completions/", "/chat/completions"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    base = base.rstrip("/")
    if "://" not in base:
        local = base.startswith(("localhost", "127.0.0.1", "0.0.0.0", "[::1]"))
        base = ("http://" if local else "https://") + base
    return base


def load_config() -> dict:
    config = default_config()
    path = config_path()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in config:
                if isinstance(data.get(key), str):
                    config[key] = data[key]
    except (OSError, ValueError):
        pass
    config["base_url"] = normalize_base_url(config["base_url"])
    config["model"] = (config["model"] or "").strip()
    config["api_key"] = (config["api_key"] or "").strip()
    return config


def save_config(base_url: str, api_key: str, model: str) -> dict:
    config = {
        "base_url": normalize_base_url(base_url),
        "api_key": (api_key or "").strip(),
        "model": (model or "").strip(),
    }
    path = config_path()
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return config


def is_configured(config: dict | None = None) -> bool:
    config = config if config is not None else load_config()
    return bool(config.get("base_url") and config.get("model"))


def _endpoint(base_url: str) -> str:
    base = normalize_base_url(base_url)
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _http_message(code: int, model: str) -> str:
    """Plain words for each common API answer. Sam must know what to fix."""
    if code in (401, 403):
        return ("The API key was not accepted. Copy the key again from the service website. "
                "A local Ollama or LM Studio needs no key. Leave the key box empty.")
    if code == 404:
        return (f"The address or the model name was not found. The address usually ends with /v1. "
                f"Check the model name '{model}' on the service website.")
    if code == 429:
        return ("The API is busy or your free allowance is used up for now. "
                "Wait a minute and click Test connection again.")
    if code == 400:
        return (f"The API refused the request. The model name '{model}' is probably wrong. "
                "Copy the exact model name from the service website.")
    if code >= 500:
        return (f"The API had a problem on its own side (HTTP {code}). "
                "Try again later, or pick another service.")
    return f"The API said no (HTTP {code}). Check the key, the model name and your internet."


def _ask(messages: list[dict], config: dict | None = None, timeout: int = TIMEOUT) -> str:
    """Send one chat request. Returns the answer text."""
    config = config if config is not None else load_config()
    config = {**config, "base_url": normalize_base_url(config.get("base_url", ""))}
    if not config.get("base_url") or not config.get("model"):
        raise CustomAiError("Set the API address and the model name first.")
    payload = json.dumps({
        "model": config["model"],
        "messages": messages,
        "temperature": 0,
        "max_tokens": 120,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "SpaPromoEditor"}
    if config.get("api_key"):
        headers["Authorization"] = "Bearer " + config["api_key"]
    request = urllib.request.Request(_endpoint(config["base_url"]), data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(200_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise CustomAiError(_http_message(exc.code, config["model"]))
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise CustomAiError(f"The API did not answer in {timeout} seconds. "
                                "Check your internet, or try again later.")
        raise CustomAiError(f"Cannot reach the API: {reason}. Check the address and your internet.")
    except TimeoutError:
        raise CustomAiError(f"The API did not answer in {timeout} seconds. "
                            "Check your internet, or try again later.")
    except OSError as exc:
        raise CustomAiError(f"Cannot reach the API: {exc}. Check the address and your internet.")
    try:
        data = json.loads(raw)
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise CustomAiError("The API answered, but not in the usual chat format. "
                            "Check that the address ends with /v1 and the model name is right.")
    if isinstance(content, list):  # some services send a list of parts
        content = " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content or "").strip()


def rewrite_instruction(text: str, config: dict | None = None, timeout: int = TIMEOUT) -> str:
    """Ask the custom API to rewrite a sentence with the local commands."""
    system = (
        "You rewrite a video editing request into short commands for a simple editor. "
        "Use ONLY these commands, joined with commas: " + LOCAL_COMMANDS + ". "
        "Reply with the commands only. No explanation. Keep the user's numbers and quoted words. "
        "If the request cannot be done with these commands, reply exactly: NONE"
    )
    answer = _ask([
        {"role": "system", "content": system},
        {"role": "user", "content": str(text)[:500]},
    ], config=config, timeout=timeout)
    answer = " ".join(answer.split())
    if answer.upper().startswith("NONE"):
        return ""
    return answer[:300]


def test_connection(config: dict | None = None, timeout: int = TIMEOUT) -> str:
    """Send a tiny request. Returns a short success message."""
    config = config if config is not None else load_config()
    answer = _ask([
        {"role": "system", "content": "Reply with one word: OK"},
        {"role": "user", "content": "Say OK"},
    ], config=config, timeout=timeout)
    if not answer:
        return "The custom API answered, but with an empty reply. Try another model name."
    return f"The custom API answered ('{answer[:40]}'). It is ready. Click Save."


def provider_by_id(provider_id: str) -> dict:
    for provider in PROVIDERS:
        if provider["id"] == provider_id:
            return provider
    return {}
