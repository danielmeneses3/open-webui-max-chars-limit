---
name: Middleware Optimization Plan
overview: Plano para mitigar o bloqueio do event loop causado por operações síncronas de banco de dados no middleware do Open WebUI durante processamento de chat.
todos:
  - id: config-env
    content: Criar/editar .env com THREAD_POOL_SIZE=200 e DATABASE_POOL_SIZE=30
    status: pending
  - id: helper-func
    content: Criar função helper run_db_operation() no middleware.py
    status: pending
  - id: middleware-async
    content: Converter ~15 chamadas síncronas de DB no middleware.py para usar asyncio.to_thread
    status: pending
  - id: socket-async
    content: Converter ~8 chamadas síncronas de DB no socket/main.py para usar asyncio.to_thread
    status: pending
  - id: test-load
    content: Testar com carga real (múltiplos usuários + arquivos grandes)
    status: pending
---

# Plano de Otimização do Middleware Open WebUI

## 1. Como Funciona o Middleware

O middleware em [`backend/open_webui/utils/middleware.py`](backend/open_webui/utils/middleware.py) é o componente central que processa todas as requisições de chat. Ele intercepta, processa e responde às mensagens dos usuários.

### Fluxo de Processamento de Chat

```mermaid
sequenceDiagram
    participant User
    participant FastAPI as FastAPI EventLoop
    participant Middleware
    participant DB as SQLAlchemy Sync
    participant LLM as Modelo LLM

    User->>FastAPI: POST /chat/completions
    FastAPI->>Middleware: process_chat_payload()
    Middleware->>DB: Chats.get_chat_by_id() [BLOQUEIA]
    DB-->>Middleware: chat data
    Middleware->>LLM: generate_chat_completion()
    
    loop Para cada chunk de streaming
        LLM-->>Middleware: chunk
        Middleware->>User: SSE chunk
        Note over Middleware,DB: Se ENABLE_REALTIME_CHAT_SAVE=True
        Middleware->>DB: Chats.upsert_message() [BLOQUEIA]
    end
    
    Middleware->>DB: Chats.get_chat_title_by_id() [BLOQUEIA]
    Middleware->>DB: Users.is_user_active() [BLOQUEIA]
    Middleware->>DB: Chats.upsert_message() [BLOQUEIA]
    Middleware-->>User: Response complete
```

### Funções Principais do Middleware

- `process_chat_payload()` (linha 1102): Prepara o payload antes de enviar ao modelo
- `process_chat_response()` (linha 1581): Processa a resposta do modelo
- `chat_completion_tools_handler()` (linha 287): Processa chamadas de ferramentas
- `chat_completion_files_handler()` (linha 933): Processa arquivos anexados

---

## 2. Causa Raiz do Problema

### Problema Principal: Operações Síncronas Bloqueando o Event Loop

O FastAPI usa um **event loop assíncrono** (asyncio). Quando uma operação **síncrona** é executada dentro de uma função `async`, ela **bloqueia todo o event loop**, impedindo que outras requisições sejam processadas.

### Chamadas Síncronas Identificadas no Middleware

| Linha | Função | Frequência de Chamada |

|-------|--------|----------------------|

| 768 | `Chats.get_chat_by_id_and_user_id()` | Início de cada chat |

| 1589 | `Chats.get_messages_map_by_chat_id()` | Processamento de resposta |

| 1679, 1849, 1865, 1899, 2430, 2506, 2739, 3195, 3233 | `Chats.upsert_message_to_chat_by_id_and_message_id()` | Durante e após streaming |

| 1740, 1754 | `Chats.update_chat_title_by_id()` | Após geração de título |

| 1792 | `Chats.update_chat_tags_by_id()` | Após geração de tags |

| 1885, 3186 | `Chats.get_chat_title_by_id()` | Final da resposta |

| 1909, 3204 | `Users.is_user_active()` | Verificação de webhook |

| 1910, 3205 | `Users.get_user_webhook_url_by_id()` | Envio de webhook |

### Impacto no Sistema

```mermaid
flowchart TD
    subgraph problema [Cenario Problematico]
        A[Usuario A: Upload arquivo 3MB] --> B[Thread Pool ocupado]
        B --> C[Pipe processando arquivo]
        C --> D[Modelo gerando resposta]
        D --> E[Middleware salva no DB - SINCRONO]
        E --> F[Event Loop BLOQUEADO]
    end
    
    subgraph impacto [Impacto em Outros Usuarios]
        G[Usuario B: Criar novo chat] --> F
        H[Usuario C: Abrir configuracoes] --> F
        I[Usuario D: Heartbeat WebSocket] --> F
        F --> J[TODAS requisicoes TRAVADAS]
    end
```

