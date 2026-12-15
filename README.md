# Dentiq — Dental Intelligence Desktop

Dentiq is a multilingual dental triage and clinical decision-support workspace. It combines structured patient intake, image observations, a dental knowledge base, case history and clinician-oriented summaries. It is **not a diagnostic medical device** and does not replace an examination by a licensed dental professional.

## Windows desktop edition

The GitHub Actions workflow at `.github/workflows/windows-exe.yml` builds a Windows x64 installer.

1. Push this repository to GitHub.
2. Open **Actions → Build Dentiq Windows Installer → Run workflow** (or push a tag such as `v1.1.0`).
3. Download `Dentiq-Windows-Installer` from the completed workflow's Artifacts section. A version tag also creates a GitHub Release with the `.exe`.
4. Install Dentiq. On first launch it copies its runtime files into the user's application-data folder and starts the Docker Compose services.

### Required on the Windows computer

- Windows 10/11 x64
- Docker Desktop (running, with Linux containers enabled)
- Internet access for the first setup: Docker images, Python/Node dependencies and the local AI models are downloaded once

Ollama runs as a Docker service bundled in the Compose stack. On first startup, it downloads `qwen2.5vl:3b` for image understanding and `qwen2.5:3b` for text. Both models run locally and **do not require an API key or paid inference account**. Patient images are sent only to the local Ollama container on the same computer, not to a hosted vision API. Local CPU/RAM resources perform the inference; GPU acceleration is not configured in the default Windows package.

After first launch, the app is available inside the Dentiq desktop window. The containers remain running when the window closes so that subsequent launches are faster. To stop the services, open a terminal in `%APPDATA%\dentiq-desktop\project` and run `docker compose down`.

## Vision configuration

`VISION_PROVIDER=ollama` enables the local Qwen vision-language model. `OLLAMA_VISION_MODEL=qwen2.5vl:3b` selects the model. The existing MobileNet oral-disease classifier remains available as a fallback when Ollama cannot be reached. Set `VISION_PROVIDER=local_classifier` to disable the VLM path. No Gemini, OpenAI, Anthropic or other cloud API key is needed for local image analysis.

## Development

- Backend: FastAPI, PostgreSQL/pgvector, Redis, SQLAlchemy
- Frontend: Next.js 14, React 18, TypeScript, Tailwind CSS
- Desktop shell: Electron + electron-builder
- Vision: Ollama Qwen2.5-VL (local) + bundled MobileNet classifier fallback

For local development, copy `backend/.env.example` to `backend/.env`, then run `docker compose up --build`. Compose starts Ollama and pulls both local models automatically on first startup. Frontend: `http://localhost:3000`; API docs: `http://localhost:8000/docs`.

## Privacy and clinical safety

The default vision workflow uses local inference. Protect the computer and its database like any system containing sensitive health information. Do not upload identifiable patient images unless you have an appropriate lawful basis and patient consent. Model-generated observations can be wrong; urgent symptoms and red flags require professional assessment.
