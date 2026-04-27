import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    flowise_api_url: str
    flowise_bearer_token: str
    request_timeout: int
    streamlit_title: str
    streamlit_subtitle: str
    duckdb_path: str
    sample_data_dir: str
    documents_dir: str
    chroma_persist_dir: str
    chroma_collection_name: str
    ollama_base_url: str
    ollama_embedding_model: str
    ollama_embedding_timeout: int


def _resolve_path(path_value: str) -> str:
    path = Path(path_value)
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path.resolve())


def _safe_int_from_env(name: str, default: int) -> int:
    value = os.getenv(name, str(default))
    try:
        parsed = int(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def get_settings() -> Settings:
    return Settings(
        flowise_api_url=os.getenv(
            "FLOWISE_API_URL",
            "http://host.docker.internal:3000/api/v1/prediction/SEU_CHATFLOW_ID",
        ),
        flowise_bearer_token=os.getenv(
            "FLOWISE_BEARER_TOKEN",
            "INSIRA_SEU_TOKEN_AQUI",
        ),
        request_timeout=_safe_int_from_env("REQUEST_TIMEOUT", 60),
        streamlit_title=os.getenv("STREAMLIT_TITLE", "Lab Insights Soja"),
        streamlit_subtitle=os.getenv(
            "STREAMLIT_SUBTITLE",
            "Cockpit conversacional para o laboratorio industrial da extracao de oleo de soja.",
        ),
        duckdb_path=_resolve_path(
            os.getenv("DUCKDB_PATH", str(Path("data") / "lab_demo.duckdb"))
        ),
        sample_data_dir=_resolve_path(
            os.getenv(
                "SAMPLE_DATA_DIR",
                str(Path("data") / "mock_lab"),
            )
        ),
        documents_dir=_resolve_path(
            os.getenv(
                "DOCUMENTS_DIR",
                str(Path("data") / "mock_lab" / "documentos"),
            )
        ),
        chroma_persist_dir=_resolve_path(
            os.getenv(
                "CHROMA_PERSIST_DIR",
                str(Path("data") / "chroma"),
            )
        ),
        chroma_collection_name=os.getenv(
            "CHROMA_COLLECTION_NAME",
            "laboratorio_industrial_docs",
        ),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        ollama_embedding_model=os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"),
        ollama_embedding_timeout=_safe_int_from_env("OLLAMA_EMBEDDING_TIMEOUT", 300),
    )
