# Streamlit Chat + Flowise + DuckDB

Aplicacao Streamlit em formato de chat para consumir um chatflow do Flowise via API e incluir uma demonstracao analitica com DuckDB e pandas usando dados ficticios de laboratorio.

## Configuracao

1. Edite `streamlit-chat/.env`
2. Preencha:
   - `FLOWISE_API_URL`
   - `FLOWISE_BEARER_TOKEN`
   - opcionalmente `DUCKDB_PATH` e `SAMPLE_DATA_DIR`

Para conectar no Flowise ja publicado na sua maquina pelo Docker Desktop, use:

```bash
FLOWISE_API_URL=http://host.docker.internal:3000/api/v1/prediction/SEU_CHATFLOW_ID
```

Se quiser subir tambem um Flowise por esta stack, use o profile `flowise`.

## Dados ficticios

O projeto inclui tres arquivos em `streamlit-chat/data/mock_lab`:

- `pedidos_exames.csv`
- `resultados_exames.csv`
- `atendimentos_suporte.csv`

Tambem ha dois documentos ficticios em `streamlit-chat/data/mock_lab/documentos` para testes com ChromaDB:

- `procedimento_controle_umidade_farelo.txt`
- `ata_reuniao_desvios_refino.txt`
- `faq_liberacao_lotes_oleo_soja.txt`

Eles sao registrados automaticamente no DuckDB e ficam disponiveis para consultas SQL e exibicao em `pandas.DataFrame` no Streamlit.

## ChromaDB + Ollama

O Streamlit usa o ChromaDB embutido no proprio container, com persistencia em `streamlit-chat/data/chroma`. Os embeddings sao gerados pelo conector do Chroma para Ollama, sem chaves de API no codigo.

Variaveis opcionais no `streamlit-chat/.env`:

```bash
DOCUMENTS_DIR=data/mock_lab/documentos
CHROMA_PERSIST_DIR=data/chroma
CHROMA_COLLECTION_NAME=laboratorio_industrial_docs
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_EMBEDDING_TIMEOUT=300
```

Antes de indexar no Streamlit, garanta que o Ollama esteja rodando e que o modelo de embedding esteja disponivel:

```bash
ollama pull nomic-embed-text
```

## Subir com Docker

Na raiz do projeto:

```bash
docker compose up --build
```

Para subir Streamlit + Flowise juntos:

```bash
docker compose --profile flowise up --build
```

## Acessos

- Flowise: `http://localhost:3000`
- Streamlit: `http://localhost:8501`
