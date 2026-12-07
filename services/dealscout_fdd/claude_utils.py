import os
import re
import json
from contextvars import ContextVar

import anthropic

CLAUDE_MODEL = "claude-sonnet-4-6"


_visitor_key = ContextVar("visitor_key", default=None)


def use_key(key):
    _visitor_key.set(key or None)


def _key():
    if _visitor_key.get():
        return _visitor_key.get()
    # a public site must never spend the owner's key on visitors
    if os.environ.get("TRY_MODE") == "1":
        return ""
    return os.environ.get("ANTHROPIC_API_KEY", "")


def has_api_key():
    key = _key()
    return bool(key) and key != "your-api-key-here"


def get_client():
    return anthropic.Anthropic(api_key=_key(), timeout=60, max_retries=1)


def check_key(key):
    try:
        anthropic.Anthropic(api_key=key, timeout=20, max_retries=0).models.list(limit=1)
        return True
    except Exception:
        return False


def extract_json_from_response(text):
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    if "```" in text:
        m = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except Exception:
                pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    return None
