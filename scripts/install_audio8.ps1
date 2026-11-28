# Installs Audio8 TTS (github.com/Edge0-AI/Audio8_TTS) for the app's recorded voices (crcontent/audio8.py):
# its repo and its own Python 3.11 env with CUDA PyTorch, in <data folder>\audio8, never in the app's .venv.
# The model (Edge0/Audio8-TTS-Realistic-Air) downloads into <data folder>\audio8\hf on first use.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\install_audio8.ps1 [-DataFolder E:\ShortStudio]
param([string]$DataFolder = "")
$ErrorActionPreference = "Stop"
if (-not $DataFolder) {
    # the data folder the app uses (locations.py), read by the app's own Python
    $DataFolder = & "$PSScriptRoot\..\.venv\Scripts\python.exe" -c "from crcontent.config import ROOT; print(ROOT)"
}
$home8 = Join-Path $DataFolder "audio8"
New-Item -ItemType Directory -Force $home8 | Out-Null
Set-Location $home8
if (-not (Test-Path repo)) { git clone --depth 1 https://github.com/Edge0-AI/Audio8_TTS.git repo }
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv }
.\.venv\Scripts\python -m pip install -q --upgrade pip
.\.venv\Scripts\python -m pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python -m pip install -q -r repo\requirements.txt huggingface_hub
.\.venv\Scripts\python -c "import torch; print('Audio8 ready. CUDA:', torch.cuda.is_available())"
