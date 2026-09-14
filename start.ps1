$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if(!$env:DATABASE_URL){& "$PSScriptRoot\db.ps1"}
if(!$env:OLLAMA -and (Test-Path 'D:\Ollama') -and !(Get-NetTCPConnection -State Listen -LocalPort 11439 -ErrorAction SilentlyContinue)){
 $env:OLLAMA_HOST='127.0.0.1:11439'
 $env:OLLAMA_MODELS='D:\Ollama'
 $env:OLLAMA_NO_CLOUD='1'
 $env:OLLAMA_NOPRUNE='1'
 Start-Process ollama -ArgumentList serve -WindowStyle Hidden
}
& .venv/Scripts/python.exe core.py
if($LASTEXITCODE -ne 0){throw 'Database unavailable'}
& .venv/Scripts/python.exe -m uvicorn server:api --host 127.0.0.1 --port 18711 --no-access-log
