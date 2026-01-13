#!/bin/bash
# Script para lançar o debugger no WSL

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null || source /opt/conda/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente
conda activate open-webui

# Navega para o diretório
cd /mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Exporta o PYTHONPATH
export PYTHONPATH=/mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Executa o uvicorn com debugpy
exec python -m debugpy --listen 0.0.0.0:5678 --wait-for-client -m uvicorn open_webui.main:app --host 0.0.0.0 --port 8080 --reload



