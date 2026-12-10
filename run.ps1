$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Preparation de l'environnement Python local..."
    & py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python 3 est requis pour creer l'environnement." }
}

if (-not (Test-Path -LiteralPath ".env")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    Write-Host "Fichier .env cree. Les parametres Proxmox et la plage IP restent a renseigner avant tout deploiement."
}

Write-Host "Installation des dependances Python..."
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "L'installation des dependances a echoue." }

Write-Host "Console PaaS : http://127.0.0.1:5000"
Write-Host "Arreter le serveur avec Ctrl+C."
& $python app.py
