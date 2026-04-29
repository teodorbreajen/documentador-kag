"""
Knowledge Module - KAG/OpenSPG Integration.

This module provides Knowledge Augmented Generation capabilities
for the documentador project.

Usage:
    from app.knowledge import get_knowledge_router
    app.include_router(get_knowledge_router())
"""

from app.knowledge.config import get_settings
from app.knowledge.routers.knowledge import get_knowledge_router

__all__ = [
    "get_knowledge_router",
    "get_settings",
]
