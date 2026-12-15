# Building the Windows installer with GitHub Actions

1. Commit and push the complete project to a GitHub repository. Make sure `.github/workflows/windows-exe.yml` is included (GitHub hides dot-folders in some local file pickers).
2. In GitHub, open **Actions** and enable workflows if prompted.
3. Choose **Build Dentiq Windows Installer** → **Run workflow** → **Run workflow**.
4. Wait for the `build-windows` job to finish successfully.
5. Open the completed run and download **Dentiq-Windows-Installer** under **Artifacts**. The file is `Dentiq-Setup-1.1.0-x64.exe`.

For a permanent Release download, create and push a version tag:

```bash
git tag v1.1.0
git push origin v1.1.0
```

The same workflow builds the installer, uploads the artifact, and attaches the `.exe` to a GitHub Release.

## What the installer does

The installer packages the Electron desktop shell and the application source. On first launch, the shell copies the runtime project into the user's application-data directory, preserves the user's `.env` configuration during application upgrades, and runs `docker compose up -d --build`. Docker then starts PostgreSQL, Redis, Ollama, the API and the Next.js interface. The Ollama model service pulls `qwen2.5vl:3b` and `qwen2.5:3b` once and keeps them in a persistent Docker volume.

## Requirements and limitations

- Windows 10/11 x64 and Docker Desktop with Linux containers enabled.
- Internet access for the initial image, dependency and model downloads.
- Adequate RAM and CPU for local inference. The default package uses CPU inference; GPU passthrough is not configured.
- The `.exe` is a desktop launcher/installer, not a fully self-contained replacement for Docker Desktop. Docker Desktop must be installed and running.

The GitHub Actions runner builds the Windows installer; it does not run the packaged clinical workflow end-to-end. Validate the first installation on a clean Windows machine before distributing it to users.
