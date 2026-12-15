# Run on Windows / PyCharm

## Prerequisites
- Docker Desktop
- Optional: [Ollama](https://ollama.com) + `ollama pull qwen2.5:3b`

## Steps
1. Open the project folder in PyCharm.
2. Edit `backend/.env`:
   - `LLM_PROVIDER=ollama` (or `rules` if no model host)
   - `OLLAMA_BASE_URL=http://host.docker.internal:11434`
   - `ADMIN_EMAILS=your@email.com`
   - `SECRET_KEY=` a long random string
3. Terminal:

```powershell
docker compose up --build
```

4. App: http://localhost:3000  
5. API: http://localhost:8000/docs  

## Notes
- First start may take a few minutes (image build + DB init).
- Partner clinics: edit `data/clinics.json`.
- Vision: place trained weights at `models/oral-diseases/model.pt` when available.
