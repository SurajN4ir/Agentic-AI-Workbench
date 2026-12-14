# Safe Storage Migration Plan (`C:` → `D:`)

## Current Disk & Cache Snapshot (Observed 2026-12-08)
- `C:\` free space: **6.89 GB** (below the 20 GB safety target)
- `D:\` free space: **512.22 GB**
- `OLLAMA_MODELS`: currently unset (defaults to `%USERPROFILE%\.ollama\models` on `C:`)
- Installed Ollama models: `llama3.2:latest` (2.0 GB), `qwen3:8b` (5.2 GB), `qwen3.5:4b` (3.4 GB), `qwen3.5:4b-hermes` (3.4 GB), `gemma4:e4b` (9.6 GB), `all-minilm:l6-v2` (45 MB) — ~23.6 GB total.

## Non-Destructive Migration Steps (Requires User Approval Before Execution)

1. **Create target directories on `D:`:**
   - `D:\SovereignAI\ollama_models`
   - `D:\SovereignAI\hf_cache`
   - `D:\SovereignAI\torch_cache`
2. **Stop Ollama cleanly** before copying (`taskkill /IM ollama.exe /F` or quit system tray app).
3. **Copy (do not move yet) existing Ollama blobs & manifests to `D:`:**
   ```powershell
   robocopy "$env:USERPROFILE\.ollama\models" "D:\SovereignAI\ollama_models" /E /COPY:DAT /R:2 /W:2
   ```
4. **Set persistent User environment variables** pointing to `D:`:
   ```powershell
   [Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\SovereignAI\ollama_models", "User")
   [Environment]::SetEnvironmentVariable("HF_HOME", "D:\SovereignAI\hf_cache", "User")
   [Environment]::SetEnvironmentVariable("TORCH_HOME", "D:\SovereignAI\torch_cache", "User")
   ```
5. **Verify Ollama reads from `D:`:**
   - Restart terminal / Ollama daemon (`ollama serve`)
   - Run `ollama list` and a quick `ollama run llama3.2:latest "Reply OK"` test.
6. **Only after verification & explicit user approval:** remove `%USERPROFILE%\.ollama\models` to reclaim ~23.6 GB on `C:`, bringing `C:` free space to ~30.5 GB (above the 20 GB target).
