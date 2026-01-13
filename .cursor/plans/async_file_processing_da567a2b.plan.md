---
name: Async File Processing
overview: Converter o sistema de processamento de arquivos para assíncrono, resolvendo os problemas de travamento e reinicialização do serviço quando múltiplos arquivos grandes são processados simultaneamente.
todos:
  - id: phase1-loader-aload
    content: Adicionar método aload() assíncrono à classe Loader em main.py
    status: completed
  - id: phase1-tika-async
    content: Converter TikaLoader para usar aiohttp com método aload()
    status: completed
  - id: phase1-docling-async
    content: Converter DoclingLoader para usar aiohttp com método aload()
    status: completed
  - id: phase1-marker-async
    content: Converter DatalabMarkerLoader para usar aiohttp com método aload()
    status: completed
  - id: phase1-mineru-async
    content: Converter MinerULoader para usar aiohttp com método aload()
    status: completed
  - id: phase2-save-docs-async
    content: Converter save_docs_to_vector_db para async em retrieval.py
    status: completed
  - id: phase2-process-file-async
    content: Converter process_file para async em retrieval.py
    status: completed
  - id: phase3-semaphore
    content: Adicionar semáforo de concorrência para limitar processamentos simultâneos
    status: completed
  - id: phase4-upload-handler
    content: Atualizar process_uploaded_file em files.py para usar versões async
    status: completed
  - id: deps-check
    content: Verificar e adicionar dependências aiohttp e aiofiles
    status: completed
---

# Plano: Processamento Assíncrono de Arquivos no Open WebUI

## Diagnóstico do Problema

### Fluxo Atual (Síncrono/Bloqueante)

```mermaid
sequenceDiagram
    participant User
    participant FilesRouter as files.py
    participant RetrievalRouter as retrieval.py
    participant Loader as main.py
    participant ExternalAPIs as APIs Externas

    User->>FilesRouter: POST /files/ (upload)
    FilesRouter->>FilesRouter: Storage.upload_file()
    FilesRouter->>RetrievalRouter: process_file() [SYNC - bloqueia thread]
    RetrievalRouter->>Loader: Loader.load() [SYNC]
    Loader->>Loader: Leitura arquivo disco [I/O bloqueante]
    Loader->>ExternalAPIs: requests.post() [HTTP síncrono]
    ExternalAPIs-->>Loader: Resposta
    Loader-->>RetrievalRouter: Documents
    RetrievalRouter->>RetrievalRouter: save_docs_to_vector_db [SYNC]
    Note over RetrievalRouter: asyncio.run() dentro de sync!
    RetrievalRouter-->>FilesRouter: Resultado
    FilesRouter-->>User: Resposta
```

### Gargalos Identificados

1. **`process_file`** ([retrieval.py:1446](backend/open_webui/routers/retrieval.py)): Função síncrona que bloqueia a thread
2. **`Loader.load`** ([main.py:193](backend/open_webui/retrieval/loaders/main.py)): Operações de I/O bloqueantes
3. **Loaders customizados** (TikaLoader, DoclingLoader, DatalabMarkerLoader, MinerULoader): Usam `requests` síncrono para chamadas HTTP
4. **`save_docs_to_vector_db`** ([retrieval.py:1233](backend/open_webui/routers/retrieval.py)): Usa `asyncio.run()` dentro de contexto síncrono
5. **Sem limite de concorrência**: Múltiplos uploads simultâneos saturam recursos

---

## Solução Proposta

### Arquivos a Modificar

- [backend/open_webui/retrieval/loaders/main.py](backend/open_webui/retrieval/loaders/main.py) - Loader principal
- [backend/open_webui/routers/retrieval.py](backend/open_webui/routers/retrieval.py) - `process_file` e `save_docs_to_vector_db`
- [backend/open_webui/routers/files.py](backend/open_webui/routers/files.py) - `process_uploaded_file`

---

## Fase 1: Criar Versão Assíncrona do Loader

### 1.1 Adicionar método `aload()` à classe `Loader`

