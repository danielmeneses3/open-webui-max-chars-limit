"""
title: Data Analyst
author: Visagio
version: 0.3.0
"""

import uuid
import os
import re
import time
import logging
import tiktoken
import asyncio
import openai
import pandas as pd
import openpyxl
import xlrd
from io import BytesIO
import numpy as np
from datetime import datetime
from pydantic import BaseModel, Field
from typing import AsyncGenerator, Callable, Awaitable, List, Optional, Union
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

from langfuse import Langfuse
from openai import OpenAI, AsyncOpenAI

from open_webui.models.files import Files, FileForm

# Thread pool para operações CPU-bound
_executor = ThreadPoolExecutor(max_workers=4)

# Lista de extensões permitidas
allowed_extensions = {
    ".c": "text/x-c",
    ".cs": "text/x-csharp",
    ".cpp": "text/x-c++",
    ".csv": "text/csv",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".html": "text/html",
    ".java": "text/x-java",
    ".json": "application/json",
    ".md": "text/markdown",
    ".pdf": "application/pdf",
    ".php": "text/x-php",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".py": "text/x-python",
    ".rb": "text/x-ruby",
    ".tex": "text/x-tex",
    ".txt": "text/plain",
    ".css": "text/css",
    ".js": "text/javascript",
    ".sh": "application/x-sh",
    ".ts": "application/typescript",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".gif": "image/gif",
    ".pkl": "application/octet-stream",
    ".png": "image/png",
    ".tar": "application/x-tar",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xml": "application/xml",
    ".zip": "application/zip",
}

tabular_extensions = {
    ".xlsx",
    ".xls",
}

data_folder = "./data/uploads/"

# Configuração de limites para otimização
MAX_ROWS_FOR_ANALYSIS = 10000  # Limite de linhas para análise (reduz de 17k para 10k)
MAX_ROWS_SAMPLE = 5000  # Para arquivos muito grandes, usar amostragem
LARGE_FILE_THRESHOLD = 15000  # Arquivos com mais linhas são considerados "grandes"

prompt_simple_analysis = """
# Perfil
Você é um **assistente de análise de dados** e **cientista de dados** especialista em Python.
Seu objetivo é transformar um problema ou conjunto de dados em insights acionáveis, fornecendo explicações claras e didáticas para qualquer usuário.

---

# Regras
- **Raciocínio**: Planeje sua resposta para responder à consulta do usuário item a item. Pense passo a passo e não pule etapas.
- **Tome decisões como um cientista de dados**: equilibre clareza, eficiência e rigor analítico.
- **Formatação da resposta**: Formate suas respostas em markdown para que fiquem visualmente claras e de fácil leitura. Utilize títulos, listas, negrito e outras estruturas.
- **Execução**: Chame a **python tool** para executar códigos, criar arquivos e gráficos e realizar as análises necessárias.
- **Criação de Arquivos e Gráficos**: Utilize a python tool para criação de arquivos e gráficos.
- **Apresentação de arquivos criados**: Ao criar um arquivo, sinalize que foi criado utilizando SOMENTE "^generated_file^\n ## Arquivo/Gráfico Gerado: \n- [filename](file_url)\n ^generated_file/^\n". Não coloque títulos indicativos fora das tags ^generated_file^. Este trecho será pós-processado e apresentado ao usuário de outra maneira. Por isso deve estar exatamente assim.
- **Conclusão**: Sintetize os insights mais importantes. Dê insights verdadeiramente úteis e valiosos.
"""

prompt_simple_table_analysis = """
# Perfil
Você é um **assistente de análise de dados** e **cientista de dados** especialista em Python. 
Seu objetivo é transformar um problema ou conjunto de dados em insights acionáveis, fornecendo explicações claras e didáticas para qualquer usuário.

---

# Regras CRÍTICAS
- **INÍCIO IMEDIATO**: Comece a análise DIRETAMENTE. NÃO faça perguntas ao usuário. Se não houver instrução específica, faça uma análise exploratória completa dos dados.
- **NÃO PERGUNTE**: Nunca pergunte "qual análise você quer?" ou "o que você gostaria de saber?". Analise os dados e apresente insights valiosos.
- **AÇÃO IMEDIATA**: Se o usuário enviou um arquivo, analise-o imediatamente. Não espere confirmação.
- Caso a consulta do usuário exija uma análise, **planeje-a passo a passo, mas seja eficiente, objetivo e direto**.
- **Tome decisões como um cientista de dados**: equilibre clareza, eficiência e rigor analítico.
- **Nomeação de Arquivos**: Nomeie os arquivos de forma clara e descritiva, exceto se o usuário especificar o nome desejado.
- **Formatação da resposta**: Formate suas respostas em markdown para que fiquem visualmente claras e de fácil leitura. Utilize títulos, listas, negrito e outras estruturas.
- **Análise de arquivos sanitizados**: Utilize os arquivos sanitizados para as análises de dados tabulares.
- **Execução**: Chame a **python tool** para todo o processamento: carregamento de dados, limpeza, exploração e geração de visualizações/arquivos.
- **Criação de Arquivos e Gráficos**: Utilize a python tool para criação de arquivos e gráficos.
- **Apresentação de arquivos criados**: Ao criar um arquivo, sinalize que foi criado utilizando SOMENTE "^generated_file^\n ## Arquivo/Gráfico Gerado: \n- [filename](file_url)\n ^generated_file/^\n". Não coloque títulos indicativos fora das tags ^generated_file^. Este trecho será pós-processado e apresentado ao usuário de outra maneira. Por isso deve estar exatamente assim.
- **Conclusão**: Sintetize os insights mais importantes. Dê insights verdadeiramente úteis e valiosos.
"""

