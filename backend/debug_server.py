#!/usr/bin/env python3
"""
Script para rodar o servidor Open WebUI com debugpy no WSL.
Execute este script no terminal WSL com: python debug_server.py
Depois conecte o debugger do VS Code usando a configuração "Open WebUI Backend"
"""

import os
import sys

# Configura as variáveis de ambiente
os.environ.setdefault("CORS_ALLOW_ORIGIN", "http://localhost:5173;http://localhost:8080")
os.environ.setdefault("PORT", "8080")

# Adiciona o diretório backend ao PYTHONPATH se não estiver
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Importa e roda o uvicorn com debugpy
if __name__ == "__main__":
    try:
        import debugpy
        import uvicorn
        
        # Configura o debugpy para escutar na porta 5678
        debugpy.listen(("0.0.0.0", 5678))
        print("=" * 60)
        print("🔍 Debugpy escutando na porta 5678...")
        print("💡 Agora pressione F5 no VS Code e selecione 'Open WebUI Backend'")
        print("⏳ Aguardando conexão do debugger...")
        print("=" * 60)
        
        # Aguarda a conexão do debugger antes de iniciar (comentado para iniciar imediatamente)
        # debugpy.wait_for_client()
        # print("✅ Debugger conectado! Iniciando servidor...")
        print("✅ Iniciando servidor... (debugger pode conectar a qualquer momento)")
        
        # Roda o uvicorn
        uvicorn.run(
            "open_webui.main:app",
            host="0.0.0.0",
            port=8080,
            reload=True,
            forwarded_allow_ips="*"
        )
    except ImportError as e:
        print(f"❌ Erro ao importar módulos: {e}")
        print("💡 Certifique-se de que debugpy está instalado: pip install debugpy")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Erro ao iniciar servidor: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

