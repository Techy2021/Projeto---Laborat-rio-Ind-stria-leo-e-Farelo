from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import chromadb
import streamlit as st
from typing import Any

from config import Settings

try:
    from chromadb.utils.embedding_functions.ollama_embedding_function import (
        OllamaEmbeddingFunction,
    )
except ImportError:
    from chromadb.utils.embedding_functions import OllamaEmbeddingFunction


SUPPORTED_TEXT_EXTENSIONS = {".md", ".txt"}


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str | int]


def ensure_directory(path_value: str) -> Path:
    directory = Path(path_value)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _build_embedding_function(settings: Settings) -> OllamaEmbeddingFunction:
    return OllamaEmbeddingFunction(
        url=settings.ollama_base_url,
        model_name=settings.ollama_embedding_model,
        timeout=settings.ollama_embedding_timeout,
    )


@st.cache_resource(show_spinner=False)
def get_chroma_collection(settings: Settings) -> Any:
    chroma_path = ensure_directory(settings.chroma_persist_dir)
    client = chromadb.PersistentClient(path=str(chroma_path))
    return client.get_or_create_collection(
        name=settings.chroma_collection_name,
        embedding_function=_build_embedding_function(settings),
        metadata={"hnsw:space": "cosine"},
    )


def _is_missing_collection_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return "collection" in message and "does not exist" in message


def _reset_collection_cache() -> None:
    get_chroma_collection.clear()


def _get_recovered_collection(settings: Settings, exc: Exception) -> Any:
    if not _is_missing_collection_error(exc):
        raise exc
    _reset_collection_cache()
    return get_chroma_collection(settings)


def list_text_files(documents_dir: str) -> list[Path]:
    directory = ensure_directory(documents_dir)
    files: list[Path] = []
    for extension in sorted(SUPPORTED_TEXT_EXTENSIONS):
        files.extend(directory.rglob(f"*{extension}"))
    return sorted(files)


def _chunk_text(text: str, chunk_size: int = 900, overlap: int = 160) -> list[str]:
    clean_text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not clean_text:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(clean_text):
        end = min(start + chunk_size, len(clean_text))
        chunk = clean_text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(clean_text):
            break
        start = max(0, end - overlap)
    return chunks


def build_chunks(file_path: Path, base_dir: Path) -> list[DocumentChunk]:
    text = file_path.read_text(encoding="utf-8")
    relative_path = file_path.relative_to(base_dir).as_posix()
    digest = hashlib.sha1(relative_path.encode("utf-8")).hexdigest()[:12]

    chunks: list[DocumentChunk] = []
    for index, chunk_text in enumerate(_chunk_text(text)):
        chunks.append(
            DocumentChunk(
                chunk_id=f"{digest}-{index}",
                text=chunk_text,
                metadata={
                    "source_file": relative_path,
                    "document_title": file_path.stem.replace("_", " ").title(),
                    "chunk_index": index,
                },
            )
        )
    return chunks


def index_documents(settings: Settings) -> dict[str, int]:
    collection = get_chroma_collection(settings)
    documents_dir = ensure_directory(settings.documents_dir)
    all_chunks: list[DocumentChunk] = []

    for file_path in list_text_files(str(documents_dir)):
        all_chunks.extend(build_chunks(file_path, documents_dir))

    if not all_chunks:
        return {"files": 0, "chunks": 0, "collection_count": collection.count()}

    try:
        collection.upsert(
            ids=[chunk.chunk_id for chunk in all_chunks],
            documents=[chunk.text for chunk in all_chunks],
            metadatas=[chunk.metadata for chunk in all_chunks],
        )
    except Exception as exc:
        collection = _get_recovered_collection(settings, exc)
        collection.upsert(
            ids=[chunk.chunk_id for chunk in all_chunks],
            documents=[chunk.text for chunk in all_chunks],
            metadatas=[chunk.metadata for chunk in all_chunks],
        )

    return {
        "files": len(list_text_files(str(documents_dir))),
        "chunks": len(all_chunks),
        "collection_count": collection.count(),
    }


def query_documents(settings: Settings, query: str, n_results: int = 5) -> list[dict[str, object]]:
    collection = get_chroma_collection(settings)
    try:
        result = collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        collection = _get_recovered_collection(settings, exc)
        result = collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    ids = result.get("ids", [[]])[0]

    matches: list[dict[str, object]] = []
    for index, document in enumerate(documents):
        matches.append(
            {
                "id": ids[index] if index < len(ids) else "",
                "document": document,
                "metadata": metadatas[index] if index < len(metadatas) else {},
                "distance": distances[index] if index < len(distances) else None,
            }
        )
    return matches


def preview_collection(settings: Settings, limit: int = 10) -> dict[str, object]:
    collection = get_chroma_collection(settings)
    try:
        return collection.get(limit=limit, include=["documents", "metadatas"])
    except Exception as exc:
        collection = _get_recovered_collection(settings, exc)
        return collection.get(limit=limit, include=["documents", "metadatas"])


def delete_collection(settings: Settings) -> None:
    chroma_path = ensure_directory(settings.chroma_persist_dir)
    client = chromadb.PersistentClient(path=str(chroma_path))
    try:
        client.delete_collection(settings.chroma_collection_name)
    finally:
        _reset_collection_cache()
