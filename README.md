# Audit de Maturite IT — Masterclass DSI

Application web pour animer une masterclass DSI en temps reel : les participants repondent a un formulaire (via QR code), et un dashboard projete affiche les resultats collectifs avec un radar comparatif (salle vs moyenne nationale francaise) et une synthese generee par IA.

## Fonctionnalites

- **Formulaire mobile-first** : 8 questions sur la maturite IT (identite, SSO, data, BI, IA)
- **Mode personnalise** : audit PDF individuel envoye par email (genere par GPT)
- **Mode anonyme** : contribution aux stats collectives
- **Dashboard GPT** (`/dashboard.html`) : radar + synthese via OpenAI (GPT-5.5)
- **Dashboard Open Source** (`/dashboardOS.html`) : radar + synthese via Llama 70B sur RunPod (theme violet)
- **Admin** : cloture du vote, reset, token de securite

## Stack technique

| Composant | Technologie |
|-----------|-------------|
| Back-end | FastAPI + Uvicorn (Python 3.12) |
| Front-end | HTML + Tailwind CSS (CDN) + Chart.js (CDN) |
| LLM (option 1) | OpenAI API (GPT-5.5) |
| LLM (option 2) | Llama 70B sur RunPod Serverless (vLLM) |
| PDF | WeasyPrint |
| Email | SMTP (smtplib) |
| Deploy | Docker + docker-compose |

## Installation

### 1. Cloner le repo

```bash
git clone https://github.com/votre-compte/audit-dsi-masterclass.git
cd audit-dsi-masterclass
```

### 2. Configurer les variables d'environnement

```bash
cp .env.example .env
```

Editez `.env` avec vos valeurs :

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | Cle API OpenAI |
| `OPENAI_MODEL` | Modele OpenAI (ex: `gpt-5.5`, `gpt-4o`) |
| `SMTP_HOST` | Serveur SMTP (ex: `smtp.gmail.com`) |
| `SMTP_PORT` | Port SMTP (ex: `587`) |
| `SMTP_USER` | Utilisateur SMTP |
| `SMTP_PASSWORD` | Mot de passe SMTP (ou App Password pour Gmail) |
| `SMTP_FROM` | Adresse email expediteur |
| `ADMIN_TOKEN` | Token secret pour les actions admin (cloture/reset) |
| `RUNPOD_API_KEY` | Cle API RunPod (pour le dashboard Open Source) |
| `RUNPOD_ENDPOINT_ID` | ID de l'endpoint RunPod Serverless |
| `RUNPOD_MODEL` | Modele vLLM (ex: `neuralmagic/Meta-Llama-3.1-70B-Instruct-FP8`) |

### 3. Ajouter votre logo (optionnel)

Placez votre logo au format SVG ou PNG dans :
```
app/static/assets/logo.svg
```

### 4. Lancer avec Docker

```bash
docker compose up --build
```

L'application sera accessible sur `http://localhost:8080`.

## Routes principales

| Route | Description |
|-------|-------------|
| `/` | Formulaire de vote (mobile) |
| `/dashboard.html` | Dashboard GPT (projection) |
| `/dashboardOS.html` | Dashboard Llama 70B (projection) |
| `POST /api/submit` | Soumettre une reponse |
| `POST /api/close-vote` | Cloturer le vote (token admin requis) |
| `POST /api/reset` | Reset complet (token admin requis) |
| `GET /api/results` | Resultats du radar |
| `GET /api/stats` | Stats (nombre de reponses, etat du vote) |
| `GET /api/synthesis` | Synthese GPT |
| `GET /api/synthesis-os` | Synthese Llama 70B |

## Configuration RunPod (dashboard Open Source)

Pour utiliser le dashboard Llama 70B, vous devez :

1. Creer un compte sur [RunPod](https://runpod.io)
2. Creer un **Serverless Endpoint** avec :
   - Image : `runpod/worker-v1-vllm:v2.4.0stable-cuda12.1.0`
   - Modele : `neuralmagic/Meta-Llama-3.1-70B-Instruct-FP8`
   - GPU : H100 80GB (ou A100 80GB)
   - Flashboot : active
   - Workers min: 0, max: 1
3. Copier l'API Key et l'Endpoint ID dans votre `.env`

## Personnalisation

### Couleurs

Les couleurs du theme sont definies dans chaque fichier HTML via la config Tailwind (`brand.*`) et dans `app/static/css/style.css` (variables CSS `--brand-*`).

### Benchmarks nationaux

Les moyennes nationales francaises sont dans `app/data/benchmarks.json`. Modifiez-les pour adapter a votre contexte.

### Contenu RAG

Le fichier `app/data/livre.md` contient le contexte injecte dans le system prompt des LLM. Remplacez-le par votre propre contenu.

## Licence

MIT
