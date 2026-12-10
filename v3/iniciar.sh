#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Primeira vez: criando ambiente Python e instalando bibliotecas..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
echo "Abrindo o app em http://localhost:8765 (Ctrl+C para parar)"
.venv/bin/python app/servidor.py
