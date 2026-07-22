# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter

from models import CheckRequest, CheckResponse, BulkCheckRequest, BulkCheckResponse
import storage

router = APIRouter(tags=["check"])


@router.post("/check", response_model=CheckResponse)
def check(req: CheckRequest):
    return storage.check_permission(req)


@router.post("/check/bulk", response_model=BulkCheckResponse)
def check_bulk(req: BulkCheckRequest):
    results = [storage.check_permission(c) for c in req.checks]
    return BulkCheckResponse(results=results)
