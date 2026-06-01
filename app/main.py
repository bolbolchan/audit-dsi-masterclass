from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from models import (
    ResultsResponse,
    StatsResponse,
    Submission,
    SubmissionStored,
    SubmitResponse,
    SynthesisResponse,
)
from scoring import (
    AXES,
    compute_room_averages,
    compute_scores,
    get_axis_keys,
    get_axis_labels,
    get_national_averages,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "admin-secret")


# --- State global en mémoire ---
submissions: list[SubmissionStored] = []
voting_open: bool = True
synthesis_text: str | None = None
synthesis_status: str = "pending"  # "pending" | "ready"
room_avg_cache: list[float] | None = None
objections_text: str | None = None
objections_status: str = "pending"
punchline_text: str | None = None
punchline_status: str = "pending"

# --- State Open Source (Llama 70B via RunPod) ---
synthesis_os_text: str | None = None
synthesis_os_status: str = "pending"
objections_os_text: str | None = None
objections_os_status: str = "pending"
punchline_os_text: str | None = None
punchline_os_status: str = "pending"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Audit DSI Live — Serveur démarré")
    yield
    logger.info("Audit DSI Live — Serveur arrêté")


app = FastAPI(title="Audit DSI Live", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


# --- Routes pages ---


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("static/index.html") as f:
        return HTMLResponse(content=f.read())


@app.get("/dashboard.html", response_class=HTMLResponse)
async def dashboard():
    with open("static/dashboard.html") as f:
        return HTMLResponse(content=f.read())


@app.get("/dashboardOS.html", response_class=HTMLResponse)
async def dashboard_os():
    with open("static/dashboardOS.html") as f:
        return HTMLResponse(content=f.read())


# --- Routes API ---


@app.post("/api/submit", response_model=SubmitResponse)
async def submit(submission: Submission, background_tasks: BackgroundTasks):
    global voting_open

    if not voting_open:
        raise HTTPException(status_code=403, detail="Le vote est clôturé.")

    # Calcul des scores
    scores = compute_scores(submission)
    stored = SubmissionStored(**submission.model_dump(), scores=scores)
    submissions.append(stored)

    logger.info(
        f"Soumission reçue (#{len(submissions)}) — anonyme={submission.anonymous}"
    )

    # Si non-anonyme, déclencher l'audit individuel en arrière-plan
    if not submission.anonymous and submission.email:
        background_tasks.add_task(_generate_and_send_individual_audit, stored)

    return SubmitResponse(
        status="ok",
        message=(
            "Merci ! Votre audit personnalisé vous sera envoyé par email."
            if not submission.anonymous
            else "Merci pour votre contribution anonyme !"
        ),
    )


@app.post("/api/close-vote")
async def close_vote(
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
):
    global voting_open, synthesis_status, room_avg_cache, objections_status, punchline_status
    global synthesis_os_status, objections_os_status, punchline_os_status

    # Vérification du token admin
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Token admin invalide.")

    if not voting_open:
        return JSONResponse(
            content={"status": "already_closed", "total_responses": len(submissions)}
        )

    voting_open = False
    synthesis_status = "pending"
    objections_status = "pending"
    punchline_status = "pending"
    synthesis_os_status = "pending"
    objections_os_status = "pending"
    punchline_os_status = "pending"

    # Calculer les moyennes de la salle
    room_avg_cache = compute_room_averages(submissions)

    logger.info(f"Vote clôturé — {len(submissions)} réponses")

    # Lancer les 3 appels LLM en arrière-plan (GPT-5.5)
    background_tasks.add_task(_generate_collective_synthesis)
    background_tasks.add_task(_generate_objections)
    background_tasks.add_task(_generate_punchline)

    # Lancer les 3 appels LLM Open Source en parallèle (Llama 70B via RunPod)
    background_tasks.add_task(_generate_collective_synthesis_os)
    background_tasks.add_task(_generate_objections_os)
    background_tasks.add_task(_generate_punchline_os)

    return JSONResponse(
        content={"status": "closed", "total_responses": len(submissions)}
    )


@app.post("/api/reset")
async def reset_vote(
    authorization: str | None = Header(default=None),
):
    global voting_open, synthesis_text, synthesis_status, room_avg_cache, objections_text, objections_status, punchline_text, punchline_status
    global synthesis_os_text, synthesis_os_status, objections_os_text, objections_os_status, punchline_os_text, punchline_os_status

    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Token admin invalide.")

    submissions.clear()
    voting_open = True
    synthesis_text = None
    synthesis_status = "pending"
    room_avg_cache = None
    objections_text = None
    objections_status = "pending"
    punchline_text = None
    punchline_status = "pending"
    synthesis_os_text = None
    synthesis_os_status = "pending"
    objections_os_text = None
    objections_os_status = "pending"
    punchline_os_text = None
    punchline_os_status = "pending"

    logger.info("Reset complet — vote réouvert, données purgées")
    return JSONResponse(content={"status": "reset", "voting_open": True})


@app.get("/api/results", response_model=ResultsResponse)
async def results():
    room_avg = compute_room_averages(submissions)
    national_avg = get_national_averages()
    verbatims = [s.q8 for s in submissions if s.q8.strip()]

    return ResultsResponse(
        axes=get_axis_keys(),
        labels=get_axis_labels(),
        room_avg=room_avg,
        national_avg=national_avg,
        total=len(submissions),
        verbatims=verbatims,
    )


@app.get("/api/synthesis", response_model=SynthesisResponse)
async def synthesis():
    return SynthesisResponse(status=synthesis_status, text=synthesis_text)


@app.get("/api/objections")
async def objections():
    return JSONResponse(content={"status": objections_status, "text": objections_text})


@app.get("/api/punchline")
async def punchline():
    return JSONResponse(content={"status": punchline_status, "text": punchline_text})


@app.get("/api/synthesis-os")
async def synthesis_os():
    return JSONResponse(content={"status": synthesis_os_status, "text": synthesis_os_text})


@app.get("/api/objections-os")
async def objections_os():
    return JSONResponse(content={"status": objections_os_status, "text": objections_os_text})


@app.get("/api/punchline-os")
async def punchline_os():
    return JSONResponse(content={"status": punchline_os_status, "text": punchline_os_text})


@app.get("/api/stats", response_model=StatsResponse)
async def stats():
    return StatsResponse(total_responses=len(submissions), voting_open=voting_open)


# --- Background tasks ---


async def _generate_collective_synthesis():
    global synthesis_text, synthesis_status

    try:
        from llm import generate_collective_synthesis

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        labels = get_axis_labels()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        verbatims = [s.q8 for s in submissions if s.q8.strip()]

        synthesis_text = await generate_collective_synthesis(
            room_scores=room_scores,
            national_scores=national_scores,
            verbatims=verbatims,
            total=len(submissions),
        )
        synthesis_status = "ready"
        logger.info("Synthèse collective générée avec succès")
    except Exception as e:
        logger.exception("Erreur lors de la génération de la synthèse collective")
        synthesis_text = f"Erreur lors de la génération de la synthèse : {e}"
        synthesis_status = "ready"


async def _generate_and_send_individual_audit(stored: SubmissionStored):
    try:
        from email_sender import send_audit_email
        from llm import generate_individual_audit
        from pdf_generator import generate_audit_pdf

        national_avg = get_national_averages()
        keys = get_axis_keys()
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        # Générer le texte d'audit via LLM
        audit_text = await generate_individual_audit(
            name=stored.name or "Anonyme",
            company=stored.company or "Non renseigné",
            taille=stored.q1,
            answers={},
            scores=stored.scores,
            national_scores=national_scores,
            verbatim=stored.q8,
        )

        # Générer le PDF
        pdf_bytes = await generate_audit_pdf(
            name=stored.name or "Anonyme",
            company=stored.company or "Non renseigné",
            taille=stored.q1,
            scores=stored.scores,
            national_scores=national_scores,
            room_avg=room_avg_cache,
            audit_text=audit_text,
        )

        # Envoyer par email
        success = await send_audit_email(
            to_email=stored.email,
            name=stored.name or "Participant",
            pdf_bytes=pdf_bytes,
        )

        if success:
            logger.info(f"Audit individuel envoyé à {stored.email}")
        else:
            logger.error(f"Échec de l'envoi de l'audit à {stored.email}")

    except Exception as e:
        logger.exception(f"Erreur audit individuel pour {stored.email}: {e}")


async def _generate_objections():
    global objections_text, objections_status

    try:
        from llm import generate_objections

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        objections_text = await generate_objections(
            room_scores=room_scores,
            national_scores=national_scores,
            total=len(submissions),
        )
        objections_status = "ready"
        logger.info("Objections générées avec succès")
    except Exception as e:
        logger.exception("Erreur lors de la génération des objections")
        objections_text = f"Erreur : {e}"
        objections_status = "ready"


async def _generate_punchline():
    global punchline_text, punchline_status

    try:
        from llm import generate_punchline

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        punchline_text = await generate_punchline(
            room_scores=room_scores,
            national_scores=national_scores,
        )
        punchline_status = "ready"
        logger.info(f"Punchline générée : {punchline_text}")
    except Exception as e:
        logger.exception("Erreur lors de la génération de la punchline")
        punchline_text = ""
        punchline_status = "ready"


# --- Background tasks Open Source (Llama 70B via RunPod) ---


async def _generate_collective_synthesis_os():
    global synthesis_os_text, synthesis_os_status

    try:
        from llm_os import generate_collective_synthesis

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        labels = get_axis_labels()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        verbatims = [s.q8 for s in submissions if s.q8.strip()]

        synthesis_os_text = await generate_collective_synthesis(
            room_scores=room_scores,
            national_scores=national_scores,
            verbatims=verbatims,
            total=len(submissions),
        )
        synthesis_os_status = "ready"
        logger.info("Synthèse collective OS (Llama 70B) générée avec succès")
    except Exception as e:
        logger.exception("Erreur lors de la génération de la synthèse OS")
        synthesis_os_text = f"Erreur Llama 70B : {e}"
        synthesis_os_status = "ready"


async def _generate_objections_os():
    global objections_os_text, objections_os_status

    try:
        from llm_os import generate_objections

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        objections_os_text = await generate_objections(
            room_scores=room_scores,
            national_scores=national_scores,
            total=len(submissions),
        )
        objections_os_status = "ready"
        logger.info("Objections OS (Llama 70B) générées avec succès")
    except Exception as e:
        logger.exception("Erreur lors de la génération des objections OS")
        objections_os_text = f"Erreur Llama 70B : {e}"
        objections_os_status = "ready"


async def _generate_punchline_os():
    global punchline_os_text, punchline_os_status

    try:
        from llm_os import generate_punchline

        room_avg = compute_room_averages(submissions)
        national_avg = get_national_averages()
        keys = get_axis_keys()

        room_scores = {keys[i]: room_avg[i] for i in range(len(keys))}
        national_scores = {keys[i]: national_avg[i] for i in range(len(keys))}

        punchline_os_text = await generate_punchline(
            room_scores=room_scores,
            national_scores=national_scores,
        )
        punchline_os_status = "ready"
        logger.info(f"Punchline OS (Llama 70B) générée : {punchline_os_text}")
    except Exception as e:
        logger.exception("Erreur lors de la génération de la punchline OS")
        punchline_os_text = ""
        punchline_os_status = "ready"
