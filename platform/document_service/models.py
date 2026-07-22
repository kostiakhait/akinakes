# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from uuid import uuid4
from datetime import datetime

VALID_FORMATS = {"text", "markdown", "docx", "xlsx", "html", "json", "pdf", "code"}
VALID_PRIORITIES = {"low", "normal", "high", "critical"}
VALID_VISIBILITIES = {"internal", "department", "project", "public"}


VALID_SECTION_TYPES = {"раздел", "глава", "секция", "параграф", "section"}

class Section(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    content: str = ""
    content_type: str = "text"          # text | table | json_node
    table_data: Optional[List[List[Any]]] = None
    order: int = 1
    section_type: str = "section"       # раздел | глава | секция | параграф | section
    parent_section_id: Optional[str] = None  # nesting within a document
    locked_by: Optional[str] = None
    # Phase 29 — per-section synopsis
    synopsis: Optional[str] = None
    content_hash: Optional[str] = None   # sha256 of current content
    synopsis_hash: Optional[str] = None  # content_hash value when synopsis was last generated
    # Phase 33 — code document type
    language: str = "plaintext"          # monaco language id (python, javascript, …)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentAccess(BaseModel):
    owner: str = "user"
    readers: List[str] = []   # uid or role strings; empty = inherit from visibility
    writers: List[str] = []


class Document(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    type: str
    format: str = "markdown"            # text | markdown | docx | xlsx | html | json | pdf
    title: str
    project_id: Optional[str] = None
    parent_id: Optional[str] = None     # parent document for hierarchy
    created_by: str = "user"
    sections: List[Section] = []
    tags: List[str] = []
    priority: str = "normal"            # low | normal | high | critical
    visibility: str = "project"         # internal | department | project | public
    access: DocumentAccess = Field(default_factory=DocumentAccess)
    # Generated and maintained by DocumentMaintainerAgent (Phase 4)
    description: Optional[str] = None
    synopsis: Optional[str] = None
    plan: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentVersion(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    document_id: str
    version_num: int
    snapshot: dict
    chain_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Edit(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    document_id: str
    section_id: str
    author_uid: str = "agent"
    type: str = "suggestion"  # suggestion | accepted | rejected | direct
    content: str
    chain_id: Optional[str] = None
    approved_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ProjectDocumentBinding(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    project_id: str
    doc_id: str
    is_external: bool = False
    chain_id: Optional[str] = None
    added_at: datetime = Field(default_factory=datetime.utcnow)
    removed_at: Optional[datetime] = None


# ── Request models ─────────────────────────────────────────────────────────────

class CreateDocumentRequest(BaseModel):
    type: str
    title: str
    format: str = "markdown"
    project_id: Optional[str] = None
    parent_id: Optional[str] = None
    created_by: str = "user"
    section_titles: Optional[List[str]] = None
    tags: List[str] = []
    priority: str = "normal"
    visibility: str = "project"
    access: Optional[DocumentAccess] = None


class CreateSectionRequest(BaseModel):
    title: str
    content: str = ""
    content_type: str = "text"
    table_data: Optional[List[List[Any]]] = None
    order: int = 1
    section_type: str = "section"
    parent_section_id: Optional[str] = None


class PatchSectionRequest(BaseModel):
    content: Optional[str] = None
    table_data: Optional[List[List[Any]]] = None
    language: Optional[str] = None
    agent_uid: Optional[str] = None
    chain_id: Optional[str] = None


class PatchSectionSynopsisRequest(BaseModel):
    synopsis: str
    synopsis_hash: str  # sha256 of the content that was used to generate this synopsis


class CreateEditRequest(BaseModel):
    section_id: str
    content: str
    type: str = "suggestion"
    author_uid: str = "agent"
    chain_id: Optional[str] = None


class LockSectionRequest(BaseModel):
    agent_uid: str


class AddTagRequest(BaseModel):
    tag: str


class BindDocumentRequest(BaseModel):
    doc_id: str
    is_external: bool = False
    chain_id: Optional[str] = None
