#!/bin/bash
# Script para iniciar o debugger no WSL via VS Code

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null || source /opt/conda/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente
conda activate open-webui

# Navega para o diretório
cd /mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Exporta variáveis
export PYTHONPATH=/mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend
export CORS_ALLOW_ORIGIN="http://localhost:5173;http://localhost:8080"
export PORT=8080

# Executa o debug_server.py
exec python debug_server.py