```python
# main.py - novo método assíncrono
async def aload(
    self, filename: str, file_content_type: str, file_path: str
) -> list[Document]:
    loader = self._get_loader(filename, file_content_type, file_path)
    
    # Verificar se o loader tem método assíncrono
    if hasattr(loader, 'aload'):
        docs = await loader.aload()
    else:
        # Executar loaders síncronos em thread separada
        docs = await asyncio.to_thread(loader.load)
    
    return [
        Document(
            page_content=ftfy.fix_text(doc.page_content), 
            metadata=doc.metadata
        )
        for doc in docs
    ]
```

### 1.2 Converter loaders customizados para assíncronos

Adicionar métodos `aload()` usando `aiohttp` nos seguintes loaders:

- `TikaLoader` (main.py:93)
- `DoclingLoader` (main.py:134)
- `DatalabMarkerLoader` (datalab_marker.py)
- `MinerULoader` (mineru.py)

Exemplo para TikaLoader:

```python
async def aload(self) -> list[Document]:
    async with aiofiles.open(self.file_path, "rb") as f:
        data = await f.read()

    headers = {"Content-Type": self.mime_type} if self.mime_type else {}
    if self.extract_images:
        headers["X-Tika-PDFextractInlineImages"] = "true"

    endpoint = f"{self.url.rstrip('/')}/tika/text"

    async with aiohttp.ClientSession() as session:
        async with session.put(endpoint, data=data, headers=headers) as r:
            if r.ok:
                raw_metadata = await r.json()
                text = raw_metadata.get("X-TIKA:content", "").strip()
                return [Document(page_content=text, metadata=headers)]
            else:
                raise Exception(f"Error calling Tika: {r.reason}")
```

---

## Fase 2: Converter Funções de Processamento para Async

### 2.1 Converter `save_docs_to_vector_db` para async

```python
# retrieval.py - converter para async
async def save_docs_to_vector_db(
    request: Request,
    docs,
    collection_name,
    ...
) -> bool:
    # ... código existente ...
    
    # Substituir asyncio.run() por await direto
    embeddings = await embedding_function(
        list(map(lambda x: x.replace("\n", " "), texts)),
        prefix=RAG_EMBEDDING_CONTENT_PREFIX,
        user=user,
    )
    
    # Executar inserção no vector DB em thread se necessário
    await asyncio.to_thread(
        VECTOR_DB_CLIENT.insert,
        collection_name=collection_name,
        items=items,
    )
    return True
```

### 2.2 Converter `process_file` para async

```python
# retrieval.py
@router.post("/process/file")
async def process_file(
    request: Request,
    form_data: ProcessFileForm,
    user=Depends(get_verified_user),
):
    # ... código existente ...
    
    loader = Loader(engine=..., **kwargs)
    docs = await loader.aload(file.filename, file.meta.get("content_type"), file_path)
    
    # ... processamento ...
    
    result = await save_docs_to_vector_db(request, docs=docs, ...)
```

---

## Fase 3: Adicionar Controle de Concorrência

### 3.1 Criar semáforo global para limitar processamentos simultâneos

```python
# retrieval.py ou config
import asyncio

# Limite de arquivos processados simultaneamente
FILE_PROCESSING_SEMAPHORE = asyncio.Semaphore(3)

async def process_file(...):
    async with FILE_PROCESSING_SEMAPHORE:
        # ... processamento ...
```

---

## Fase 4: Atualizar Fluxo de Upload

### 4.1 Atualizar `process_uploaded_file` em files.py

```python
# files.py
async def process_uploaded_file_async(request, file, file_path, file_item, file_metadata, user):
    try:
        # ... verificações ...
        await process_file(request, ProcessFileForm(file_id=file_item.id), user=user)
    except Exception as e:
        log.error(f"Error processing file: {file_item.id}")
        Files.update_file_data_by_id(file_item.id, {"status": "failed", "error": str(e)})

# No upload_file_handler
if process:
    if background_tasks and process_in_background:
        background_tasks.add_task(
            asyncio.create_task,
            process_uploaded_file_async(request, file, file_path, file_item, file_metadata, user)
        )
```

---

## Dependências Necessárias

Verificar/adicionar no requirements:

- `aiohttp` - para requisições HTTP assíncronas
- `aiofiles` - para leitura de arquivos assíncrona

---

## Benefícios Esperados

- Processamento não bloqueante do event loop
- Múltiplos arquivos processados em paralelo sem saturar threads
- Limite de concorrência previne sobrecarga de memória
- APIs externas chamadas de forma assíncrona
- Menor consumo de recursos por request