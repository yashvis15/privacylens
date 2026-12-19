"""Pydantic models: the strict shape the model must return, and the stored finding."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Status = Literal["met", "partially_met", "missing"]
ReviewStatus = Literal["pending", "approved", "rejected"]
Severity = Literal["high", "medium", "low"]


class LLMFinding(BaseModel):
    """Exactly what the checker model must return for one requirement."""

    status: Status
    evidence_quote: str = Field(default="", max_length=1500)
    law_citation: str = Field(min_length=1, max_length=300)
    explanation: str = Field(min_length=1, max_length=1500)
    suggested_fix: str = Field(default="", max_length=1500)
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("status", mode="before")
    @classmethod
    def _norm_status(cls, v):
        if isinstance(v, str):
            v = v.strip().lower().replace(" ", "_").replace("-", "_")
            if v in {"partial", "partially"}:
                v = "partially_met"
            if v in {"not_met", "absent"}:
                v = "missing"
        return v


class Finding(BaseModel):
    requirement_id: str
    principle: str
    principle_name: str
    requirement_text: str
    severity: Severity
    status: Status
    evidence_quote: str = ""
    quote_verified: bool = False
    quote_section_id: str | None = None
    law_citation: str = ""
    explanation: str = ""
    suggested_fix: str = ""
    confidence: float = 0.0
    needs_review: bool = False
    flags: list[str] = []
    retrieved_law: list[dict] = []
    retrieved_sections: list[dict] = []
    prompt_version: str = ""
    model: str = ""


class ReviewAction(BaseModel):
    action: Literal["approve", "reject", "edit", "reset"]
    reason: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=1000)
    explanation: str | None = Field(default=None, max_length=1500)
    suggested_fix: str | None = Field(default=None, max_length=1500)
    status: Status | None = None
    reviewer: str | None = Field(default=None, max_length=100)
