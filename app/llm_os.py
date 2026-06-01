from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration — RunPod vLLM endpoint (Llama 3.3 70B Instruct FP8)
# ---------------------------------------------------------------------------
RUNPOD_API_KEY = os.environ.get("RUNPOD_API_KEY", "")
RUNPOD_ENDPOINT_ID = os.environ.get("RUNPOD_ENDPOINT_ID", "")
RUNPOD_MODEL = os.environ.get(
    "RUNPOD_MODEL", "neuralmagic/Meta-Llama-3.3-70B-Instruct-FP8"
)

RUNPOD_BASE = f"https://api.runpod.ai/v2/{RUNPOD_ENDPOINT_ID}"

# ---------------------------------------------------------------------------
# RAG context — same book as the GPT-5.5 route
# ---------------------------------------------------------------------------
_book_path = Path(__file__).parent / "data" / "livre.md"
try:
    book_content = _book_path.read_text(encoding="utf-8")
except (FileNotFoundError, OSError):
    book_content = ""

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
QUESTION_LABELS: dict[str, str] = {
    "q2": "Onboarding IT",
    "q3": "Identite SSO",
    "q4": "Source de verite",
    "q5": "Souverainete Data",
    "q6": "Pilotage BI",
    "q7": "Maturite IA",
}

SYSTEM_PROMPT = (
    "Tu es un CIO expert en gouvernance et architecture IT. "
    'Tu as assimile le livre "L\'Architecture Identity Driven" de Bilal Chabbi '
    "fourni ci-dessous :\n"
    f"{book_content}\n\n"
    "Tu reponds toujours en francais, de maniere directe et percutante."
)


# ---------------------------------------------------------------------------
# RunPod async API helper (avoids CloudFlare timeout on cold starts)
# ---------------------------------------------------------------------------
async def _runpod_chat(messages: list[dict], max_tokens: int = 1024, temperature: float = 0.7) -> str:
    """Submit a chat completion to RunPod and poll until done."""

    headers = {
        "Authorization": f"Bearer {RUNPOD_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "input": {
            "openai_route": "/v1/chat/completions",
            "openai_input": {
                "model": RUNPOD_MODEL,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        }
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Submit the job
        resp = await client.post(f"{RUNPOD_BASE}/run", headers=headers, json=payload)
        resp.raise_for_status()
        job = resp.json()
        job_id = job["id"]
        status = job.get("status", "IN_QUEUE")

        logger.info(f"RunPod job {job_id} submitted — status: {status}")

        # If already completed (unlikely but possible with warm worker)
        if status == "COMPLETED":
            return _extract_text(job.get("output", {}))

        # 2. Poll for completion (up to 10 minutes)
        for _ in range(120):  # 120 * 5s = 10 minutes
            await asyncio.sleep(5)
            resp = await client.get(f"{RUNPOD_BASE}/status/{job_id}", headers=headers)
            resp.raise_for_status()
            result = resp.json()
            status = result.get("status", "UNKNOWN")

            if status == "COMPLETED":
                logger.info(f"RunPod job {job_id} completed")
                return _extract_text(result.get("output", {}))
            elif status in ("FAILED", "CANCELLED", "TIMED_OUT"):
                error = result.get("error", "Unknown error")
                logger.error(f"RunPod job {job_id} failed: {status} — {error}")
                return f"Erreur RunPod ({status}): {error}"

        return "Erreur : timeout RunPod (10 min)"


def _extract_text(output: dict | list | str) -> str:
    """Extract the assistant message from RunPod vLLM output.

    RunPod wraps the OpenAI response in a list, e.g.:
    [{"choices": [{"message": {"content": "..."}}], ...}]
    """
    if isinstance(output, str):
        return output.strip()
    # RunPod returns output as a list wrapping the OpenAI response
    if isinstance(output, list) and len(output) > 0:
        output = output[0]
    if isinstance(output, dict):
        # Check for error
        if "error" in output or output.get("object") == "error":
            return f"Erreur vLLM: {output.get('message', output.get('error', 'Unknown'))}"
        # OpenAI-formatted response
        choices = output.get("choices", [])
        if choices:
            msg = choices[0].get("message", {})
            return msg.get("content", "").strip()
        # Direct text field
        if "text" in output:
            return output["text"]
    return str(output)


# ---------------------------------------------------------------------------
# Public async functions
# ---------------------------------------------------------------------------
async def generate_collective_synthesis(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
    verbatims: list[str],
    total: int,
) -> str:
    """Generate a collective synthesis using Llama 70B on RunPod."""

    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)
    verbatims_block = (
        "\n".join(f"- {v}" for v in verbatims) if verbatims else "- (aucun)"
    )

    user_prompt = (
        f"Voici les resultats de la salle de {total} DSI :\n"
        f"{scores_block}\n\n"
        f'Verbatims "baguette magique" :\n'
        f"{verbatims_block}\n\n"
        "Redige une synthese critique et percutante de 3-4 phrases refletant la maturite "
        "de la salle face aux concepts du livre. Compare leurs resultats aux moyennes "
        "nationales francaises. Texte brut, sans fioritures ni salutations."
    )

    try:
        return await _runpod_chat(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=1024,
        )
    except Exception as exc:  # noqa: BLE001
        return f"Erreur Llama 70B : {exc}"


async def generate_objections(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
    total: int,
) -> str:
    """Generate objection-handling arguments using Llama 70B."""

    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)

    user_prompt = (
        f"Voici les resultats de la salle de {total} DSI :\n"
        f"{scores_block}\n\n"
        "En te basant sur la section 'Executive Defense - Lever les objections' du livre "
        "et sur le bon sens, identifie les 3 objections les plus probables que ces DSI "
        "rencontrent dans leur entreprise vu leurs faiblesses. Pour chaque objection, "
        "donne l'objection en gras puis l'argument pour la lever en 2 phrases max.\n\n"
        "Format attendu :\n"
        "**Objection** -> Argument\n\n"
        "Sois direct, percutant, pas de blabla."
    )

    try:
        return await _runpod_chat(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=1024,
        )
    except Exception as exc:  # noqa: BLE001
        return f"Erreur Llama 70B : {exc}"


async def generate_punchline(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
) -> str:
    """Generate a punchline using Llama 70B."""

    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)

    user_prompt = (
        f"Voici les resultats de la salle :\n"
        f"{scores_block}\n\n"
        "Choisis UNE SEULE punchline de la section 'Punchlines du livre' qui correspond "
        "le mieux a la faiblesse principale de cette salle. Retourne UNIQUEMENT la "
        "punchline, sans guillemets, sans explication, rien d'autre."
    )

    try:
        raw = await _runpod_chat(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=256,
        )
        return raw.strip('"').strip("\u00ab").strip("\u00bb").strip()
    except Exception as exc:  # noqa: BLE001
        return ""
