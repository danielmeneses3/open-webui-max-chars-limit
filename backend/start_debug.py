#!/usr/bin/env python3
"""
Script para iniciar o servidor com debugpy.
Este script será executado via WSL.
"""

import os
import sys

# Configura variáveis de ambiente
os.environ.setdefault("CORS_ALLOW_ORIGIN", "http://localhost:5173;http://localhost:8080")
os.environ.setdefault("PORT", "8080")

# Adiciona o diretório backend ao PYTHONPATH
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "open_webui.main:app",
        host="0.0.0.0",
        port=8080,
        reload=True,
        forwarded_allow_ips="*"
    )



