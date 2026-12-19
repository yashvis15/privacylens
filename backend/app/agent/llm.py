"""Language model backends. All return the model's raw text for a prompt.

- rules   : deterministic keyword baseline (no model). Lets the app, tests and CI run for free and
            gives the evaluation a baseline to beat.
- ollama  : IBM Granite served locally by Ollama (`ollama pull granite3.3:8b`).
- watsonx : IBM watsonx.ai hosted Granite.
- openai  : any OpenAI-compatible chat endpoint (vLLM, LM Studio, Replicate proxy...) serving Granite.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import httpx

from app.config import Settings, get_settings


@dataclass
class CallContext:
    """Extra context. Real LLMs only see the prompt; the rules baseline uses this instead."""

    requirement: dict
    law_hits: list = field(default_factory=list)
    doc_hits: list = field(default_factory=list)
    sections: list[dict] = field(default_factory=list)


class LLMBackend:
    name = "base"

    async def generate(self, prompt: str, ctx: CallContext) -> str:  # pragma: no cover
        raise NotImplementedError


SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")


class RulesBackend(LLMBackend):
    """Keyword/regex baseline driven by the `patterns` in data/requirements.json."""

    name = "rules-baseline"

    async def generate(self, prompt: str, ctx: CallContext) -> str:
        req = ctx.requirement
        pats = req.get("patterns", {})
        sentences = [
            s for sec in ctx.sections for para in sec["text"].split("\n")
            for s in SENT_SPLIT.split(para) if s.strip()
        ]
        status, quote = "missing", ""
        for level in ("met", "partial"):
            for pat in pats.get(level, []):
                rx = re.compile(pat, re.I)
                hit = next((s for s in sentences if rx.search(s)), None)
                if hit:
                    status, quote = ("met" if level == "met" else "partially_met"), hit.strip()
                    break
            if quote:
                break
        citation = ctx.law_hits[0].citation.split(";")[0].strip() if ctx.law_hits else req["source_section"]
        req_text = req["text"][0].lower() + req["text"][1:]
        explanation = {
            "met": f"A sentence in the document matches what this requirement asks for: it {req_text.rstrip('.')}.",
            "partially_met": (
                "The document mentions this topic, but the matching wording is general "
                "and may not fully satisfy the requirement."
            ),
            "missing": "No passage in the document appears to address this requirement.",
        }[status]
        fix = "" if status == "met" else f"Add clear wording that {req_text}"
        return json.dumps({
            "status": status, "evidence_quote": quote, "law_citation": citation,
            "explanation": explanation, "suggested_fix": fix,
            "confidence": {"met": 0.7, "partially_met": 0.55, "missing": 0.6}[status],
        })


class OllamaBackend(LLMBackend):
    def __init__(self, s: Settings):
        self.s, self.name = s, f"ollama:{s.llm_model}"

    async def generate(self, prompt: str, ctx: CallContext) -> str:
        async with httpx.AsyncClient(timeout=self.s.llm_timeout_s) as client:
            r = await client.post(f"{self.s.ollama_url.rstrip('/')}/api/chat", json={
                "model": self.s.llm_model, "stream": False, "format": "json",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": self.s.llm_temperature},
            })
            r.raise_for_status()
            return r.json()["message"]["content"]


class OpenAICompatBackend(LLMBackend):
    def __init__(self, s: Settings):
        self.s, self.name = s, f"openai:{s.llm_model}"

    async def generate(self, prompt: str, ctx: CallContext) -> str:
        headers = {"Authorization": f"Bearer {self.s.openai_api_key}"} if self.s.openai_api_key else {}
        async with httpx.AsyncClient(timeout=self.s.llm_timeout_s) as client:
            r = await client.post(f"{self.s.openai_base_url.rstrip('/')}/chat/completions", headers=headers, json={
                "model": self.s.llm_model, "temperature": self.s.llm_temperature,
                "messages": [{"role": "user", "content": prompt}],
            })
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]


class WatsonxBackend(LLMBackend):
    IAM_URL = "https://iam.cloud.ibm.com/identity/token"

    def __init__(self, s: Settings):
        self.s, self.name = s, f"watsonx:{s.watsonx_model}"
        self._token, self._expires = "", 0.0

    async def _get_token(self, client: httpx.AsyncClient) -> str:
        if self._token and time.time() < self._expires - 60:
            return self._token
        r = await client.post(self.IAM_URL, data={
            "grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": self.s.watsonx_api_key,
        })
        r.raise_for_status()
        body = r.json()
        self._token, self._expires = body["access_token"], time.time() + body.get("expires_in", 3600)
        return self._token

    async def generate(self, prompt: str, ctx: CallContext) -> str:
        async with httpx.AsyncClient(timeout=self.s.llm_timeout_s) as client:
            token = await self._get_token(client)
            r = await client.post(
                f"{self.s.watsonx_url.rstrip('/')}/ml/v1/text/chat", params={"version": "2024-10-08"},
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "model_id": self.s.watsonx_model, "project_id": self.s.watsonx_project_id,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 700, "temperature": self.s.llm_temperature,
                },
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]


def get_backend(s: Settings | None = None) -> LLMBackend:
    s = s or get_settings()
    return {
        "rules": lambda: RulesBackend(),
        "ollama": lambda: OllamaBackend(s),
        "openai": lambda: OpenAICompatBackend(s),
        "watsonx": lambda: WatsonxBackend(s),
    }[s.llm_backend]()
