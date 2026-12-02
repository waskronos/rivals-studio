@echo off
cd /d "%~dp0"
where node >nul 2>nul || (echo Install Node.js LTS from https://nodejs.org/ & pause & exit /b 1)
if not exist node_modules\electron\package.json call npm install
if errorlevel 1 (pause & exit /b 1)
call npm start
if errorlevel 1 pause
