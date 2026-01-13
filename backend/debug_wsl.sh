#!/bin/bash
# Script para ativar o conda e rodar o debugger no WSL

# Ativa o conda
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null

# Ativa o ambiente
conda activate open-webui

# Executa o comando passado como argumento
exec "$@"



