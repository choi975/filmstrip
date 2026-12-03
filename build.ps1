$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -m venv .venv
}

& ".venv\Scripts\python.exe" -m pip install `
    --disable-pip-version-check `
    --index-url https://pypi.org/simple `
    -r requirements.txt

& ".venv\Scripts\python.exe" -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name Filmstrip `
    --icon "assets\filmstrip.ico" `
    --add-data "assets\filmstrip.ico;assets" `
    --version-file "assets\version_info.txt" `
    main.py

$hash = (Get-FileHash "dist\Filmstrip.exe" -Algorithm SHA256).Hash.ToLower()
"$hash *Filmstrip.exe" | Set-Content -Encoding ascii "dist\Filmstrip.exe.sha256"

Write-Host ""
Write-Host "Built: dist\Filmstrip.exe"
Write-Host "SHA256: $hash"
