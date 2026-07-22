# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from typing import Optional
from fastapi import APIRouter, Query
from storage import search_documents, search_documents_scoped

router = APIRouter()


@router.get("/documents/search")
def search(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    caller: Optional[str] = Query(None),
    scope: int = Query(4, ge=1, le=4),
    top_k: int = Query(5, ge=1, le=50),
):
    """Full-text search across sections.

    When `caller` is provided, results are filtered by scope level:
      scope=1  caller's own internal docs only
      scope=2  project-visible docs the caller can access
      scope=3  all project + department + public docs
      scope=4  all docs (default, no filter)

    synopsis is indexed alongside content so synopsis matches rank equally.
    """
    if caller:
        return search_documents_scoped(q, caller=caller, scope=scope, top_k=top_k)
    return search_documents(q, limit=limit)