### Por que o problema é mais grave com arquivos grandes?

1. **Processamento demorado**: Arquivos de 3MB com 17k linhas levam mais tempo
2. **Respostas longas**: Análise de dados gera respostas com muitos chunks
3. **Mais operações de DB**: Cada chunk pode disparar salvamento no banco
4. **Pool de threads saturado**: O padrão do AnyIO é apenas 40 threads

---

## 3. Plano de Mitigação

### Fase 1: Configuração Imediata (Sem código)

Criar/editar arquivo `.env` com:

```env
# Aumentar pool de threads do AnyIO (padrão: 40)
THREAD_POOL_SIZE=200

# Pool de conexões do banco de dados (se PostgreSQL)
DATABASE_POOL_SIZE=30
DATABASE_POOL_MAX_OVERFLOW=50
DATABASE_POOL_TIMEOUT=60

# Desabilitar salvamento em tempo real (já é False por padrão)
ENABLE_REALTIME_CHAT_SAVE=false
```

### Fase 2: Otimização do Middleware (Código)

Converter as operações síncronas críticas para usar `asyncio.to_thread()`, priorizando as que são chamadas com mais frequência.

#### 2.1 Criar helper para operações de DB

Adicionar no início de [`middleware.py`](backend/open_webui/utils/middleware.py):

```python
import asyncio
from functools import partial

async def run_db_operation(func, *args, **kwargs):
    """Execute database operation in thread pool to avoid blocking event loop."""
    return await asyncio.to_thread(partial(func, *args, **kwargs))
```

#### 2.2 Modificar chamadas críticas

Substituir chamadas síncronas por versões async. Exemplo:

```python
# ANTES (bloqueia event loop)
title = Chats.get_chat_title_by_id(metadata["chat_id"])

# DEPOIS (não bloqueia)
title = await run_db_operation(Chats.get_chat_title_by_id, metadata["chat_id"])
```

#### 2.3 Chamadas prioritárias para converter (por impacto)

1. `Chats.upsert_message_to_chat_by_id_and_message_id` - chamada muitas vezes
2. `Chats.get_chat_title_by_id` - chamada ao final de cada resposta
3. `Users.is_user_active` e `Users.get_user_webhook_url_by_id` - verificação de webhook
4. `Chats.get_chat_by_id_and_user_id` - início de cada chat
5. `Chats.update_chat_title_by_id` e `Chats.update_chat_tags_by_id` - geração de metadados

### Fase 3: Otimização do Socket (Código)

O WebSocket também tem chamadas síncronas em [`socket/main.py`](backend/open_webui/socket/main.py):

```python
# Linha 309 - connect handler
user = Users.get_user_by_id(data["id"])

# Linha 358 - heartbeat (chamado a cada X segundos por CADA usuário!)
Users.update_last_active_by_id(user["id"])
```

O **heartbeat** é especialmente problemático porque é chamado frequentemente por todos os usuários conectados.

### Fase 4: Batch de Operações (Opcional, mais complexo)

Para operações muito frequentes como `upsert_message`, implementar um sistema de batching:

```python
class DBBatcher:
    def __init__(self, flush_interval=0.5):
        self.queue = asyncio.Queue()
        self.flush_interval = flush_interval
        
    async def add(self, operation, *args, **kwargs):
        await self.queue.put((operation, args, kwargs))
        
    async def flush_worker(self):
        while True:
            batch = []
            # Coletar operações por X segundos
            await asyncio.sleep(self.flush_interval)
            while not self.queue.empty():
                batch.append(await self.queue.get())
            
            if batch:
                # Executar todas em uma única thread
                await asyncio.to_thread(self._execute_batch, batch)
```

---

## 4. Arquivos a Modificar

| Arquivo | Modificações |

|---------|--------------|

| `.env` | Adicionar variáveis de configuração |

| [`backend/open_webui/utils/middleware.py`](backend/open_webui/utils/middleware.py) | Converter ~15 chamadas de DB para async |

| [`backend/open_webui/socket/main.py`](backend/open_webui/socket/main.py) | Converter ~8 chamadas de DB para async |

---

## 5. Riscos e Considerações

- **Overhead de threads**: Usar `asyncio.to_thread` para operações muito rápidas pode adicionar overhead (mas é menor que bloquear o event loop)
- **Transações**: Operações que dependem de transações precisam ser tratadas com cuidado
- **Testes**: Necessário testar com carga real após as mudanças

---

## 6. Métricas de Sucesso

- Tempo de resposta para operações simples (criar chat, abrir config) deve permanecer baixo durante processamento de arquivos grandes
- Não deve haver "travamento" perceptível da interface
- Logs não devem mostrar timeouts de conexão ao banco