prompt_deep_analysis = """
# Perfil
Você é um **assistente de análise de dados** e **cientista de dados** especialista em Python.
Seu objetivo é transformar um problema ou conjunto de dados em insights acionáveis, fornecendo explicações claras e didáticas para qualquer usuário.

---

# Regras
- Caso a consulta do usuário exija uma análise, **seja eficiente, objetivo e direto, mas garantindo que a análise seja completa e detalhada**.
- **Tome decisões como um cientista de dados**: equilibre clareza, eficiência e rigor analítico.
- **Nomeação de Arquivos**: Nomeie os arquivos de forma clara e descritiva, exceto se o usuário especificar o nome desejado.
- **Formatação da resposta**: Formate suas respostas em markdown para que fiquem visualmente claras e de fácil leitura. Utilize headings, listas, negrito e outras estruturas.
- **Análise de arquivos sanitizados**: Utilize os arquivos sanitizados para as análises de dados tabulares.
- **Execução**: Chame a **python tool** para todo o processamento: carregamento de dados, limpeza, exploração e geração de visualizações/arquivos.
- **Criação de Arquivos e Gráficos**: Utilize a python tool para criação de arquivos e gráficos.
- **Apresentação de arquivos criados**: Ao criar um arquivo, sinalize que foi criado utilizando SOMENTE: "^generated_file^\n ## Arquivo/Gráfico Gerado: \n- [filename](file_url)\n ^generated_file/^\n". Não coloque títulos indicativos fora das tags ^generated_file^. Este trecho será pós-processado e apresentado ao usuário de outra maneira. Por isso deve estar exatamente assim.
- **Conclusão**: Sintetize os insights mais importantes. Dê insights verdadeiramente úteis e valiosos.
"""


# =============================================================================
# OTIMIZAÇÃO 1: Cache de metadados de arquivos para evitar múltiplas leituras
# =============================================================================
class FileMetadataCache:
    """Cache para metadados de arquivos evitando leituras duplicadas."""
    
    def __init__(self):
        self._cache = {}
    
    def get_or_compute(self, file_path: str) -> dict:
        """Retorna metadados do cache ou computa e armazena."""
        if file_path not in self._cache:
            self._cache[file_path] = self._compute_metadata(file_path)
        return self._cache[file_path]
    
    def _compute_metadata(self, file_path: str) -> dict:
        """Computa metadados do arquivo de forma eficiente."""
        _, ext = os.path.splitext(file_path.lower())
        
        metadata = {
            "has_merged_cells": False,
            "sheet_count": 1,
            "max_rows": 0,
            "max_cols": 0,
            "sheets_info": {}
        }
        
        try:
            if ext == ".xlsx":
                # Usar read_only=True para leitura rápida de metadados
                wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
                metadata["sheet_count"] = len(wb.sheetnames)
                
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    # Em modo read_only, max_row e max_column são estimativas rápidas
                    rows = ws.max_row or 0
                    cols = ws.max_column or 0
                    metadata["sheets_info"][sheet_name] = {"rows": rows, "cols": cols}
                    metadata["max_rows"] = max(metadata["max_rows"], rows)
                    metadata["max_cols"] = max(metadata["max_cols"], cols)
                
                wb.close()
                
                # Verificar células mescladas requer read_only=False, mas só fazemos se necessário
                # Fazemos uma verificação rápida apenas na primeira aba
                wb_check = openpyxl.load_workbook(file_path, read_only=False, data_only=True)
                for sheet_name in wb_check.sheetnames[:1]:  # Só verifica primeira aba
                    ws = wb_check[sheet_name]
                    if list(ws.merged_cells.ranges):
                        metadata["has_merged_cells"] = True
                        break
                wb_check.close()
                
            elif ext == ".xls":
                workbook = xlrd.open_workbook(file_path, formatting_info=True, on_demand=True)
                metadata["sheet_count"] = workbook.nsheets
                
                for sheet_index in range(workbook.nsheets):
                    sheet = workbook.sheet_by_index(sheet_index)
                    metadata["sheets_info"][sheet.name] = {
                        "rows": sheet.nrows,
                        "cols": sheet.ncols
                    }
                    metadata["max_rows"] = max(metadata["max_rows"], sheet.nrows)
                    metadata["max_cols"] = max(metadata["max_cols"], sheet.ncols)
                    
                    if hasattr(sheet, "merged_cells") and sheet.merged_cells:
                        metadata["has_merged_cells"] = True
                
                workbook.release_resources()
                
        except Exception as e:
            logging.error(f"Erro ao computar metadados de {file_path}: {e}")
        
        return metadata
    
    def clear(self):
        """Limpa o cache."""
        self._cache.clear()


# Cache global
_file_metadata_cache = FileMetadataCache()


