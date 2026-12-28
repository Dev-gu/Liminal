@echo off
title Liminal
cd /d "%~dp0"
where node >nul 2>nul || (echo Liminal needs Node.js. Get it from nodejs.org, then run this again. & pause & exit /b)
node server.mjs --open
if errorlevel 1 pause
