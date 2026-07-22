# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator

OBJECT_TYPES = {"workspace", "project", "bureau", "room", "document", "binding", "skill", "agent"}
OPERATIONS   = {"read", "write", "delete", "use", "create", "deploy", "manage_acl", "admin"}
EFFECTS      = {"allow", "deny"}
SCOPE_TYPES  = {"global", "project", "bureau"}


class ACLRule(BaseModel):
    subject_uid: str
    object_type: str
    object_id:   str
    operation:   str
    effect:      str
    set_by:      str
    updated_at:  datetime


class RuleCreate(BaseModel):
    subject_uid: str
    object_type: str
    object_id:   str
    operation:   str
    effect:      str
    set_by:      str

    @field_validator("object_type")
    @classmethod
    def _check_object_type(cls, v: str) -> str:
        if v not in OBJECT_TYPES:
            raise ValueError(f"object_type must be one of {OBJECT_TYPES}")
        return v

    @field_validator("operation")
    @classmethod
    def _check_operation(cls, v: str) -> str:
        if v not in OPERATIONS:
            raise ValueError(f"operation must be one of {OPERATIONS}")
        return v

    @field_validator("effect")
    @classmethod
    def _check_effect(cls, v: str) -> str:
        if v not in EFFECTS:
            raise ValueError(f"effect must be one of {EFFECTS}")
        return v


class RuleKey(BaseModel):
    subject_uid: str
    object_type: str
    object_id:   str
    operation:   str


class Ancestor(BaseModel):
    """One step up the object hierarchy, ordered nearest → root."""
    object_type: str
    object_id:   str


class CheckRequest(BaseModel):
    subject_uid:      str
    object_type:      str
    object_id:        str
    operation:        str
    object_ancestors: List[Ancestor] = []


class CheckResponse(BaseModel):
    allowed: bool
    reason:  str


class BulkCheckRequest(BaseModel):
    checks: List[CheckRequest]


class BulkCheckResponse(BaseModel):
    results: List[CheckResponse]


class ProfileRule(BaseModel):
    """Template rule inside a profile (no specific object_id; '*' means any type/op)."""
    object_type: str  # specific type or "*"
    operation:   str  # specific operation or "*"
    effect:      str  # allow | deny


class Profile(BaseModel):
    name:       str
    scope_type: str
    description: str = ""
    rules:      List[ProfileRule]


class ProfileCreate(BaseModel):
    name:       str
    scope_type: str
    description: str = ""
    rules:      List[ProfileRule]

    @field_validator("scope_type")
    @classmethod
    def _check_scope(cls, v: str) -> str:
        if v not in SCOPE_TYPES:
            raise ValueError(f"scope_type must be one of {SCOPE_TYPES}")
        return v


class SubjectProfileAssign(BaseModel):
    profile_name: str
    scope_type:   str
    scope_id:     Optional[str] = None
    granted_by:   str


class SubjectProfile(BaseModel):
    subject_uid:  str
    profile_name: str
    scope_type:   str
    scope_id:     Optional[str]
    granted_by:   str
    created_at:   datetime