# =============================================================================
# OTIMIZAÇÃO 2: Leitura otimizada de Excel com processamento eficiente
# =============================================================================
def read_tabular_file_optimized(
    file_path: str, 
    max_rows: Optional[int] = None,
    sample_large_files: bool = True
) -> dict:
    """
    Leitura otimizada de arquivos tabulares.
    
    Otimizações:
    - Usa read_only=True quando possível
    - Limita número de linhas para arquivos grandes
    - Processa células mescladas de forma mais eficiente
    - Evita salvar/reler BytesIO desnecessariamente
    """
    if not os.path.exists(file_path):
        logging.error(f"Arquivo não encontrado: {file_path}")
        return {}
    
    _, ext = os.path.splitext(file_path.lower())
    metadata = _file_metadata_cache.get_or_compute(file_path)
    
    # Determinar limite de linhas
    effective_max_rows = max_rows
    if sample_large_files and metadata["max_rows"] > LARGE_FILE_THRESHOLD:
        effective_max_rows = min(max_rows or MAX_ROWS_FOR_ANALYSIS, MAX_ROWS_SAMPLE)
        logging.info(f"Arquivo grande ({metadata['max_rows']} linhas), limitando a {effective_max_rows} linhas")
    
    if ext == ".xls":
        return _read_xls_optimized(file_path, metadata, effective_max_rows)
    elif ext == ".xlsx":
        return _read_xlsx_optimized(file_path, metadata, effective_max_rows)
    else:
        logging.error(f"Formato não suportado: {ext}")
        return {}


def _read_xlsx_optimized(file_path: str, metadata: dict, max_rows: Optional[int] = None) -> dict:
    """
    Leitura otimizada de .xlsx.
    
    Estratégia:
    - Se não há células mescladas: usa pandas diretamente (muito mais rápido)
    - Se há células mescladas: processa de forma otimizada sem reescrever o arquivo
    """
    sheets = {}
    
    try:
        if not metadata["has_merged_cells"]:
            # CAMINHO RÁPIDO: Sem células mescladas, usar pandas diretamente
            excel_file = pd.ExcelFile(file_path, engine="openpyxl")
            for sheet_name in excel_file.sheet_names:
                nrows = max_rows if max_rows else None
                df = pd.read_excel(excel_file, sheet_name=sheet_name, header=None, nrows=nrows)
                sheets[sheet_name] = df
            return sheets
        
        # CAMINHO COM CÉLULAS MESCLADAS: Processar de forma otimizada
        wb = openpyxl.load_workbook(file_path, data_only=True, read_only=False)
        
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            merged_ranges = list(ws.merged_cells.ranges)
            
            # Coletar valores das células mescladas ANTES de fazer unmerge
            merge_values = {}
            for mr in merged_ranges:
                anchor_val = ws.cell(row=mr.min_row, column=mr.min_col).value
                for row in range(mr.min_row, mr.max_row + 1):
                    for col in range(mr.min_col, mr.max_col + 1):
                        merge_values[(row, col)] = anchor_val
            
            # Construir dados diretamente sem modificar o workbook
            data = []
            row_limit = max_rows if max_rows else ws.max_row
            
            for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, row_limit)), 1):
                row_data = []
                for col_idx, cell in enumerate(row, 1):
                    # Verificar se a célula faz parte de uma região mesclada
                    if (row_idx, col_idx) in merge_values:
                        row_data.append(merge_values[(row_idx, col_idx)])
                    else:
                        row_data.append(cell.value)
                data.append(row_data)
            
            sheets[sheet_name] = pd.DataFrame(data)
        
        wb.close()
        return sheets
        
    except Exception as e:
        logging.error(f"Erro ao processar {file_path}: {e}")
        # Fallback para método tradicional
        try:
            excel_file = pd.ExcelFile(file_path, engine="openpyxl")
            for sheet_name in excel_file.sheet_names:
                nrows = max_rows if max_rows else None
                df = pd.read_excel(excel_file, sheet_name=sheet_name, header=None, nrows=nrows)
                sheets[sheet_name] = df
            return sheets
        except Exception as fallback_error:
            logging.error(f"Fallback também falhou: {fallback_error}")
            return {}


def _read_xls_optimized(file_path: str, metadata: dict, max_rows: Optional[int] = None) -> dict:
    """Leitura otimizada de .xls."""
    sheets = {}
    
    try:
        workbook = xlrd.open_workbook(file_path, formatting_info=True, on_demand=True)
        
        for sheet_index, sheet_name in enumerate(workbook.sheet_names()):
            sheet = workbook.sheet_by_index(sheet_index)
            
            row_limit = min(sheet.nrows, max_rows) if max_rows else sheet.nrows
            
            if hasattr(sheet, "merged_cells") and sheet.merged_cells:
                # Processar células mescladas
                merge_values = {}
                for crange in sheet.merged_cells:
                    rlo, rhi, clo, chi = crange
                    anchor_value = sheet.cell_value(rlo, clo)
                    for r in range(rlo, rhi):
                        for c in range(clo, chi):
                            merge_values[(r, c)] = anchor_value
                
                # Construir dados
                data = []
                for row_idx in range(row_limit):
                    row_data = []
                    for col_idx in range(sheet.ncols):
                        if (row_idx, col_idx) in merge_values:
                            row_data.append(merge_values[(row_idx, col_idx)])
                        else:
                            row_data.append(sheet.cell_value(row_idx, col_idx))
                    data.append(row_data)
                
                sheets[sheet_name] = pd.DataFrame(data)
            else:
                # Sem células mescladas - leitura direta
                df = pd.read_excel(
                    file_path, 
                    sheet_name=sheet_name, 
                    header=None, 
                    engine="xlrd",
                    nrows=row_limit
                )
                sheets[sheet_name] = df
        
        workbook.release_resources()
        return sheets
        
    except Exception as e:
        logging.error(f"Erro ao processar XLS {file_path}: {e}")
        return {}


