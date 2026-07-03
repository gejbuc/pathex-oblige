@echo off
echo Starting 2026 World Cup Path Explorer...

start "Backend" cmd /k "cd /d %~dp0app\backend && npm run start"

timeout /t 2 /nobreak >nul

start "Frontend" cmd /k "cd /d %~dp0app\frontend && npm run dev"

timeout /t 4 /nobreak >nul

start http://localhost:3000
