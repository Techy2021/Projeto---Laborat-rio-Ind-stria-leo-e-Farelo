from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent

import duckdb
import pandas as pd
import streamlit as st

from config import Settings


TABLE_FILE_PATTERNS = {
    "amostras_processo": "pedidos_exames.csv",
    "resultados_qualidade": "resultados_exames.csv",
    "ocorrencias_laboratorio": "atendimentos_suporte.csv",
}


DUCKDB_TABLE_DESCRIPTIONS = {
    "amostras_processo": "Amostras coletadas ao longo da extracao e do refino do oleo de soja.",
    "resultados_qualidade": "Resultados analiticos e status de conformidade dos lotes industriais.",
    "ocorrencias_laboratorio": "Ocorrencias operacionais, de processo e de laboratorio industrial.",
}


SUGGESTED_QUERIES = {
    "Amostras por status de analise": dedent(
        """
        SELECT status_analise, COUNT(*) AS total
        FROM amostras_processo
        GROUP BY status_analise
        ORDER BY total DESC;
        """
    ).strip(),
    "Parametros com maior turnaround medio": dedent(
        """
        SELECT
            parametro,
            ROUND(AVG(turnaround_horas), 2) AS turnaround_medio_horas,
            COUNT(*) AS total_resultados
        FROM resultados_qualidade
        GROUP BY parametro
        ORDER BY turnaround_medio_horas DESC, total_resultados DESC
        LIMIT 10;
        """
    ).strip(),
    "Ocorrencias criticas em aberto": dedent(
        """
        SELECT
            ocorrencia_id,
            setor_solicitante,
            categoria,
            prioridade,
            status,
            responsavel,
            impacto
        FROM ocorrencias_laboratorio
        WHERE prioridade IN ('Alta', 'Critica') AND status <> 'Resolvido'
        ORDER BY ocorrencia_id;
        """
    ).strip(),
}


@dataclass(frozen=True)
class DataChatResponse:
    answer: str
    sql: str
    dataframe: pd.DataFrame
    source: str = "duckdb"


def ensure_data_directory(path: str) -> Path:
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _to_sql_string(path: Path) -> str:
    return str(path).replace("\\", "/").replace("'", "''")


@st.cache_resource(show_spinner=False)
def get_duckdb_connection(settings: Settings) -> duckdb.DuckDBPyConnection:
    data_directory = ensure_data_directory(settings.sample_data_dir)
    connection = duckdb.connect(":memory:")

    for table_name, file_name in TABLE_FILE_PATTERNS.items():
        file_path = data_directory / file_name
        connection.execute(f"DROP TABLE IF EXISTS {table_name}")
        connection.execute(f"DROP VIEW IF EXISTS {table_name}")
        connection.execute(
            f"""
            CREATE VIEW {table_name} AS
            SELECT *
            FROM read_csv_auto('{_to_sql_string(file_path)}', HEADER=TRUE, SAMPLE_SIZE=-1);
            """
        )

    return connection


def run_query_as_dataframe(
    connection: duckdb.DuckDBPyConnection, query: str
) -> pd.DataFrame:
    return connection.execute(query).df()


def load_table_preview(
    connection: duckdb.DuckDBPyConnection, table_name: str, limit: int = 10
) -> pd.DataFrame:
    return run_query_as_dataframe(connection, f"SELECT * FROM {table_name} LIMIT {limit}")


def load_table_metrics(connection: duckdb.DuckDBPyConnection) -> dict[str, int]:
    metrics: dict[str, int] = {}
    for table_name in TABLE_FILE_PATTERNS:
        result = connection.execute(f"SELECT COUNT(*) AS total FROM {table_name}").fetchone()
        metrics[table_name] = int(result[0]) if result else 0
    return metrics


def _normalize_question(question: str) -> str:
    normalized = unicodedata.normalize("NFKD", question)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    return ascii_only.lower().strip()


def _format_list(values: list[str]) -> str:
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    return ", ".join(values[:-1]) + f" e {values[-1]}"


def _latest_operational_day(connection: duckdb.DuckDBPyConnection) -> str:
    result = connection.execute(
        """
        SELECT CAST(MAX(CAST(data_coleta AS DATE)) AS VARCHAR)
        FROM amostras_processo
        """
    ).fetchone()
    return str(result[0]) if result and result[0] else ""


