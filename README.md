# LifeForge

LifeForge is a local-first desktop productivity app built with Python and PyQt6. It combines document reading, OCR hooks, format conversion, rich notes, clipboard history, daily planning, habits, Pomodoro focus, an Eisenhower matrix, translation, transcription hooks, and weekly reports.

The app is designed to start even when heavy native tools are missing. Optional features show actionable errors instead of breaking the whole program.

## Quick Start on Windows

From the repository root:

```powershell
.\scripts\run.ps1
```

That creates `.venv`, installs only the base GUI dependencies, and launches the app.

If PowerShell blocks scripts, use the wrapper instead:

```powershell
.\scripts\run.bat
```

For every optional Python feature:

```powershell
.\scripts\run.ps1 -Full
```

## Manual Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-base.txt
.\.venv\Scripts\python.exe -m lifeforge
```

Install `requirements-full.txt` when you want all Python integrations.

## Optional Native Tools

These are not required to open LifeForge:

| Feature | Native tool |
| --- | --- |
| OCR for images and scanned PDFs | Tesseract OCR with `eng` and `chi_sim` language data |
| DOCX to PDF fallback | LibreOffice (`soffice`) |
| Best Windows DOCX to PDF path | Microsoft Word, used by `docx2pdf` |
| Whisper transcription | FFmpeg and a working microphone/audio device |
| LanguageTool grammar checks | Java may be downloaded or required by `language-tool-python` |

Check your current environment:

```powershell
.\scripts\check-env.ps1
```

or:

```powershell
.\scripts\check-env.bat
```

## Operation Guide

Launch the app, then use the left sidebar:

- Documents: open or drop DOCX, PDF, PNG, JPG, or JPEG files; run spelling, summary, translation, recording, and transcription actions.
- Converter: convert DOCX to PDF, combine images into PDF, preview images, and monitor a folder for batch conversion.
- Notepad: write rich text notes, search notes, export TXT/DOCX, and reuse text clipboard history.
- Planner: manage daily tasks, weekly progress, monthly goals, daily habits, and daily reflection notes.
- Focus: run Pomodoro sessions with optional lockdown mode and organize tasks in an Eisenhower matrix.

Data is stored locally. On Windows the default location is:

```text
%APPDATA%\LifeForge
```

Set `LIFEFORGE_HOME` to move data elsewhere, which is useful for testing or portable runs.

## Development

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall lifeforge
```

The GitHub Actions workflow runs tests on Python 3.10 and 3.12.
