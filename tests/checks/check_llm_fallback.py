#!/usr/bin/env python3
"""Fallback chain checks for LLMProvider (no network)."""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

import types

from src.core.llm_provider import LLMProvider


class FakeCompletions:
    def __init__(self, parent):
        self.parent = parent

    def create(self, **kwargs):
        self.parent.calls += 1
        if self.parent.error:
            raise RuntimeError(self.parent.error)
        msg = types.SimpleNamespace(content=self.parent.text)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


class FakeClient:
    def __init__(self, text="", error=None):
        self.text = text
        self.error = error
        self.calls = 0
        self.chat = types.SimpleNamespace(completions=FakeCompletions(self))


def cand(name, client, model="model"):
    return {
        "name": name,
        "client": client,
        "chat_model": model,
        "vision_model": model,
        "native_gemini": False,
    }


def make_llm(candidates):
    llm = LLMProvider.__new__(LLMProvider)
    llm.candidates = list(candidates)
    llm.active_provider = candidates[0]["name"]
    llm.chat_model = candidates[0]["chat_model"]
    llm.vision_model = candidates[0]["vision_model"]
    llm.client = candidates[0]["client"]
    llm._native_gemini = False
    return llm


def test_generate_falls_back_on_limit():
    limited = FakeClient(error="429 rate limit exceeded")
    backup = FakeClient(text="hello from backup")
    llm = make_llm([cand("openrouter", limited, "free-model"), cand("gemini", backup)])

    out = llm.generate("hi")

    assert out == "hello from backup", out
    assert llm.active_provider == "gemini", llm.active_provider
    assert llm.candidates[0]["name"] == "gemini", [c["name"] for c in llm.candidates]


def test_generate_tries_second_then_third_model():
    first = FakeClient(error="429")
    second = FakeClient(error="quota exceeded")
    third = FakeClient(text="third works")
    llm = make_llm([cand("openrouter", first), cand("grok", second), cand("gemini", third)])

    assert llm.generate("hi") == "third works"
    assert llm.candidates[0]["name"] == "gemini"


def test_all_models_fail_returns_empty():
    llm = make_llm([cand("openrouter", FakeClient(error="429")), cand("grok", FakeClient(error="500"))])
    assert llm.generate("hi") == ""


def test_vision_falls_back_too():
    limited = FakeClient(error="429")
    backup = FakeClient(text="a screenshot of a desktop")
    llm = make_llm([cand("openrouter", limited), cand("gemini", backup)])

    assert llm.generate_vision("describe", b"\x89PNG") == "a screenshot of a desktop"
    assert llm.active_provider == "gemini"


if __name__ == "__main__":
    test_generate_falls_back_on_limit()
    test_generate_tries_second_then_third_model()
    test_all_models_fail_returns_empty()
    test_vision_falls_back_too()
    print("llm fallback checks passed")
