#!/bin/bash
# Script para instalar debugpy no ambiente conda

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null || source /opt/conda/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente
conda activate open-webui

# Instala o debugpy
echo "📦 Instalando debugpy no ambiente open-webui..."
pip install debugpy

echo "✅ debugpy instalado com sucesso!"
echo "💡 Agora você pode usar o script run_debug.sh para iniciar o servidor com debugger"



