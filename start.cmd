@echo off
setlocal
cd /d "%~dp0"
docker compose version >nul 2>&1 || goto :missing
docker info >nul 2>&1 || goto :missing
if not exist .env (
  powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $rng=[Security.Cryptography.RandomNumberGenerator]::Create(); function NewSecret { $bytes=New-Object byte[] 48; $rng.GetBytes($bytes); [BitConverter]::ToString($bytes).Replace('-','') }; @('POSTGRES_PASSWORD='+(NewSecret); 'APP_DB_PASSWORD='+(NewSecret); 'JWT_SECRET='+(NewSecret)) | Out-File -NoClobber -Encoding ascii .env" || goto :failed
)
docker compose up -d --build --wait --wait-timeout 180 || goto :failed
if not defined WEB_PORT set "WEB_PORT=8080"
echo http://127.0.0.1:%WEB_PORT%/
start "" "http://127.0.0.1:%WEB_PORT%/"
exit /b 0
:missing
echo Start Docker Desktop with Compose v2 and try again.
:failed
pause
exit /b 1
