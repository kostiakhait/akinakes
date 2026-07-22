# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Action API library for Akinakes agents.

Each sub-module exposes named functions that agents can call.
All functions accept `caller_email` so ACL can be enforced.
Raises PermissionDenied when the caller lacks the required rights.
"""
from __future__ import annotations


class PermissionDenied(Exception):
    """Raised when the caller lacks permission to perform the requested action."""
    def __init__(self, message: str = "Permission denied"):
        super().__init__(message)
        self.message = message