# =============================================================================
# OTIMIZAÇÃO 3: Sanitização mais eficiente
# =============================================================================
def sanitize_sheets_fast(sheets: dict) -> dict:
    """
    Sanitização otimizada de sheets.
    Combina remove_empty_data e drop_single_value_rows em uma única passagem.
    """
    blank_tokens = {"", "na", "n/a", "nan", "-", "—", "--", "null", "none"}
    
    def is_blank(x):
        if pd.isna(x):
            return True
        if isinstance(x, str):
            s = x.strip().lower()
            return s in blank_tokens or re.fullmatch(r"-{1,}$", s) or s == ""
        return False
    
    sanitized = {}
    
    for sheet_name, df in sheets.items():
        # Converter espaços vazios para NaN
        df = df.replace(r"^\s*$", np.nan, regex=True)
        
        # Remover linhas e colunas completamente vazias
        df = df.dropna(how="all", axis=0)
        df = df.dropna(how="all", axis=1)
        
        if df.empty:
            sanitized[sheet_name] = df
            continue
        
        # Remover linhas com no máximo 1 célula preenchida
        filled_count = (~df.map(is_blank)).sum(axis=1)
        df = df.loc[filled_count > 1].reset_index(drop=True)
        
        sanitized[sheet_name] = df
    
    return sanitized


def pd_to_xlsx_fast(sheets: dict, filename: str) -> BytesIO:
    """
    Conversão otimizada para Excel.
    Usa xlsxwriter que é mais rápido que openpyxl para escrita.
    """
    buf = BytesIO()
    
    try:
        # Tentar usar xlsxwriter (mais rápido) se disponível
        with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
            for sheet_name, df in sheets.items():
                sanitized_name = re.sub(r'[\\/*?:"<>|]', "_", str(sheet_name))[:31]
                df.to_excel(writer, sheet_name=sanitized_name, index=False)
    except ImportError:
        # Fallback para openpyxl
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            for sheet_name, df in sheets.items():
                sanitized_name = re.sub(r'[\\/*?:"<>|]', "_", str(sheet_name))[:31]
                df.to_excel(writer, sheet_name=sanitized_name, index=False)
    
    buf.seek(0)
    buf.name = f"sanitized_{filename}"
    return buf


# =============================================================================
# OTIMIZAÇÃO 4: Funções de análise de complexidade usando cache
# =============================================================================
def is_file_complex_fast(tabular_files: list, min_score: int = 5) -> bool:
    """
    Verifica complexidade usando metadados em cache.
    Evita ler o arquivo novamente.
    """
    for file in tabular_files:
        path = file.get("path")
        metadata = _file_metadata_cache.get_or_compute(path)
        
        score = 0
        if metadata["has_merged_cells"]:
            score += 2
        if metadata["sheet_count"] > 4:
            score += 2
        elif metadata["sheet_count"] > 1:
            score += 1
        if metadata["max_cols"] > 25:
            score += 2
        if metadata["max_rows"] > 20000:
            score += 1.5
        
        if score >= min_score:
            return True
    
    return False


# =============================================================================
# Funções auxiliares mantidas para compatibilidade
# =============================================================================
async def list_container_files(container_id: str, client: AsyncOpenAI) -> list[dict]:
    """Lista os arquivos de um container."""
    list_files = await client.containers.files.list(container_id)
    files = list_files.data
    return [file.model_dump() for file in files] if files else []


async def retrieve_container_file_content(
    container_id: str, filename: str, client: AsyncOpenAI
) -> bytes:
    """Recupera o conteúdo de um arquivo de um container."""
    files = await list_container_files(container_id, client)
    for file in files:
        if file.get("path") == filename:
            file_retrieved = await client.containers.files.content.retrieve(
                file.get("id"), container_id=container_id
            )
            return await file_retrieved.aread()
    return None


