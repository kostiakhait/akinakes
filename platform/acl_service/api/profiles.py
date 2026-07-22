# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException
from typing import List, Optional

from models import Profile, ProfileCreate, SubjectProfile, SubjectProfileAssign
import storage

router = APIRouter(tags=["profiles"])


@router.get("/profiles", response_model=List[Profile])
def list_profiles():
    return storage.list_profiles()


@router.post("/profiles", response_model=Profile, status_code=201)
def create_profile(req: ProfileCreate):
    if storage.get_profile(req.name):
        raise HTTPException(409, f"Profile '{req.name}' already exists")
    return storage.create_profile(req)


@router.get("/subjects/{uid}/profiles", response_model=List[SubjectProfile])
def list_subject_profiles(uid: str):
    return storage.list_subject_profiles(uid)


@router.post("/subjects/{uid}/profiles", response_model=SubjectProfile, status_code=201)
def assign_profile(uid: str, req: SubjectProfileAssign):
    if not storage.get_profile(req.profile_name):
        raise HTTPException(404, f"Profile '{req.profile_name}' not found")
    return storage.assign_profile(uid, req)


@router.delete("/subjects/{uid}/profiles/{profile_name}", status_code=204)
def revoke_profile(
    uid: str,
    profile_name: str,
    scope_type: str = "global",
    scope_id: Optional[str] = None,
):
    if not storage.revoke_profile(uid, profile_name, scope_type, scope_id):
        raise HTTPException(404, "Profile assignment not found")
