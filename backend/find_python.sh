#!/bin/bash
# Script para encontrar o Python do conda no WSL
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh 2>/dev/null
conda activate open-webui
which python