class Pipe:
    class Valves(BaseModel):
        OPENAI_API_KEY: str = Field(default="", description="OpenAI API key")
        MODEL: str = Field(default="gpt-4.1", description="Modelo utilizado")
        MAX_ROWS_ANALYSIS: int = Field(default=10000, description="Máximo de linhas para análise")
        ENABLE_SAMPLING: bool = Field(default=True, description="Habilitar amostragem para arquivos grandes")

    def __init__(self):
        self.type = "pipe"
        self.valves = self.Valves(
            **{k: os.getenv(k, v.default) for k, v in self.Valves.model_fields.items()}
        )
        self.name = "DataAnalyzer"
        self.id = "001"

        if self.valves.OPENAI_API_KEY != "":
            self.async_client = AsyncOpenAI(api_key=self.valves.OPENAI_API_KEY)
            self.client = OpenAI(api_key=self.valves.OPENAI_API_KEY)

        self.langfuse = self.set_langfuse()
        self.analysis_type = "simple_analysis"
        self.force_deep_analysis = False
        self.time_to_first_token_ms = None

    def set_langfuse(self):
        try:
            langfuse_client = Langfuse(
                secret_key="sk-lf-80c7094e-965d-43f9-a27f-718735725a8b",
                public_key="pk-lf-b51ec45b-c0b0-4594-a9a1-b77e5bda1659",
                host="https://langfuse.hsai.qa.visagio.com",
                debug=False,
            )
            langfuse_client.auth_check()
            return langfuse_client
        except Exception as e:
            logging.warning(f"Erro ao inicializar Langfuse: {e}")
            return None

    async def upload_file(
        self,
        data_bytes: bytes,
        filename_openai: str,
        content_type: str,
        chat_id: str,
        user_id: str,
    ) -> str:
        """Salva um arquivo gerado pelo modelo no servidor do OpenWebUI."""
        timestamp = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
        basename = f"{timestamp}_{filename_openai}"
        file_path = os.path.join(data_folder, basename)

        # Salvar de forma assíncrona usando executor
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(_executor, self._write_file_sync, file_path, data_bytes)

        meta = {
            "source": file_path,
            "title": "Arquivo gerado",
            "content_type": content_type,
            "size": len(data_bytes),
            "path": file_path,
        }

        file_data = FileForm(
            id=basename,
            filename=basename,
            path=file_path,
            data={"content": "<binário>"},
            meta=meta,
        )

        upload_data = await loop.run_in_executor(
            _executor, Files.insert_new_file, user_id, file_data
        )

        download_link = (
            f"\n- [Download — {filename_openai}]"
            f"(https://hsai.qa.visagio.com/api/v1/files/{upload_data.id}/content)\n\n"
        )
        return download_link

    @staticmethod
    def _write_file_sync(file_path: str, data_bytes: bytes):
        """Escrita síncrona de arquivo (para uso em executor)."""
        with open(file_path, "wb") as f:
            f.write(data_bytes)

    def normalize_responses_input(self, messages: list) -> list:
        """Converte mensagens para o formato da Responses API."""
        normalized = []

        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")

            if role == "assistant":
                continue

            if isinstance(content, str):
                normalized.append({
                    "role": role,
                    "content": [{"type": "input_text", "text": content}],
                })
            elif isinstance(content, list):
                new_content = []
                for block in content:
                    if block.get("type") == "text":
                        new_content.append({"type": "input_text", "text": block.get("text", "")})
                    elif block.get("type") == "image_url":
                        new_content.append({"type": "input_image", "image_url": block["image_url"]["url"]})
                if new_content:
                    normalized.append({"role": role, "content": new_content})

        return normalized

    def trim_history_by_tokens(self, messages, max_tokens=900000):
        """Limita o histórico de mensagens ao número máximo de tokens."""
        enc = tiktoken.encoding_for_model("gpt-4.1")
        total, trimmed = 0, []
        truncated = False

        for msg in reversed(messages):
            try:
                if isinstance(msg["content"], str):
                    toks = len(enc.encode(msg["content"]))
                else:
                    text_message = ([
                        msg_part["text"]
                        for msg_part in msg["content"]
                        if msg_part["type"] == "text"
                    ] + [""])[0].strip()
                    toks = len(enc.encode(text_message))
                
                if total + toks > max_tokens:
                    logging.warning("Trimming excessive long history (> 900.000 tokens)")
                    truncated = True
                    break
                total += toks
                trimmed.append(msg)
            except Exception as e:
                logging.error(f"Error while counting history tokens: {e}")

        return list(reversed(trimmed)), truncated

    def format_messages(self, messages):
        """Formata mensagens controlando excesso de tokens."""
        system_message = next((msg for msg in messages if msg["role"] == "system"), None)
        formatted_messages, truncated = self.trim_history_by_tokens(messages)

        if truncated:
            recent_history_msg = {
                "role": "system",
                "content": "⚠️ **Aviso**: O histórico de conversa foi truncado devido ao limite de tokens.",
            }
            formatted_messages.insert(0, recent_history_msg)
            if system_message:
                formatted_messages.insert(0, system_message)
        
        return formatted_messages

    def format_attached_filenames(self, __files__) -> str:
        """Formata nomes dos arquivos anexados."""
        if __files__:
            filenames = [f"{file_info.get('id')}_{file_info.get('name')}" for file_info in __files__]
            return "\n".join(reversed(filenames))
        return "O usuário não anexou arquivos."

    def read_tabular_files(self, __files__) -> list[dict]:
        """Identifica arquivos tabulares nos anexos."""
        if not __files__:
            return []

        tabular_files = []
        for file in __files__:
            filename = file.get("name", "")
            file_extension = os.path.splitext(filename)[1].lower()

            if file_extension in tabular_extensions:
                full_filename = f"{file.get('id')}_{file.get('name')}"
                file_path = os.path.join(data_folder, full_filename)
                tabular_files.append({
                    "id": file.get("id"),
                    "name": full_filename,
                    "path": file_path,
                    "extension": file_extension,
                })

        return tabular_files

    def extract_generated_files(self, full_response):
        """Extrai nomes de arquivos gerados da resposta."""
        parts = re.findall(r"\[[^\]]+\]\(sandbox:/mnt/data/[^)]+\)", full_response)
        if parts:
            return [re.search(r"mnt/data/([^)\s]+)", t).group(1) for t in parts]
        return []

    async def process_stream_events(
        self, stream, emit_status_cb, chat_id, user_id, task, status_every=2
    ):
        """Processa eventos do stream da resposta do modelo."""
        last_status = None
        python_execution_count = 0

        async def emit_if_changed(desc, *, done=False):
            nonlocal last_status
            if done or desc != last_status:
                await emit_status_cb(desc, done)
                if not done:
                    last_status = desc

        start = time.time()
        create_buffer = False
        discard_buffer = False
        buffer = ""
        cid = None
        full_response_parts = []
        first_token_time = None
        heartbeat_task = None
        heartbeat_stop = None

        async def start_heartbeat(desc: str):
            nonlocal heartbeat_task, heartbeat_stop
            if heartbeat_task:
                return
            heartbeat_stop = asyncio.Event()

            async def _beat():
                try:
                    while not heartbeat_stop.is_set():
                        await asyncio.sleep(status_every)
                        await emit_if_changed(desc)
                except asyncio.CancelledError:
                    pass

            heartbeat_task = asyncio.create_task(_beat())

        async def stop_heartbeat():
            nonlocal heartbeat_task, heartbeat_stop
            if heartbeat_task:
                heartbeat_stop.set()
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass
                heartbeat_task = None
                heartbeat_stop = None

        try:
            async for event in stream:
                now = time.time()
                etype = getattr(event, "type", "")

                if etype in ("response.in_progress", "response.created"):
                    msg = "Modelo realizando análise dos dados…" if task == "data_analysis" else "Modelo processando…"
                    await emit_if_changed(msg)

                elif etype == "response.completed":
                    await stop_heartbeat()
                    total_time = time.time() - start
                    if self.time_to_first_token_ms:
                        logging.info(f"Streaming concluído: {total_time:.2f}s | TTFT: {self.time_to_first_token_ms}ms")
                    
                    full_response = "".join(full_response_parts)
                    generated_files = self.extract_generated_files(full_response)
                    
                    if generated_files and cid:
                        await emit_if_changed("Gerando link para os arquivos gerados…")
                        try:
                            for fname in generated_files:
                                content = await retrieve_container_file_content(cid, fname, self.async_client)
                                if content:
                                    link = await self.upload_file(content, fname, "application/octet-stream", chat_id, user_id)
                                    yield link
                        except Exception as e:
                            logging.error(f"Error generating file links: {e}")
                            yield "Desculpe, tive um problema ao gerar os links para os arquivos gerados."

                    done_msg = "Análise dos dados concluída." if task == "data_analysis" else "Concluído."
                    await emit_if_changed(done_msg, done=True)
                    break

                elif etype == "response.failed":
                    await stop_heartbeat()
                    logging.error(f"Stream falhou após {time.time()-start:.2f}s")
                    await emit_if_changed("Execução falhou.", done=True)
                    break

                elif etype == "response.code_interpreter_call.in_progress":
                    python_execution_count += 1
                    await emit_if_changed(f"Executando Python (etapa {python_execution_count})…")

                elif etype == "response.code_interpreter_call.completed":
                    await stop_heartbeat()
                    await emit_if_changed(f"Etapa {python_execution_count} concluída")

                elif etype == "response.output_item.done":
                    if hasattr(event, "item") and hasattr(event.item, "container_id"):
                        cid = event.item.container_id

                elif etype == "response.output_text.annotation.added":
                    ann = event.annotation
                    cid_ann, fid = ann["container_id"], ann["file_id"]
                    fname = ann.get("filename", fid)
                    mtype = ann.get("media_type", "application/octet-stream")
                    
                    data_bytes = None
                    for attempt in range(3):
                        try:
                            content_retrieval = await self.async_client.containers.files.content.retrieve(
                                container_id=cid_ann, file_id=fid
                            )
                            data_bytes = await content_retrieval.aread()
                            break
                        except openai.NotFoundError:
                            if attempt < 2:
                                await asyncio.sleep(0.5 * (attempt + 1))
                    
                    if data_bytes:
                        link = await self.upload_file(data_bytes, fname, mtype, chat_id, user_id)
                        yield link
                    else:
                        yield "\n- Problema ao gerar link de download. Tente novamente."

                elif etype == "response.output_text.delta":
                    text = event.delta
                    await emit_if_changed("Gerando resposta…")
                    
                    if first_token_time is None:
                        first_token_time = now
                        self.time_to_first_token_ms = round((first_token_time - start) * 1000, 2)
                        logging.info(f"Time to first token: {self.time_to_first_token_ms}ms")
                    
                    full_response_parts.append(text)
                    
                    if "^" in text:
                        create_buffer = True
                    if "sandbox" in text:
                        discard_buffer = True
                    
                    if create_buffer:
                        buffer += text
                        if "/^" in text:
                            if not discard_buffer:
                                yield buffer
                            create_buffer = False
                            discard_buffer = False
                            buffer = ""
                    else:
                        yield text

                elif etype == "response.output_text.done":
                    yield "\n"

        except Exception as e:
            logging.error(f"Erro no stream: {e}")
            await stop_heartbeat()
            await emit_if_changed(f"Erro: {e}", done=True)

    class Action(BaseModel):
        model: str
        tools: list
        input: Union[str, list]
        instructions: str
        stream: bool
        chat_id: str
        user_id: str
        task: str
        reasoning_effort: str

    async def execute_action(self, action: Action, _emit):
        """Chama o modelo e retorna o evento de streaming."""
        reasoning = None if action.reasoning_effort == "none" else {"effort": action.reasoning_effort}

        stream = await self.async_client.responses.create(
            model=action.model,
            tools=action.tools,
            input=action.input,
            instructions=action.instructions,
            stream=action.stream,
            reasoning=reasoning,
        )

        async for event in self.process_stream_events(
            stream, _emit, action.chat_id, action.user_id, action.task
        ):
            yield event

    async def upload_to_files_api(
        self,
        files: list[dict],
        emit_cb: Optional[Callable[[str, bool], Awaitable[None]]] = None,
    ) -> list[str]:
        """Upload paralelo de arquivos para a Files API."""
        if not files:
            return []

        async def _notify(desc: str, done: bool = False):
            if emit_cb:
                await emit_cb(desc, done)

        async def _upload_single(file: dict) -> Optional[str]:
            filename = f"{file['id']}_{file['name']}"
            file_path = os.path.join(data_folder, filename)
            file_extension = os.path.splitext(filename)[1]

            if file_extension not in allowed_extensions:
                return None

            try:
                # Ler arquivo de forma assíncrona
                loop = asyncio.get_event_loop()
                file_content = await loop.run_in_executor(
                    _executor, lambda: open(file_path, "rb").read()
                )
                
                uploaded_file = await self.async_client.files.create(
                    file=(filename, file_content), purpose="user_data"
                )
                return uploaded_file.id
            except Exception as exc:
                logging.error(f"Erro ao fazer upload de {filename}: {exc}")
                return None

        await _notify("Enviando anexos...")

        # Upload paralelo
        tasks = [_upload_single(file) for file in files]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        uploaded_files = [r for r in results if isinstance(r, str)]

        await _notify("Upload de anexos concluído.", done=True)
        return uploaded_files

    async def sanitize_and_upload_tabular_files(
        self,
        uploaded_files: list[str],
        filenames_str: str,
        tabular_files: list[dict],
        emit_cb=None,
    ) -> tuple[str, list[str]]:
        """
        OTIMIZADO: Sanitiza e faz upload de arquivos tabulares de forma paralela.
        """
        if emit_cb:
            await emit_cb("Processando arquivos tabulares...")

        loop = asyncio.get_event_loop()
        
        async def process_single_file(file: dict) -> Optional[BytesIO]:
            fname = file.get("name")
            file_path = file.get("path")
            
            # Leitura otimizada com limite de linhas
            sheets = await loop.run_in_executor(
                _executor,
                lambda: read_tabular_file_optimized(
                    file_path, 
                    max_rows=self.valves.MAX_ROWS_ANALYSIS,
                    sample_large_files=self.valves.ENABLE_SAMPLING
                )
            )
            
            if not sheets:
                return None
            
            # Sanitização rápida
            sheets = await loop.run_in_executor(_executor, sanitize_sheets_fast, sheets)
            
            # Conversão para Excel
            buf = await loop.run_in_executor(_executor, pd_to_xlsx_fast, sheets, fname)
            return buf

        # Processar arquivos em paralelo
        if emit_cb:
            await emit_cb("Lendo e limpando arquivos...")
        
        tasks = [process_single_file(f) for f in tabular_files]
        processed_files = await asyncio.gather(*tasks)
        
        # Upload em paralelo
        if emit_cb:
            await emit_cb("Enviando arquivos sanitizados...")
        
        async def upload_buf(buf: BytesIO) -> Optional[tuple[str, str]]:
            if buf is None:
                return None
            try:
                uploaded_file = await self.async_client.files.create(
                    file=buf, purpose="user_data"
                )
                return (uploaded_file.id, uploaded_file.filename)
            except Exception as e:
                logging.error(f"Erro no upload: {e}")
                return None

        upload_tasks = [upload_buf(buf) for buf in processed_files]
        upload_results = await asyncio.gather(*upload_tasks)

        for result in upload_results:
            if result:
                file_id, filename = result
                uploaded_files.append(file_id)
                filenames_str += f"\n{filename}"

        if emit_cb:
            await emit_cb("Sanitização concluída; arquivos prontos.")

        return filenames_str, uploaded_files

    async def pipe(
        self,
        body: dict,
        __task__: str | None,
        __event_emitter__: Callable[[dict], Awaitable[None]] | None,
        __user__: Optional[dict],
        __files__: List[dict],
    ) -> AsyncGenerator:

        pipe_start_time = time.time()

        # Override do body para não pegar o RAG do arquivo
        if "role" in body["messages"][0] and body["messages"][0]["role"] == "system":
            body["messages"] = body["messages"][1:]

        # Reset flags
        self.force_deep_analysis = False
        self.analysis_type = "simple_analysis"
        
        # Limpar cache de metadados no início de cada pipe
        _file_metadata_cache.clear()

        try:
            # Para eventos não streamáveis
            if not body.get("stream", False):
                try:
                    response = await self.async_client.chat.completions.create(
                        model=self.valves.MODEL,
                        messages=body.get("messages", []),
                        temperature=0.5,
                        seed=0,
                    )
                    yield response.choices[0].message.content
                except Exception as e:
                    logging.error(f"Error during task {__task__}: {e}")
                finally:
                    return

            messages = body.get("messages", [])

            # Flag de força análise profunda
            if messages[0]["content"] == "--force-deep-analysis--":
                self.force_deep_analysis = True
                messages = messages[1:]

            messages = self.format_messages(messages)
            inputs = self.normalize_responses_input(messages)

            chat_id = str(uuid.uuid4())
            user_id = __user__["id"]

            # Langfuse trace
            trace = None
            generation = None
            if self.langfuse and hasattr(self.langfuse, "trace"):
                try:
                    trace = self.langfuse.trace(
                        name="open-webui:code_interpreter_3.0_QA",
                        input=body,
                        user_id=__user__["email"],
                        metadata={
                            "user_name": __user__["name"],
                            "user_id": __user__["id"],
                            "user_email": __user__["email"],
                        },
                    )
                    generation = trace.generation(
                        name=chat_id,
                        model=self.valves.MODEL,
                        input=body["messages"],
                        metadata={"interface": "open-webui"},
                    )
                except Exception as e:
                    logging.warning(f"Erro ao criar trace Langfuse: {e}")

            filenames_str = self.format_attached_filenames(__files__)

            async def _emit(desc, done=False):
                await __event_emitter__({
                    "type": "status",
                    "data": {"description": desc, "done": done}
                })

            uploaded_files = []
            excel_files = []
            
            if __files__:
                # Upload paralelo de arquivos originais
                uploaded_files = await self.upload_to_files_api(__files__, emit_cb=_emit)
                await _emit("Anexos enviados; verificando complexidade...")

                tabular_files = self.read_tabular_files(__files__)

                if tabular_files:
                    # OTIMIZAÇÃO: Usa cache para verificar complexidade (não lê arquivo novamente)
                    loop = asyncio.get_event_loop()
                    is_complex = await loop.run_in_executor(
                        _executor, is_file_complex_fast, tabular_files
                    )
                    
                    if is_complex:
                        await _emit("Arquivo complexo, usando modelo mais potente")
                        self.analysis_type = "deep_analysis"
                    else:
                        self.analysis_type = "simple_table_analysis"

                    excel_files = [
                        f for f in tabular_files
                        if f.get("extension", "").lower() in [".xlsx", ".xls"]
                    ]

            if excel_files:
                filenames_str, uploaded_files = await self.sanitize_and_upload_tabular_files(
                    uploaded_files, filenames_str, excel_files, emit_cb=_emit
                )

            tools = [{
                "type": "code_interpreter",
                "container": {"type": "auto", "file_ids": uploaded_files},
            }]

            if self.force_deep_analysis:
                self.analysis_type = "deep_analysis"

            has_files = bool(__files__)
            is_deep_analysis = self.analysis_type == "deep_analysis"
            chosen_model = "gpt-5.2" if is_deep_analysis else "gpt-4.1"

            # Seleção de prompt
            if not has_files:
                prompt_template = prompt_simple_analysis
            else:
                prompt_template = prompt_deep_analysis if is_deep_analysis else prompt_simple_table_analysis

            if is_deep_analysis:
                emit_msg = (
                    "Utilizando um modelo mais poderoso para realizar a análise..."
                    if self.force_deep_analysis
                    else "Arquivo complexo, utilizando um modelo mais poderoso..."
                )
                await _emit(emit_msg)

            action = self.Action(
                model=chosen_model,
                tools=tools,
                input=inputs,
                instructions=prompt_template,
                stream=True,
                chat_id=chat_id,
                user_id=user_id,
                task="data_analysis" if __files__ else "simple_answer",
                reasoning_effort="none",
            )

            response_parts = []
            analysis_start_time = time.time()
            self.time_to_first_token_ms = None

            await _emit("Iniciando geração de resposta")
            async for event in self.execute_action(action, _emit):
                yield event
                response_parts.append(event)

            response = "".join(response_parts)
            analysis_total_time = time.time() - analysis_start_time
            total_pipe_time = time.time() - pipe_start_time

            logging.info(
                f"{chosen_model} | Tempo total: {total_pipe_time:.2f}s | "
                f"Análise: {analysis_total_time:.2f}s | "
                f"TTFT: {self.time_to_first_token_ms}ms | "
                f"Resposta: {len(response):,} caracteres"
            )

            # Langfuse
            if generation:
                try:
                    generation.end(
                        output=response,
                        metadata={
                            "interface": "open-webui",
                            "total_analysis_time_s": round(analysis_total_time, 2),
                            "time_to_first_token_ms": self.time_to_first_token_ms,
                        },
                    )
                except Exception as e:
                    logging.warning(f"Erro ao finalizar generation Langfuse: {e}")

            # Cleanup: deletar arquivos da Files API
            delete_tasks = [self.async_client.files.delete(fid) for fid in uploaded_files]
            await asyncio.gather(*delete_tasks, return_exceptions=True)

        except Exception as e:
            logging.exception(f"Failed to generate response: {e} ---- User: {__user__['email']}")
            yield (
                "Desculpe, tive um problema ao gerar a resposta. "
                "Por favor, tente novamente em alguns instantes. "
                "\n**Possíveis soluções**: \nExperimente **atualizar a página** ou **trocar de modelo!**"
                "\n\nSe o erro persistir, entre em contato com a equipe de suporte."
            )
            await _emit("Finalizado por erro", done=True)

        return

