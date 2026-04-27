from __future__ import annotations

import json

import requests
import streamlit as st

from chroma_manager import (
    delete_collection,
    index_documents,
    list_text_files,
    preview_collection,
    query_documents,
)
from config import get_settings
from flowise_client import FlowiseClient, extract_answer
from lab_data import (
    DataChatResponse,
    DUCKDB_TABLE_DESCRIPTIONS,
    SUGGESTED_QUERIES,
    TABLE_FILE_PATTERNS,
    get_duckdb_connection,
    load_table_metrics,
    load_table_preview,
    run_query_as_dataframe,
    try_answer_data_question,
)

settings = get_settings()
client = FlowiseClient(settings)
duckdb_connection = get_duckdb_connection(settings)

st.set_page_config(
    page_title=settings.streamlit_title,
    page_icon=":material/lab_profile:",
    layout="wide",
)

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #f7f8f3 0%, #eef2ea 52%, #e9eee5 100%);
        color: #1f2c23;
    }
    .block-container {
        padding-top: 1rem;
        padding-bottom: 2rem;
        max-width: 1360px;
    }
    .hero-shell {
        position: relative;
        overflow: hidden;
        background:
            linear-gradient(135deg, rgba(24, 44, 32, 0.96), rgba(39, 74, 52, 0.94)),
            linear-gradient(90deg, #1d3527 0%, #426b48 64%, #c59b43 100%);
        color: #f9f6ee;
        border-radius: 10px;
        padding: 1.35rem 1.45rem;
        box-shadow: 0 18px 42px rgba(41, 58, 38, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.14);
    }
    .hero-grid {
        display: grid;
        grid-template-columns: minmax(0, 1.7fr) minmax(280px, 0.8fr);
        gap: 1.25rem;
        align-items: end;
    }
    .brand-row {
        display: flex;
        gap: 0.65rem;
        align-items: center;
        margin-bottom: 0.75rem;
    }
    .brand-mark {
        width: 42px;
        height: 42px;
        border-radius: 8px;
        display: grid;
        place-items: center;
        background: #f0c75e;
        color: #213323;
        font-weight: 900;
        box-shadow: inset 0 -2px 0 rgba(0, 0, 0, 0.14);
    }
    .hero-kicker {
        font-size: 0.78rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: #f3d98a;
        font-weight: 700;
    }
    .hero-title {
        font-size: 2.45rem;
        line-height: 1.06;
        font-weight: 800;
        margin: 0 0 0.5rem 0;
    }
    .hero-copy {
        font-size: 1rem;
        line-height: 1.5;
        color: rgba(249, 246, 238, 0.92);
        margin: 0;
        max-width: 850px;
    }
    .hero-status {
        display: grid;
        gap: 0.55rem;
    }
    .status-pill {
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 8px;
        padding: 0.72rem 0.78rem;
        background: rgba(255, 255, 255, 0.10);
    }
    .status-label {
        font-size: 0.72rem;
        color: #f3d98a;
        font-weight: 700;
        letter-spacing: 0.07em;
        text-transform: uppercase;
        margin-bottom: 0.22rem;
    }
    .status-value {
        color: #fffaf0;
        font-size: 0.95rem;
        font-weight: 700;
    }
    .info-card {
        background: rgba(255, 255, 255, 0.82);
        border: 1px solid rgba(62, 82, 55, 0.12);
        border-radius: 8px;
        padding: 1rem 1.05rem;
        min-height: 120px;
        box-shadow: 0 12px 28px rgba(53, 69, 43, 0.08);
    }
    .info-label {
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #6d602f;
        margin-bottom: 0.4rem;
        font-weight: 700;
    }
    .info-value {
        font-size: 1rem;
        font-weight: 700;
        margin-bottom: 0.35rem;
        color: #1f2c23;
    }
    .info-copy {
        font-size: 0.92rem;
        color: #596046;
    }
    .section-label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #526144;
        font-weight: 700;
        margin-bottom: 0.35rem;
    }
    .panel-card {
        background: rgba(255, 255, 255, 0.86);
        border: 1px solid rgba(86, 96, 60, 0.10);
        border-radius: 8px;
        padding: 1rem 1.1rem;
        box-shadow: 0 10px 26px rgba(81, 89, 54, 0.07);
    }
    .mini-note {
        color: #596046;
        font-size: 0.95rem;
        line-height: 1.45;
    }
    div[data-testid="stMetric"] {
        background: rgba(255, 255, 255, 0.9);
        border: 1px solid rgba(86, 96, 60, 0.10);
        padding: 0.85rem 1rem;
        border-radius: 8px;
        box-shadow: 0 10px 24px rgba(81, 89, 54, 0.06);
    }
    div[data-testid="stMetricLabel"] {
        color: #5f654d;
        font-weight: 700;
    }
    div[data-testid="stMetricValue"] {
        color: #24331f;
    }
    div[data-testid="stTabs"] button {
        font-weight: 700;
    }
    section[data-testid="stSidebar"] {
        background: #f4f6ef;
        border-right: 1px solid rgba(65, 84, 56, 0.12);
    }
    @media (max-width: 760px) {
        .hero-grid {
            grid-template-columns: 1fr;
        }
        .hero-title {
            font-size: 2rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def is_placeholder_config() -> bool:
    return (
        "SEU_CHATFLOW_ID" in settings.flowise_api_url
        or settings.flowise_bearer_token == "INSIRA_SEU_TOKEN_AQUI"
    )


if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Ola! Posso responder perguntas operacionais com base nas tabelas do DuckDB "
                "e tambem conversar via Flowise sobre o laboratorio industrial da extracao de oleo de soja."
            ),
        }
    ]