def try_answer_data_question(
    connection: duckdb.DuckDBPyConnection, question: str
) -> DataChatResponse | None:
    normalized = _normalize_question(question)
    if not normalized:
        return None

    lot_match = re.search(r"lot-[a-z]{2}-\d{6}-\d{2}", normalized)
    latest_day = _latest_operational_day(connection)

    if any(term in normalized for term in ["o que esta sendo processado", "o que esta em processo", "processado hoje", "em processamento hoje", "hoje"]):
        sql = f"""
        WITH dia_atual AS (
            SELECT DATE '{latest_day}' AS dia_ref
        )
        SELECT
            amostra_id,
            lote_id,
            planta,
            etapa_processo,
            produto,
            tipo_analise,
            status_analise,
            prioridade
        FROM amostras_processo, dia_atual
        WHERE CAST(data_coleta AS DATE) = dia_ref
        ORDER BY
            CASE status_analise
                WHEN 'Em analise' THEN 1
                WHEN 'Pendente' THEN 2
                WHEN 'Concluida' THEN 3
                ELSE 4
            END,
            prioridade DESC,
            data_coleta;
        """.strip()
        dataframe = run_query_as_dataframe(connection, sql)
        if dataframe.empty:
            return None
        active = dataframe[dataframe["status_analise"].isin(["Em analise", "Pendente"])]
        plants = sorted(dataframe["planta"].unique().tolist())
        answer = (
            f"No dia operacional mais recente ({latest_day}), encontrei {len(dataframe)} amostras "
            f"registradas em {_format_list(plants)}. Dessas, {len(active)} ainda estao em fluxo "
            f"(`Em analise` ou `Pendente`)."
        )
        return DataChatResponse(answer=answer, sql=sql, dataframe=dataframe)

    if any(term in normalized for term in ["ocorrencia", "ocorrencias", "desvio", "desvios", "prioridade", "em aberto", "abertas"]):
        sql = """
        SELECT
            ocorrencia_id,
            planta,
            setor_solicitante,
            categoria,
            prioridade,
            status,
            responsavel,
            impacto
        FROM ocorrencias_laboratorio
        WHERE status <> 'Resolvido'
        ORDER BY
            CASE prioridade
                WHEN 'Critica' THEN 1
                WHEN 'Alta' THEN 2
                WHEN 'Media' THEN 3
                ELSE 4
            END,
            aberto_em;
        """.strip()
        dataframe = run_query_as_dataframe(connection, sql)
        if dataframe.empty:
            return DataChatResponse(
                answer="Nao encontrei ocorrencias em aberto no momento.",
                sql=sql,
                dataframe=dataframe,
            )
        critical = int((dataframe["prioridade"] == "Critica").sum())
        high = int((dataframe["prioridade"] == "Alta").sum())
        answer = (
            f"Existem {len(dataframe)} ocorrencias em aberto. As prioridades mais sensiveis sao "
            f"{critical} critica(s) e {high} alta(s), que devem entrar primeiro na triagem."
        )
        return DataChatResponse(answer=answer, sql=sql, dataframe=dataframe)

    if any(term in normalized for term in ["nao conforme", "nao conformidade", "fora da especificacao", "fora da faixa", "resultado", "resultados"]) and any(
        term in normalized for term in ["lote", "qualidade", "impact", "impacto", "conforme", "desvio", "nao conforme", "resultado"]
    ):
        sql = """
        SELECT
            resultado_id,
            lote_id,
            produto,
            parametro,
            resultado,
            unidade_medida,
            faixa_especificacao,
            observacao
        FROM resultados_qualidade
        WHERE status_conformidade = 'Nao conforme'
        ORDER BY data_liberacao DESC;
        """.strip()
        dataframe = run_query_as_dataframe(connection, sql)
        if dataframe.empty:
            return DataChatResponse(
                answer="Nao encontrei resultados nao conformes nos dados atuais.",
                sql=sql,
                dataframe=dataframe,
            )
        lots = sorted(dataframe["lote_id"].unique().tolist())
        answer = (
            f"Ha {len(dataframe)} resultado(s) nao conforme(s), ligados aos lotes "
            f"{_format_list(lots)}. Os principais pontos de atencao estao descritos no campo `observacao`."
        )
        return DataChatResponse(answer=answer, sql=sql, dataframe=dataframe)

    if any(term in normalized for term in ["pendente", "em analise", "amostras", "amostra"]) and any(
        term in normalized for term in ["quais", "lista", "mostre", "mostrar", "ha", "existem"]
    ):
        sql = """
        SELECT
            amostra_id,
            lote_id,
            planta,
            etapa_processo,
            produto,
            status_analise,
            prioridade
        FROM amostras_processo
        WHERE status_analise IN ('Em analise', 'Pendente')
        ORDER BY
            CASE status_analise
                WHEN 'Em analise' THEN 1
                ELSE 2
            END,
            prioridade DESC,
            data_coleta;
        """.strip()
        dataframe = run_query_as_dataframe(connection, sql)
        answer = (
            f"Encontrei {len(dataframe)} amostras ainda abertas entre `Em analise` e `Pendente`."
            if not dataframe.empty
            else "Nao encontrei amostras pendentes ou em analise."
        )
        return DataChatResponse(answer=answer, sql=sql, dataframe=dataframe)

    if lot_match:
        lot_id = lot_match.group(0).upper()
        sql = f"""
        SELECT
            a.lote_id,
            a.planta,
            a.etapa_processo,
            a.produto,
            a.status_analise,
            r.parametro,
            r.resultado,
            r.unidade_medida,
            r.status_conformidade
        FROM amostras_processo a
        LEFT JOIN resultados_qualidade r
            ON a.amostra_id = r.amostra_id
        WHERE a.lote_id = '{lot_id}'
        ORDER BY a.data_coleta, r.data_liberacao;
        """.strip()
        dataframe = run_query_as_dataframe(connection, sql)
        if dataframe.empty:
            return DataChatResponse(
                answer=f"Nao encontrei registros para o lote `{lot_id}`.",
                sql=sql,
                dataframe=dataframe,
            )
        nonconforming = int((dataframe["status_conformidade"] == "Nao conforme").sum())
        answer = (
            f"O lote `{lot_id}` possui {len(dataframe)} registro(s) combinando amostras e resultados. "
            f"Ha {nonconforming} ponto(s) marcado(s) como `Nao conforme`."
        )
        return DataChatResponse(answer=answer, sql=sql, dataframe=dataframe)

    return None
