#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     UNIVERSAL LLM PROVIDER — Multi-Backend Engine            ║
║  Ollama (Local) | OpenRouter | Google Gemini | Hugging Face  ║
║  LM Studio / vLLM (Local) | Seamless Auto-Detection          ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import base64
import logging
import urllib.request
import urllib.error
from typing import Optional, List, Dict, Any, Tuple

logger = logging.getLogger("jarvis")

import warnings
warnings.filterwarnings("ignore")

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OpenAI = None
    OPENAI_AVAILABLE = False

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    GENAI_AVAILABLE = False


class LLMConfig:
    """Configuration loader for all AI backends."""

    PROVIDER: str = os.getenv("AI_PROVIDER", "auto").lower().strip()

    # 1. Ollama (Local)
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    OLLAMA_CHECK_URL: str = os.getenv("OLLAMA_CHECK_URL", "http://localhost:11434/api/tags")
    OLLAMA_CHAT_MODEL: str = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2")
    OLLAMA_VISION_MODEL: str = os.getenv("OLLAMA_VISION_MODEL", "llava")

    # 2. OpenRouter (Cloud Aggregator: Claude, GPT-4o, DeepSeek, etc.)
    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "").strip().strip('"').strip("'")
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_CHAT_MODEL: str = os.getenv("OPENROUTER_CHAT_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
    OPENROUTER_VISION_MODEL: str = os.getenv("OPENROUTER_VISION_MODEL", "meta-llama/llama-3.2-11b-vision-instruct:free")

    # 3. Google Gemini
    _RAW_GEMINI: str = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if _RAW_GEMINI.startswith("YAIza"):
        _RAW_GEMINI = _RAW_GEMINI[1:]
    GEMINI_API_KEY: str = _RAW_GEMINI if _RAW_GEMINI and not _RAW_GEMINI.lower().startswith("your_key") and len(_RAW_GEMINI) > 15 else ""
    GEMINI_CHAT_MODEL: str = os.getenv("GEMINI_CHAT_MODEL", "gemini-1.5-flash")
    GEMINI_VISION_MODEL: str = os.getenv("GEMINI_VISION_MODEL", "gemini-1.5-flash")

    # 4. Hugging Face Inference API
    HF_TOKEN: str = os.getenv("HF_TOKEN", "").strip().strip('"').strip("'")
    HF_BASE_URL: str = os.getenv("HF_BASE_URL", "https://api-inference.huggingface.co/v1/")
    HF_CHAT_MODEL: str = os.getenv("HF_CHAT_MODEL", "meta-llama/Llama-3.2-3B-Instruct")

    # 5. Local Custom Server (LM Studio, vLLM, Jan, text-gen-webui)
    LOCAL_LLM_BASE_URL: str = os.getenv("LOCAL_LLM_BASE_URL", "http://localhost:1234/v1")
    LOCAL_LLM_CHAT_MODEL: str = os.getenv("LOCAL_LLM_CHAT_MODEL", "local-model")
    LOCAL_LLM_VISION_MODEL: str = os.getenv("LOCAL_LLM_VISION_MODEL", "local-vision-model")


class LLMProvider:
    """
    Unified multi-provider client with automatic fallback.
    Can be used everywhere in Jarvis:
      - Intent Parsing
      - General Conversation (AIEngine)
      - Computer Use & Screen Vision
      - Shell Command Summarization
      - File Content Generation
    """

    def __init__(self):
        self.active_provider: str = "offline"
        self.chat_model: str = ""
        self.vision_model: str = ""
        self.client: Any = None
        self._native_gemini = False
        self._detect_and_init()

    # ── Provider Detection ────────────────────────────────────

    def _is_ollama_alive(self) -> bool:
        """Check if local Ollama daemon is reachable."""
        try:
            req = urllib.request.Request(LLMConfig.OLLAMA_CHECK_URL, method="GET")
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _is_local_server_alive(self) -> bool:
        """Check if local OpenAI-compatible server (LM Studio, etc.) is reachable."""
        try:
            url = f"{LLMConfig.LOCAL_LLM_BASE_URL.rstrip('/')}/models"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _detect_and_init(self):
        target = LLMConfig.PROVIDER

        # 1. Forced or Auto: OpenRouter
        if target == "openrouter" or (target == "auto" and LLMConfig.OPENROUTER_API_KEY):
            if LLMConfig.OPENROUTER_API_KEY and OPENAI_AVAILABLE:
                self.client = OpenAI(
                    base_url=LLMConfig.OPENROUTER_BASE_URL,
                    api_key=LLMConfig.OPENROUTER_API_KEY,
                    default_headers={
                        "HTTP-Referer": "https://github.com/jarvis",
                        "X-Title": "JARVIS macOS Agent",
                    },
                )
                self.active_provider = "openrouter"
                self.chat_model = LLMConfig.OPENROUTER_CHAT_MODEL
                self.vision_model = LLMConfig.OPENROUTER_VISION_MODEL
                logger.info(f"🌐 AI Provider: OpenRouter ({self.chat_model})")
                return

        # 2. Forced or Auto: Ollama (Local)
        if target == "ollama" or (target == "auto" and self._is_ollama_alive()):
            if OPENAI_AVAILABLE and self._is_ollama_alive():
                self.client = OpenAI(
                    base_url=LLMConfig.OLLAMA_BASE_URL,
                    api_key="ollama",
                )
                self.active_provider = "ollama"
                self.chat_model = LLMConfig.OLLAMA_CHAT_MODEL
                self.vision_model = LLMConfig.OLLAMA_VISION_MODEL
                logger.info(f"🦙 AI Provider: Ollama Local ({self.chat_model})")
                return
            elif target == "ollama":
                logger.warning("Ollama server not reachable at http://localhost:11434. Start it with 'ollama serve'")

        # 3. Forced or Auto: Google Gemini
        if target in ("google", "gemini") or (target == "auto" and LLMConfig.GEMINI_API_KEY):
            if LLMConfig.GEMINI_API_KEY:
                # Use Google OpenAI endpoint or native SDK
                if OPENAI_AVAILABLE:
                    try:
                        self.client = OpenAI(
                            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                            api_key=LLMConfig.GEMINI_API_KEY,
                        )
                        self.active_provider = "google"
                        self.chat_model = LLMConfig.GEMINI_CHAT_MODEL
                        self.vision_model = LLMConfig.GEMINI_VISION_MODEL
                        logger.info(f"✨ AI Provider: Google Gemini ({self.chat_model})")
                        return
                    except Exception:
                        pass

                if GENAI_AVAILABLE:
                    try:
                        genai.configure(api_key=LLMConfig.GEMINI_API_KEY)
                        self._native_gemini = True
                        self.active_provider = "google"
                        self.chat_model = LLMConfig.GEMINI_CHAT_MODEL
                        self.vision_model = LLMConfig.GEMINI_VISION_MODEL
                        logger.info(f"✨ AI Provider: Google Gemini Native SDK ({self.chat_model})")
                        return
                    except Exception as e:
                        logger.warning(f"Google Gemini init error: {e}")

        # 4. Forced or Auto: Hugging Face
        if target == "huggingface" or (target == "auto" and LLMConfig.HF_TOKEN):
            if LLMConfig.HF_TOKEN and OPENAI_AVAILABLE:
                self.client = OpenAI(
                    base_url=LLMConfig.HF_BASE_URL,
                    api_key=LLMConfig.HF_TOKEN,
                )
                self.active_provider = "huggingface"
                self.chat_model = LLMConfig.HF_CHAT_MODEL
                self.vision_model = LLMConfig.HF_CHAT_MODEL
                logger.info(f"🤗 AI Provider: Hugging Face ({self.chat_model})")
                return

        # 5. Forced or Auto: Custom Local Server (LM Studio, vLLM)
        if target == "local" or (target == "auto" and self._is_local_server_alive()):
            if OPENAI_AVAILABLE and self._is_local_server_alive():
                self.client = OpenAI(
                    base_url=LLMConfig.LOCAL_LLM_BASE_URL,
                    api_key="local-key",
                )
                self.active_provider = "local"
                self.chat_model = LLMConfig.LOCAL_LLM_CHAT_MODEL
                self.vision_model = LLMConfig.LOCAL_LLM_VISION_MODEL
                logger.info(f"💻 AI Provider: Local Server ({self.chat_model})")
                return

        # Fallback: Local offline mode
        self.active_provider = "offline"
        logger.info("💡 AI Provider: Offline Local Rule-Based Mode (Fast & Private)")

    @property
    def is_available(self) -> bool:
        return self.active_provider != "offline"

    # ── Text Generation ───────────────────────────────────────

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        messages: Optional[List[Dict[str, str]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 400,
    ) -> str:
        """Generate text completion from any active provider."""
        if not self.is_available:
            return ""

        target_model = model or self.chat_model

        # Native Google Gemini fallback
        if self._native_gemini and genai:
            try:
                g_model = genai.GenerativeModel(
                    target_model,
                    system_instruction=system_prompt,
                    generation_config={"temperature": temperature, "max_output_tokens": max_tokens},
                )
                resp = g_model.generate_content(prompt)
                return resp.text.strip() if resp and resp.text else ""
            except Exception as e:
                logger.error(f"Native Gemini generate error: {e}")
                return ""

        # OpenAI-compatible API (Ollama, OpenRouter, Google, HF, Local)
        if self.client:
            try:
                msgs = []
                if system_prompt:
                    msgs.append({"role": "system", "content": system_prompt})
                if messages:
                    msgs.extend(messages)
                if prompt:
                    msgs.append({"role": "user", "content": prompt})

                response = self.client.chat.completions.create(
                    model=target_model,
                    messages=msgs,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if response.choices and response.choices[0].message:
                    return (response.choices[0].message.content or "").strip()
            except Exception as e:
                logger.error(f"LLM generate error ({self.active_provider}): {e}")
                return ""

        return ""

    # ── Vision / Image Understanding ──────────────────────────

    def generate_vision(
        self,
        prompt: str,
        image_bytes: bytes,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 500,
    ) -> str:
        """Analyze an image using the active vision model."""
        if not self.is_available:
            return ""

        target_model = model or self.vision_model

        # Native Google Gemini fallback
        if self._native_gemini and genai:
            try:
                g_model = genai.GenerativeModel(target_model, system_instruction=system_prompt)
                part = {
                    "inline_data": {
                        "mime_type": "image/png",
                        "data": base64.b64encode(image_bytes).decode("utf-8"),
                    }
                }
                resp = g_model.generate_content([part, prompt])
                return resp.text.strip() if resp and resp.text else ""
            except Exception as e:
                logger.error(f"Native Gemini vision error: {e}")
                return ""

        # OpenAI standard vision format (Ollama llava/llama3.2-vision, OpenRouter, Google OpenAI endpoint)
        if self.client:
            try:
                b64_data = base64.b64encode(image_bytes).decode("utf-8")
                image_url = f"data:image/png;base64,{b64_data}"

                msgs = []
                if system_prompt:
                    msgs.append({"role": "system", "content": system_prompt})

                msgs.append({
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                })

                response = self.client.chat.completions.create(
                    model=target_model,
                    messages=msgs,
                    max_tokens=max_tokens,
                )
                if response.choices and response.choices[0].message:
                    return (response.choices[0].message.content or "").strip()
            except Exception as e:
                logger.error(f"LLM vision error ({self.active_provider}): {e}")
                return ""

        return ""


# Singleton instance shared across Jarvis
_llm_instance: Optional[LLMProvider] = None

def get_llm() -> LLMProvider:
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = LLMProvider()
    return _llm_instance