if "selected_query_name" not in st.session_state:
    st.session_state.selected_query_name = next(iter(SUGGESTED_QUERIES))

if "last_query_result" not in st.session_state:
    st.session_state.last_query_result = None


def render_hero() -> None:
    status_text = "Flowise pronto" if not is_placeholder_config() else "Flowise pendente"
    st.markdown(
        f"""
        <div class="hero-shell">
            <div class="brand-mark">LS</div>
            <div class="hero-kicker">Operacao Industrial • Oleo de Soja</div>
            <div class="hero-title">{settings.streamlit_title}</div>
            <p class="hero-copy">{settings.streamlit_subtitle}</p>
            <div class="hero-status" style="margin-top:1rem; grid-template-columns: repeat(2, minmax(0, 1fr));">
                <div class="status-pill">
                    <div class="status-label">Ambiente</div>
                    <div class="status-value">Streamlit + DuckDB + ChromaDB</div>
                </div>
                <div class="status-pill">
                    <div class="status-label">Integracao</div>
                    <div class="status-value">{status_text}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_info_cards() -> None:
    cards = st.columns(3)
    with cards[0]:
        st.markdown(
            """
            <div class="info-card">
                <div class="info-label">Assistente</div>
                <div class="info-value">Chat operacional contextualizado</div>
                <div class="info-copy">Pergunte sobre lotes, amostras, desvios e resultados com historico preservado na sessao.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with cards[1]:
        st.markdown(
            """
            <div class="info-card">
                <div class="info-label">Dados</div>
                <div class="info-value">DuckDB para analise rapida</div>
                <div class="info-copy">CSVs simulam coleta, liberacao analitica e acompanhamento de ocorrencias do laboratorio.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with cards[2]:
        status_text = "Flowise pronto" if not is_placeholder_config() else "Flowise pendente"
        note = (
            "Configuracao ativa para responder no chat."
            if not is_placeholder_config()
            else "Atualize o .env para habilitar respostas reais do Flowise."
        )
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-label">RAG e LLM</div>
                <div class="info-value">{status_text}</div>
                <div class="info-copy">{note} ChromaDB usa embeddings locais via Ollama.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def build_flowise_error_message(exc: Exception) -> tuple[str, str | None]:
    if isinstance(exc, requests.Timeout):
        message = (
            "O Flowise recebeu a solicitacao, mas nao respondeu dentro do tempo limite. "
            "Isso normalmente indica chatflow travado, modelo pesado demais ou erro interno no provedor."
        )
        details = (
            "Verifique no Flowise se o chatflow responde no teste interno e confirme se o modelo do "
            "Ollama esta leve e disponivel. No estado atual, o ideal e manter `qwen2.5:1.5b`."
        )
        return message, details

    if isinstance(exc, requests.HTTPError):
        response = exc.response
        status_code = response.status_code if response is not None else "desconhecido"
        response_text = response.text.strip() if response is not None and response.text else ""

        parsed_message = ""
        if response_text:
            try:
                payload = json.loads(response_text)
                parsed_message = (
                    payload.get("message")
                    or payload.get("error")
                    or payload.get("details")
                    or ""
                )
            except json.JSONDecodeError:
                parsed_message = response_text

        lowered = parsed_message.lower()
        if status_code in (401, 403):
            return (
                "O Flowise rejeitou a autenticacao da chamada. Revise o bearer token e a configuracao de acesso do chatflow.",
                response_text or None,
            )
        if "incorrect api key" in lowered or "invalid_api_key" in lowered:
            return (
                "O chatflow ainda esta tentando usar uma credencial invalida de provedor externo. "
                "Abra o Flowise e confirme se o agente esta realmente usando `chatOllama` com `qwen2.5:1.5b`.",
                response_text or None,
            )
        if "does not support tools" in lowered:
            return (
                "O modelo configurado no chatflow nao suporta tools para esse tipo de agente. "
                "Troque o fluxo para um modelo compativel ou remova a camada de agent/tools no Flowise.",
                response_text or None,
            )
        if "model requires more system memory" in lowered:
            return (
                "O modelo configurado no Flowise excede a memoria disponivel da maquina. "
                "Use um modelo mais leve no chatflow, como `qwen2.5:1.5b`.",
                response_text or None,
            )
        return (
            f"O Flowise respondeu com erro HTTP {status_code}.",
            response_text or None,
        )

    if isinstance(exc, requests.ConnectionError):
        return (
            "Nao foi possivel alcancar o Flowise pela rede. Verifique se o container esta no ar e se a URL configurada esta correta.",
            str(exc),
        )

    if isinstance(exc, requests.RequestException):
        return (
            "A chamada ao Flowise falhou antes de concluir a resposta.",
            str(exc),
        )

    return (
        "Ocorreu um erro inesperado ao consultar o Flowise.",
        str(exc),
    )


def render_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("source") == "duckdb":
            st.caption("Fonte: DuckDB local")
        elif message.get("source") == "flowise":
            st.caption("Fonte: Flowise")

        dataframe = message.get("dataframe")
        if isinstance(dataframe, DataChatResponse):
            dataframe = dataframe.dataframe
        if dataframe is not None:
            st.dataframe(dataframe, use_container_width=True)

        sql = message.get("sql")
        if sql:
            with st.expander("SQL utilizado"):
                st.code(sql, language="sql")


with st.sidebar:
    st.markdown('<div class="section-label">Controle da Sessao</div>', unsafe_allow_html=True)
    st.subheader("Configuracao")
    st.write("Arquivo esperado: `streamlit-chat/.env`")
    st.code(
        "\n".join(
            [
                f"FLOWISE_API_URL={settings.flowise_api_url}",
                "FLOWISE_BEARER_TOKEN=********",
                f"REQUEST_TIMEOUT={settings.request_timeout}",
                f"DUCKDB_PATH={settings.duckdb_path}",
                f"SAMPLE_DATA_DIR={settings.sample_data_dir}",
                f"DOCUMENTS_DIR={settings.documents_dir}",
                f"CHROMA_PERSIST_DIR={settings.chroma_persist_dir}",
                f"CHROMA_COLLECTION_NAME={settings.chroma_collection_name}",
                f"OLLAMA_BASE_URL={settings.ollama_base_url}",
                f"OLLAMA_EMBEDDING_MODEL={settings.ollama_embedding_model}",
                f"OLLAMA_EMBEDDING_TIMEOUT={settings.ollama_embedding_timeout}",
            ]
        ),
        language="bash",
    )
    if is_placeholder_config():
        st.warning("Preencha o `FLOWISE_API_URL` e o `FLOWISE_BEARER_TOKEN` para habilitar o chat.")
    else:
        st.success("Configuracao do Flowise carregada.")

    st.info(
        "A analise em DuckDB funciona localmente mesmo se o Flowise ainda nao estiver configurado."
    )
    if st.button("Limpar historico do chat", use_container_width=True):
        st.session_state.messages = st.session_state.messages[:1]
        st.rerun()

render_hero()
st.write("")
render_info_cards()
st.write("")

metrics = load_table_metrics(duckdb_connection)
st.markdown('<div class="section-label">Radar Operacional</div>', unsafe_allow_html=True)
metric_columns = st.columns(4)
metric_columns[0].metric("Amostras", metrics["amostras_processo"])
metric_columns[1].metric("Resultados", metrics["resultados_qualidade"])
metric_columns[2].metric("Ocorrencias", metrics["ocorrencias_laboratorio"])
metric_columns[3].metric("Docs Chroma", len(list_text_files(settings.documents_dir)))

tab_chat, tab_dados, tab_duckdb, tab_chroma = st.tabs(
    ["Assistente", "Base de Dados", "Analise SQL", "ChromaDB"]
)

with tab_chat:
    st.markdown('<div class="section-label">Assistente Operacional</div>', unsafe_allow_html=True)
    intro_col, guide_col = st.columns([1.6, 1])
    with intro_col:
        st.markdown(
            """
            <div class="panel-card">
                <h3 style="margin-top:0; color:#24331f;">Converse com o laboratorio digital</h3>
                <p class="mini-note">Use este canal para consultar dados operacionais do DuckDB, resumir ocorrencias, verificar lotes e complementar a conversa com o Flowise quando a pergunta for mais aberta.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with guide_col:
        st.markdown(
            """
            <div class="panel-card">
                <h4 style="margin-top:0; color:#24331f;">Sugestoes de pergunta</h4>
                <div class="mini-note">- O que esta sendo processado hoje?</div>
                <div class="mini-note">- Quais ocorrencias estao em aberto e qual a prioridade?</div>
                <div class="mini-note">- Existe algum lote com nao conformidade?</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    for message in st.session_state.messages:
        render_message(message)

    prompt = st.chat_input("Pergunte sobre lotes, desvios, qualidade ou operacao do laboratorio")

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        render_message(st.session_state.messages[-1])

        with st.chat_message("assistant"):
            if is_placeholder_config():
                answer = (
                    "Atualize o arquivo `streamlit-chat/.env` com o endpoint real "
                    "e o token do Flowise."
                )
                st.warning(answer)
                response_message = {"role": "assistant", "content": answer}
            else:
                try:
                    local_response = try_answer_data_question(duckdb_connection, prompt)
                    if local_response is not None:
                        answer = local_response.answer
                        st.success("Resposta baseada nas tabelas locais do DuckDB.")
                        st.markdown(answer)
                        if not local_response.dataframe.empty:
                            st.dataframe(local_response.dataframe, use_container_width=True)
                        with st.expander("SQL utilizado"):
                            st.code(local_response.sql, language="sql")
                        response_message = {
                            "role": "assistant",
                            "content": answer,
                            "source": local_response.source,
                            "sql": local_response.sql,
                            "dataframe": local_response.dataframe,
                        }
                    else:
                        with st.spinner("Consultando o Flowise..."):
                            payload = client.query(prompt)
                        answer = extract_answer(payload)
                        st.markdown(answer)
                        with st.expander("Resposta bruta do Flowise"):
                            st.json(payload)
                        response_message = {
                            "role": "assistant",
                            "content": answer,
                            "source": "flowise",
                        }
                except Exception as exc:
                    answer, details = build_flowise_error_message(exc)
                    st.error(answer)
                    if details:
                        with st.expander("Diagnostico tecnico"):
                            st.code(details)
                    response_message = {"role": "assistant", "content": answer}

        st.session_state.messages.append(response_message)

with tab_dados:
    st.markdown('<div class="section-label">Camadas de Dados</div>', unsafe_allow_html=True)
    st.markdown(
        """
        <div class="panel-card">
            <h3 style="margin-top:0; color:#24331f;">Visao estruturada da operacao</h3>
            <p class="mini-note">As tabelas abaixo representam o ciclo da operacao: coleta de amostras em processo, liberacao de resultados de qualidade e registro de ocorrencias que podem afetar a producao.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("")
    for table_name, description in DUCKDB_TABLE_DESCRIPTIONS.items():
        with st.expander(f"{table_name} - {description}", expanded=(table_name == "amostras_processo")):
            st.caption(f"Origem: `{TABLE_FILE_PATTERNS[table_name]}`")
            st.dataframe(load_table_preview(duckdb_connection, table_name), use_container_width=True)

with tab_duckdb:
    st.markdown('<div class="section-label">Analise Tecnica</div>', unsafe_allow_html=True)
    sql_col, ref_col = st.columns([1.45, 0.95])
    with sql_col:
        st.markdown(
            """
            <div class="panel-card">
                <h3 style="margin-top:0; color:#24331f;">Explorador SQL</h3>
                <p class="mini-note">Escolha uma consulta de partida, ajuste o SQL se quiser e rode a analise diretamente sobre as views carregadas no DuckDB.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")
        selected_query_name = st.selectbox(
            "Escolha uma consulta pronta",
            options=list(SUGGESTED_QUERIES.keys()),
            index=list(SUGGESTED_QUERIES.keys()).index(st.session_state.selected_query_name),
        )
        st.session_state.selected_query_name = selected_query_name
        sql_query = st.text_area(
            "Consulta SQL",
            value=SUGGESTED_QUERIES[selected_query_name],
            height=220,
        )

        if st.button("Executar consulta", type="primary", use_container_width=True):
            try:
                dataframe = run_query_as_dataframe(duckdb_connection, sql_query)
                st.session_state.last_query_result = dataframe
                st.success(f"Consulta executada com sucesso. {len(dataframe)} linha(s) retornada(s).")
            except Exception as exc:
                st.session_state.last_query_result = None
                st.error(f"Falha ao executar a consulta no DuckDB: {exc}")

        if st.session_state.last_query_result is not None:
            st.dataframe(st.session_state.last_query_result, use_container_width=True)

    with ref_col:
        st.markdown(
            """
            <div class="panel-card">
                <h3 style="margin-top:0; color:#24331f;">Referencia rapida</h3>
                <p class="mini-note">Views disponiveis no ambiente:</p>
                <div class="mini-note">• amostras_processo</div>
                <div class="mini-note">• resultados_qualidade</div>
                <div class="mini-note">• ocorrencias_laboratorio</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")
        st.code(
            "\n".join(
                [
                    "import duckdb",
                    "import pandas as pd",
                    "",
                    "con = duckdb.connect(':memory:')",
                    "df = con.execute(\"SELECT * FROM amostras_processo LIMIT 5\").df()",
                    "assert isinstance(df, pd.DataFrame)",
                ]
            ),
            language="python",
        )

with tab_chroma:
    st.markdown('<div class="section-label">Base Vetorial Local</div>', unsafe_allow_html=True)
    intro_col, config_col = st.columns([1.35, 1])
    with intro_col:
        st.markdown(
            """
            <div class="panel-card">
                <h3 style="margin-top:0; color:#24331f;">Gerenciador ChromaDB</h3>
                <p class="mini-note">Use esta area para indexar documentos de texto do laboratorio, consultar a base vetorial e validar se o embedding via Ollama esta respondendo.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with config_col:
        st.markdown(
            f"""
            <div class="panel-card">
                <h3 style="margin-top:0; color:#24331f;">Configuracao ativa</h3>
                <div class="mini-note">Colecao: <code>{settings.chroma_collection_name}</code></div>
                <div class="mini-note">Persistencia: <code>{settings.chroma_persist_dir}</code></div>
                <div class="mini-note">Ollama: <code>{settings.ollama_base_url}</code></div>
                <div class="mini-note">Embedding: <code>{settings.ollama_embedding_model}</code></div>
                <div class="mini-note">Timeout: <code>{settings.ollama_embedding_timeout}s</code></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    manage_col, query_col = st.columns([0.95, 1.25])

    with manage_col:
        st.subheader("Documentos")
        files = list_text_files(settings.documents_dir)
        if files:
            for file_path in files:
                st.caption(f"`{file_path.name}`")
        else:
            st.warning("Nenhum arquivo .txt ou .md encontrado para indexar.")

        if st.button("Indexar documentos no Chroma", type="primary", use_container_width=True):
            try:
                stats = index_documents(settings)
                st.success(
                    f"{stats['files']} arquivo(s) e {stats['chunks']} trecho(s) indexado(s). "
                    f"Total na colecao: {stats['collection_count']}."
                )
            except Exception as exc:
                st.error(
                    "Nao foi possivel indexar os documentos. Confirme se o Ollama esta acessivel "
                    f"em `{settings.ollama_base_url}`, se o modelo `{settings.ollama_embedding_model}` foi baixado "
                    f"e se o tempo de resposta cabe em `OLLAMA_EMBEDDING_TIMEOUT={settings.ollama_embedding_timeout}`."
                )
                with st.expander("Diagnostico tecnico"):
                    st.code(str(exc))

        if st.button("Recriar colecao", use_container_width=True):
            try:
                delete_collection(settings)
                st.success("Colecao removida. Execute a indexacao novamente para recriar.")
            except Exception as exc:
                st.error(f"Falha ao remover a colecao: {exc}")

        try:
            preview = preview_collection(settings)
            st.metric("Trechos na colecao", len(preview.get("ids", [])))
            with st.expander("Amostra da colecao"):
                st.json(preview)
        except Exception as exc:
            st.warning("A colecao ainda nao pode ser lida.")
            with st.expander("Diagnostico tecnico"):
                st.code(str(exc))

    with query_col:
        st.subheader("Consulta rapida")
        chroma_query = st.text_input(
            "Pergunta ou termo de busca",
            value="umidade do farelo de soja",
        )
        result_limit = st.slider("Quantidade de resultados", min_value=1, max_value=8, value=4)

        if st.button("Consultar Chroma", use_container_width=True):
            if not chroma_query.strip():
                st.warning("Digite uma consulta para pesquisar.")
            else:
                try:
                    matches = query_documents(settings, chroma_query.strip(), result_limit)
                    if not matches:
                        st.info("Nenhum resultado encontrado. Indexe os documentos primeiro.")
                    for match in matches:
                        metadata = match["metadata"] or {}
                        source_file = metadata.get("source_file", "fonte desconhecida")
                        distance = match["distance"]
                        score_label = f"distancia: {distance:.4f}" if isinstance(distance, float) else "distancia indisponivel"
                        with st.expander(f"{source_file} - {score_label}", expanded=True):
                            st.write(match["document"])
                            st.caption(f"ID: {match['id']}")
                except Exception as exc:
                    st.error(
                        "Nao foi possivel consultar o Chroma. Confirme se os documentos foram indexados "
                        "e se o Ollama esta respondendo."
                    )
                    with st.expander("Diagnostico tecnico"):
                        st.code(str(exc))
