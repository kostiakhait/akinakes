# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException
from typing import List, Optional

from models import ACLRule, RuleCreate, RuleKey
import storage

router = APIRouter(prefix="/rules", tags=["rules"])


@router.post("", response_model=ACLRule, status_code=201)
def upsert_rule(req: RuleCreate):
    return storage.upsert_rule(req)


@router.delete("", status_code=204)
def delete_rule(req: RuleKey):
    if not storage.delete_rule(req):
        raise HTTPException(404, "Rule not found")


@router.get("", response_model=List[ACLRule])
def list_rules(
    subject: Optional[str] = None,
    object_type: Optional[str] = None,
    object_id: Optional[str] = None,
):
    return storage.list_rules(subject, object_type, object_id)
