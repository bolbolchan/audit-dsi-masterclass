from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field
from typing import Optional


class Submission(BaseModel):
    anonymous: bool = True
    email: Optional[EmailStr] = None
    name: Optional[str] = None
    company: Optional[str] = None

    q1: str  # Taille : "10-100" | "100-1000" | "1000+"
    q2: int = Field(ge=1, le=3)  # Onboarding IT
    q3: int = Field(ge=1, le=3)  # SSO
    q4: int = Field(ge=1, le=2)  # Source de vérité
    q5: int = Field(ge=1, le=3)  # Souveraineté Data
    q6: int = Field(ge=1, le=2)  # Pilotage BI
    q7: list[int] = Field(min_length=1)  # IA Générative (multi-sélection, valeurs 1-4)
    q8: str = ""  # Verbatim libre


class SubmissionStored(Submission):
    """Submission enrichie avec les scores normalisés."""
    scores: dict[str, float] = {}  # axe -> score normalisé 0-100


class AxisResult(BaseModel):
    key: str
    label: str
    room_avg: float
    national_avg: float


class ResultsResponse(BaseModel):
    axes: list[str]
    labels: list[str]
    room_avg: list[float]
    national_avg: list[float]
    total: int
    verbatims: list[str] = []


class SynthesisResponse(BaseModel):
    status: str  # "pending" | "ready"
    text: Optional[str] = None


class StatsResponse(BaseModel):
    total_responses: int
    voting_open: bool


class SubmitResponse(BaseModel):
    status: str
    message: str
