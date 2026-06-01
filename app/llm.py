from __future__ import annotations

import os
from pathlib import Path

from openai import AsyncOpenAI

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5.5")

# ---------------------------------------------------------------------------
# RAG context -- load the book once at module level
# ---------------------------------------------------------------------------
_book_path = Path(__file__).parent / "data" / "livre.md"
try:
    book_content = _book_path.read_text(encoding="utf-8")
except (FileNotFoundError, OSError):
    book_content = ""

# ---------------------------------------------------------------------------
# OpenAI async client
# ---------------------------------------------------------------------------
client = AsyncOpenAI(api_key=OPENAI_API_KEY)

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
QUESTION_LABELS: dict[str, str] = {
    "q2": "Onboarding IT",
    "q3": "Identité SSO",
    "q4": "Source de vérité",
    "q5": "Souveraineté Data",
    "q6": "Pilotage BI",
    "q7": "Maturité IA",
}

SYSTEM_PROMPT = (
    "Tu es un CIO expert en gouvernance et architecture IT. "
    "Tu as assimilé le livre \"L'Architecture Identity Driven\" de Bilal Chabbi "
    "fourni ci-dessous :\n"
    f"{book_content}\n\n"
    "Tu réponds toujours en français, de manière directe et percutante."
)


# ---------------------------------------------------------------------------
# Public async functions
# ---------------------------------------------------------------------------
async def generate_collective_synthesis(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
    verbatims: list[str],
    total: int,
) -> str:
    """Generate a collective synthesis for the whole room."""

    # Build the per-question lines dynamically
    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)

    verbatims_block = "\n".join(f"- {v}" for v in verbatims) if verbatims else "- (aucun)"

    user_prompt = (
        f"Voici les résultats de la salle de {total} DSI :\n"
        f"{scores_block}\n\n"
        f"Verbatims \"baguette magique\" :\n"
        f"{verbatims_block}\n\n"
        "Rédige une synthèse critique et percutante de 3-4 phrases reflétant la maturité "
        "de la salle face aux concepts du livre. Compare leurs résultats aux moyennes "
        "nationales françaises. Texte brut, sans fioritures ni salutations."
    )

    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:  # noqa: BLE001
        return f"Erreur lors de la génération de la synthèse collective : {exc}"


async def generate_individual_audit(
    name: str,
    company: str,
    taille: str,
    answers: dict,
    scores: dict[str, float],
    national_scores: dict[str, float],
    verbatim: str,
) -> str:
    """Generate a personalised audit report for a single respondent."""

    # Build the per-question lines dynamically
    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        score_pct = scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        short_label = {
            "q2": "Onboarding",
            "q3": "SSO",
            "q4": "Source de vérité",
            "q5": "Souveraineté Data",
            "q6": "Pilotage BI",
            "q7": "Maturité IA",
        }[key]
        lines.append(
            f"- {key.upper()} {short_label} : score {score_pct}% (national: {nat_pct}%)"
        )

    scores_block = "\n".join(lines)

    user_prompt = (
        f"Voici les réponses d'un DSI ({name}, {company}, {taille} collaborateurs) :\n"
        f"{scores_block}\n"
        f"- Q8 Baguette magique : \"{verbatim}\"\n\n"
        "Rédige un audit personnalisé structuré en 3 parties :\n"
        "1. DIAGNOSTIC : Évalue la maturité globale en 2-3 phrases\n"
        "2. POINTS FORTS : Ce qui est au-dessus ou au niveau de la moyenne nationale\n"
        "3. RECOMMANDATIONS PRIORITAIRES : 3-5 actions concrètes tirées du livre, "
        "classées par impact, en lien direct avec les faiblesses identifiées"
    )

    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:  # noqa: BLE001
        return f"Erreur lors de la génération de l'audit individuel : {exc}"


async def generate_objections(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
    total: int,
) -> str:
    """Generate objection-handling arguments based on room weaknesses."""

    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)

    user_prompt = (
        f"Voici les résultats de la salle de {total} DSI :\n"
        f"{scores_block}\n\n"
        "En te basant sur la section 'Executive Defense — Lever les objections' du livre "
        "et sur le bon sens, identifie les 3 objections les plus probables que ces DSI "
        "rencontrent dans leur entreprise vu leurs faiblesses. Pour chaque objection, "
        "donne l'objection en gras puis l'argument pour la lever en 2 phrases max.\n\n"
        "Format attendu :\n"
        "**Objection** → Argument\n\n"
        "Sois direct, percutant, pas de blabla."
    )

    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:  # noqa: BLE001
        return f"Erreur : {exc}"


async def generate_punchline(
    room_scores: dict[str, float],
    national_scores: dict[str, float],
) -> str:
    """Generate a punchline from the book based on room results."""

    lines: list[str] = []
    for key, label in QUESTION_LABELS.items():
        room_pct = room_scores.get(key, 0)
        nat_pct = national_scores.get(key, 0)
        lines.append(f"- {label} : {room_pct}% (national: {nat_pct}%)")

    scores_block = "\n".join(lines)

    user_prompt = (
        f"Voici les résultats de la salle :\n"
        f"{scores_block}\n\n"
        "Choisis UNE SEULE punchline de la section 'Punchlines du livre' qui correspond "
        "le mieux à la faiblesse principale de cette salle. Retourne UNIQUEMENT la "
        "punchline, sans guillemets, sans explication, rien d'autre."
    )

    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip().strip('"').strip("«").strip("»").strip()
    except Exception as exc:  # noqa: BLE001
        return ""
