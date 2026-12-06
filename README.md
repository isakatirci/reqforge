# ReqForge — Clean-Room Local-First Desktop API Client

A clean-room, local-first desktop API client built with **Python 3.12 + PyWebView (Windows Edge WebView2) + React + TypeScript + Vite + Tailwind CSS + CodeMirror 6 + SQLite (WAL)**, informed by static architectural analysis of Postman Desktop `12.39.6` via **REA** (see [docs/architecture-spec.md](docs/architecture-spec.md)).

- **100% Local-First:** Zero cloud accounts, login walls, sync daemons, or telemetry. All collections, folders, requests, environments, globals, history, and settings persist locally in SQLite WAL (`%LOCALAPPDATA%\ReqForge\reqforge.db`).
- **Thread-Safe & High-Efficiency:** Non-blocking bounded `ThreadPoolExecutor` execution, instant streaming cancellation, pooled `httpx.Client` (HTTP/2 + LRU eviction), precompiled regexes, and 5 MB preview streaming caps.
- **Sandboxed `pm.*` JavaScript Runtime:** In-process C-level **QuickJS** (`quickjs`) with hard wall-clock timeout and 32 MiB memory cap — zero external Node.js dependency at runtime.

---

## Quick Start (Windows)

Double-click `run.bat` or execute it from PowerShell in the repository root. It automatically creates `backend\.venv` and builds `frontend\dist` if missing, then launches the desktop application:

```powershell
.\run.bat
```

---

## Prerequisites (Windows)

- **Python 3.12** (recommended; prebuilt wheels for `pywebview`, `quickjs`, `httpx[http2]`, `pydantic`)
- **uv** (or standard `python -m venv` + `pip`)
- **Node.js 20+** and **npm**
- **Microsoft Edge WebView2 Runtime** (preinstalled on Windows 10/11)

---

## Setup (PowerShell)

```powershell
# 1. Backend virtual environment & dependencies
Set-Location backend
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"

# 2. Frontend dependencies & production bundle
Set-Location frontend
npm install
npm run build
```

---

## Run the Desktop App (Production Bundle)

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.main
```

---

## Development Mode (Vite HMR + PyWebView)

Open two PowerShell terminals:

```powershell
# Terminal 1 — Vite dev server on http://127.0.0.1:5173
Set-Location frontend
npm run dev
```

```powershell
# Terminal 2 — Launch PyWebView pointing at Vite dev server
Set-Location backend
$env:APP_ENV = "dev"
.\.venv\Scripts\python.exe -m app.main
```

---

## Testing & Verification (PowerShell)

```powershell
# Backend unit, round-trip, sandbox, concurrency stress & live PyWebView E2E tests
Set-Location backend
.\.venv\Scripts\pytest.exe -v

# Frontend strict TypeScript check & production Vite build
Set-Location frontend
npm run typecheck
npm run build
```

---

## Windows Packaging (PyInstaller Example)

```powershell
# Ensure frontend/dist is freshly built first
Set-Location frontend
npm run build

# Bundle standalone Windows executable (requires pyinstaller in backend/.venv)
Set-Location backend
uv pip install --python .venv\Scripts\python.exe pyinstaller
.\.venv\Scripts\pyinstaller.exe `
  --noconfirm --windowed --name ReqForge `
  --add-data "..\frontend\dist;frontend\dist" `
  app\main.py
```

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Enter` | Send active request |
| `Ctrl+S` | Save active request |
| `Ctrl+T` | Open new request tab |
| `Ctrl+W` | Close active tab |
| `Ctrl+K` | Open Quick Search / Command Palette |
