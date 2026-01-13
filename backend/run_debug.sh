#!/bin/bash
# Script para rodar o debugger com conda ativado no WSL
# Use este script no terminal WSL, depois conecte o debugger do VS Code

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null || source /opt/conda/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente
conda activate open-webui

# Navega para o diretório do backend
cd /mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Exporta o PYTHONPATH
export PYTHONPATH=/mnt/c/Users/daniel.meneses_visag/Desktop/owui/open-webui-assync-loader/open-webui/backend

# Executa o uvicorn com debugpy aguardando conexão do debugger
echo "🚀 Iniciando servidor com debugpy na porta 5678..."
echo "📌 Aguardando conexão do debugger do VS Code..."
echo "💡 Depois que aparecer 'Waiting for client...', pressione F5 no VS Code e selecione 'Python: FastAPI (Backend) - WSL (Attach)'"
echo ""

python -m debugpy --listen 0.0.0.0:5678 --wait-for-client -m uvicorn open_webui.main:app --host 0.0.0.0 --port 8080 --reload



