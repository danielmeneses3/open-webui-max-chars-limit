#!/bin/bash
# Script wrapper para rodar o debug_server.py no WSL com conda

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null || source /opt/conda/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente open-webui
conda activate open-webui

# Navega para o diretório do backend
cd /mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Exporta o PYTHONPATH
export PYTHONPATH=/mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Executa o debug_server.py
exec python debug_server.py



