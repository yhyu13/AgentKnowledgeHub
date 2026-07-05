from __future__ import annotations

import hashlib
from dataclasses import dataclass

from agents.doc_parser_agent import DocType, DocumentChunk
from agents.knowledge_extract_agent import Entity, ExtractionResult


def doc_id_for(file_path: str) -> str:
    return hashlib.sha256(file_path.encode()).hexdigest()[:16]


@dataclass
class ParsedFile:
    file_path: str
    chunks: list[DocumentChunk]


class FakeParser:
    def __init__(self, fail_on: set[str] | None = None) -> None:
        self.fail_on = fail_on or set()
        self.parsed: list[ParsedFile] = []

    async def parse(self, file_path: str) -> list[DocumentChunk]:
        if file_path in self.fail_on:
            raise RuntimeError(f"parse failed for {file_path}")

        chunk = DocumentChunk(
            content=f"content from {file_path}",
            doc_id=doc_id_for(file_path),
            chunk_index=0,
            doc_type=DocType.TEXT,
            metadata={"source": file_path},
        )
        chunks = [chunk]
        self.parsed.append(ParsedFile(file_path=file_path, chunks=chunks))
        return chunks


class FakeVectorStore:
    def __init__(self) -> None:
        self.added_batches: list[list[DocumentChunk]] = []
        self.deleted_doc_ids: list[str] = []

    async def add_chunks(self, chunks: list[DocumentChunk]) -> int:
        self.added_batches.append(list(chunks))
        return len(chunks)

    async def delete_by_doc_id(self, doc_id: str) -> int:
        self.deleted_doc_ids.append(doc_id)
        return 2


class FakeExtractor:
    async def extract(self, chunks: list[DocumentChunk]) -> list[ExtractionResult]:
        return [
            ExtractionResult(
                entities=[Entity(name=f"entity-{chunk.chunk_id}", type="Concept")],
                relations=[],
                events=[],
                source_chunk_id=chunk.chunk_id,
            )
            for chunk in chunks
        ]


class FakeGraph:
    def __init__(self) -> None:
        self.upserted_entities: list[tuple[Entity, int]] = []
        self.relations = []
        self.deleted_sources: list[str] = []

    async def upsert_entity(self, entity: Entity, version: int = 1, source: str = "") -> None:
        self.upserted_entities.append((entity, version))

    async def add_relation(self, relation, source: str = "") -> None:
        self.relations.append((relation, source))

    async def delete_by_source(self, source: str) -> int:
        self.deleted_sources.append(source)
        return 1
