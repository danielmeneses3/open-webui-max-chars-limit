---
name: Apply Async Optimizations
overview: Aplicar melhorias de alta e média prioridade do patch async-uploads e do nosso diagnóstico para resolver problemas de bloqueio do event loop e lentidão durante processamento de arquivos.
todos:
  - id: chromadb-locks
    content: Adicionar RLock em todas as operações do ChromaClient
    status: completed
  - id: none-protection
    content: Adicionar proteções contra None em file.meta e file.data no retrieval.py
    status: completed
  - id: refactor-save-docs
    content: Refatorar save_docs_to_vector_db seguindo padrão sync + wrapper async
    status: completed
  - id: convert-knowledge
    content: Converter 7 funções em knowledge.py para async com run_in_threadpool
    status: completed
  - id: convert-chats
    content: Converter funções de listagem/busca em chats.py para async
    status: completed
  - id: verify-linter
    content: Verificar erros de linter e corrigir
    status: in_progress
---

# Plano de Aplicação de Otimizações Async

## Contexto

Aplicaremos melhorias do patch `async-uploads.patch` combinadas com nossas análises para resolver o bloqueio do event loop que causa lentidão em toda a aplicação durante processamento de arquivos.

---

## Melhorias a Implementar

### 1. ChromaDB - Thread Safety (ALTA PRIORIDADE)

**Arquivo**: [`backend/open_webui/retrieval/vector/dbs/chroma.py`](backend/open_webui/retrieval/vector/dbs/chroma.py)

**Problema**: ChromaDB não tem proteção contra race conditions quando múltiplas threads acessam simultaneamente.

**Solução**: Adicionar `RLock` em todas as operações do ChromaClient:

```python
from threading import RLock

class ChromaClient(VectorDBBase):
    def __init__(self):
        # ... código existente ...
        self._lock = RLock()
    
    def has_collection(self, collection_name: str) -> bool:
        with self._lock:
            collection_names = self.client.list_collections()
        return collection_name in collection_names
```

Operações a proteger:

- `has_collection`
- `delete_collection`
- `search`
- `query`
- `get`
- `insert`
- `upsert`
- `delete`
- `reset`

---

### 2. Proteção contra None em retrieval.py (ALTA PRIORIDADE)

**Arquivo**: [`backend/open_webui/routers/retrieval.py`](backend/open_webui/routers/retrieval.py)

**Problema**: `file.meta` e `file.data` podem ser `None`, causando crashes.

**Solução**: Adicionar proteções em todas as referências:

```python
# ANTES
**file.meta

# DEPOIS
**(file.meta or {})
```

Locais a corrigir (aproximadamente 10-15 ocorrências):

- Função `process_file` (múltiplas linhas)
- Função `process_files_batch`
- Outras referências a `file.meta` e `file.data`

---

### 3. Knowledge.py - Conversão para Async (ALTA PRIORIDADE)

**Arquivo**: [`backend/open_webui/routers/knowledge.py`](backend/open_webui/routers/knowledge.py)

**Problema**: Operações de DB síncronas bloqueiam event loop durante gerenciamento de knowledge bases.

**Conversões necessárias** (baseado no patch):

| Função | Operações a converter |

|--------|----------------------|

| `update_knowledge_by_id` | `Knowledges.get_knowledge_by_id`, `Knowledges.update_knowledge_by_id`, `Knowledges.get_file_metadatas_by_id` |

| `reindex_knowledge_files` | `Files.get_files_by_ids`, `VECTOR_DB_CLIENT.has_collection`, `VECTOR_DB_CLIENT.delete_collection`, `process_file` |

| `add_file_to_knowledge_by_id` | `Knowledges.get_knowledge_by_id`, `Files.get_file_by_id`, `process_file`, `Knowledges.update_knowledge_data_by_id`, `Files.get_file_metadatas_by_ids` |

| `update_file_from_knowledge_by_id` | Similar ao anterior + `VECTOR_DB_CLIENT.delete` |

| `remove_file_from_knowledge_by_id` | Similar + `Files.delete_file_by_id` |

| `reset_knowledge_by_id` | `Knowledges.get_knowledge_by_id`, `VECTOR_DB_CLIENT.delete_collection`, `Knowledges.update_knowledge_data_by_id` |

| `add_files_to_knowledge_batch` | `Knowledges.get_knowledge_by_id`, múltiplos `Files.get_file_by_id`, `process_files_batch`, `Knowledges.update_knowledge_data_by_id`, `Files.get_file_metadatas_by_ids` |

**Estratégia**: Converter para `async def` e envolver operações de DB com `await run_in_threadpool(...)`.

---

### 4. Chats.py - Conversão para Async (MÉDIA PRIORIDADE)

**Arquivo**: [`backend/open_webui/routers/chats.py`](backend/open_webui/routers/chats.py)

**Problema**: Operações de listagem/busca de chats bloqueiam event loop.

**Conversões necessárias** (baseado no patch):

| Função | Linha | Operações a converter |

|--------|-------|----------------------|

| `get_session_user_chat_list` | ~301 | `Chats.get_chat_title_id_list_by_user_id` |

| `search_user_chats` | ~350? | `Chats.get_chats_by_user_id_and_search_text`, `Tags.get_tag_by_name_and_user_id`, `Tags.delete_tag_by_name_and_user_id` |

| `get_archived_session_user_chat_list` | ~338 | `Chats.get_archived_chat_list_by_user_id` |

---

### 5. Refatorar save_docs_to_vector_db (MÉDIA PRIORIDADE)

**Arquivo**: [`backend/open_webui/routers/retrieval.py`](backend/open_webui/routers/retrieval.py)

**Situação atual**: Temos uma função async com lógica mista (algumas operações com `asyncio.to_thread`, outras síncronas).

**Mudança**: Seguir padrão do patch:

1. Renomear função atual para `_save_docs_to_vector_db_internal`
2. Criar wrapper `save_docs_to_vector_db` que usa `run_in_threadpool`
3. Simplifica a lógica e torna mais previsível

---

## Arquivos que NÃO vamos modificar (conforme solicitado)

- `audio.py` - relacionado a transcrição de áudio
- `images.py` - relacionado a geração de imagens
- `folders.py` - menos crítico para o problema
- `middleware.py` - trataremos em fase posterior separada

---

## Ordem de Execução

1. ChromaDB locks (independente, crítico para estabilidade)
2. Proteções `None` em retrieval.py (rápido, evita bugs)
3. Refatorar `save_docs_to_vector_db` (base para próximas mudanças)
4. Converter `knowledge.py` (usa save_docs_to_vector_db)
5. Converter `chats.py` (melhora UX de listagem)
6. Verificar linter e testar

---

## Arquivos a modificar

1. [`backend/open_webui/retrieval/vector/dbs/chroma.py`](backend/open_webui/retrieval/vector/dbs/chroma.py)
2. [`backend/open_webui/routers/retrieval.py`](backend/open_webui/routers/retrieval.py)
3. [`backend/open_webui/routers/knowledge.py`](backend/open_webui/routers/knowledge.py)
4. [`backend/open_webui/routers/chats.py`](backend/open_webui/routers/chats.py)

---

## Riscos

- Mudanças em `knowledge.py` são extensas (7 funções)
- Precisa importar `run_in_threadpool` onde não existe
- Testes necessários após mudanças

---

## Métricas de sucesso

- Não deve haver crashes por `NoneType` 
- Operações de knowledge base devem ser mais responsivas
- Listagem de chats não deve bloquear durante processamento
- ChromaDB não deve ter race conditions (verificar logs)