@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
    echo Primeira vez: criando ambiente Python e instalando bibliotecas. Pode levar alguns minutos...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\python -m pip install -r requirements.txt
)
echo Abrindo o app em http://localhost:8765  (feche esta janela para parar)
.venv\Scripts\python app\servidor.py
pause
