$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "Project venv not found. Run: .\scripts\run.ps1"
    exit 1
}

$CheckScript = @'
import importlib.util
import shutil
import sys

modules = [
    "PyQt6", "qdarkstyle", "qtawesome", "docx", "fitz", "PIL",
    "pytesseract", "img2pdf", "docx2pdf", "language_tool_python",
    "pycorrector", "sumy", "deep_translator", "whisper",
    "sounddevice", "soundfile", "reportlab", "numpy",
]

print("Python:", sys.executable)
for module in modules:
    print(f"{module}: {'ok' if importlib.util.find_spec(module) else 'missing'}")

for exe in ["tesseract", "soffice", "libreoffice", "ffmpeg"]:
    print(f"{exe}: {shutil.which(exe) or 'missing'}")
'@

$CheckScript | & $Python -
