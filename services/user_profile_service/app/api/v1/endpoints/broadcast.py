from __future__ import annotations

import logging

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import settings
from gatepass_entitlement import (
    ADMIN_BROADCAST_KEY,
    require_service_entitlement,
)
from gatepass_rbac import require_admin
from app.libs.http_handler import AsyncHttpHandler, get_http_handler
from app.repositories.broadcast import BroadcastRepository
from app.repositories.estate import EstateRepository
from app.repositories.user import UserRepository
from app.schemas.broadcast import (
    BroadcastCreateResponse,
    BroadcastDeleteResponse,
    BroadcastItem,
    BroadcastListResponse,
    BroadcastReadResponse,
    BroadcastUpdateResponse,
    CreateBroadcastRequest,
    DismissAllResponse,
    UnreadBroadcastCountResponse,
    UpdateBroadcastRequest,
    ViewerListResponse,
)
from app.services.auth import (
    auth_token_from_request,
    get_current_user,
    get_current_user_unverified,
)
from app.services.broadcast import BroadcastService

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_service(
    ahttp_client: AsyncHttpHandler = Depends(get_http_handler),
) -> BroadcastService:
    return BroadcastService(
        broadcast_repo=BroadcastRepository(ahttp_client),
        estate_repo=EstateRepository(ahttp_client),
        user_repo=UserRepository(ahttp_client),
        http_client=ahttp_client,
    )


@router.post("", status_code=201, response_model=BroadcastCreateResponse)
async def create_broadcast(
    request: CreateBroadcastRequest,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
    auth_token: str | None = Depends(auth_token_from_request),
):
    """Create and deliver a broadcast. Requires admin_broadcast."""
    await require_service_entitlement(
        settings.REVENUE_SERVICE_URL,
        estate_id=current_user.get("estate_id"),
        service_key=ADMIN_BROADCAST_KEY,
        auth_token=auth_token,
    )
    try:
        return await service.create_and_deliver(
            request,
            requester_id=str(current_user["id"]),
            requester_role=current_user["role"],
            requester_estate_id=(
                str(current_user["estate_id"])
                if current_user.get("estate_id")
                else None
            ),
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error creating broadcast")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/unread-count", response_model=UnreadBroadcastCountResponse)
async def unread_count(
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
) -> UnreadBroadcastCountResponse:
    """Count broadcasts visible to the current user that they haven't read."""
    estate_id = str(current_user.get("estate_id") or "")
    roles = [current_user["role"]]
    return await service.unread_count(
        user_id=str(current_user["id"]),
        estate_id=estate_id,
        roles=roles,
    )


@router.get("", response_model=BroadcastListResponse)
async def list_broadcasts(
    page: int = 1,
    limit: int = 20,
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
) -> BroadcastListResponse:
    """List broadcasts visible to the current user."""
    estate_id = str(current_user.get("estate_id") or "")
    roles = [current_user["role"]]
    return await service.list_for_user(
        user_id=str(current_user["id"]),
        estate_id=estate_id,
        roles=roles,
        page=page,
        limit=limit,
    )


@router.get("/admin", response_model=BroadcastListResponse)
async def admin_list_broadcasts(
    priority: Optional[str] = Query(
        default=None, description="Filter by priority (LOW, MEDIUM, HIGH)"
    ),
    category: Optional[str] = Query(
        default=None, description="Filter by category (BROADCAST, AD)"
    ),
    audience: Optional[list[str]] = Query(
        default=None, description="Filter by audience roles"
    ),
    search: Optional[str] = Query(
        default=None,
        description="Partial text search on title, message, category, audience",
    ),
    page: int = 1,
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
) -> BroadcastListResponse:
    """List all broadcasts for the estate (admin only, with filters)."""
    require_admin(
        current_user["role"],
        detail="Only admins can access this endpoint.",
    )
    estate_id = str(current_user.get("estate_id") or "")
    try:
        return await service.admin_list(
            estate_id=estate_id,
            priority=priority,
            category=category,
            audience=audience,
            search=search,
            page=page,
            limit=limit,
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error listing broadcasts (admin)")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/admin/{broadcast_id}", response_model=BroadcastItem)
async def admin_get_broadcast(
    broadcast_id: str,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
):
    """Get a single broadcast by ID (admin only, no audience scoping)."""
    require_admin(
        current_user["role"],
        detail="Only admins can access this endpoint.",
    )
    try:
        return await service.admin_get(
            broadcast_id,
            requester_estate_id=str(current_user.get("estate_id") or ""),
            requester_role=current_user["role"],
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error fetching broadcast (admin)")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{broadcast_id}", response_model=BroadcastItem)
async def get_broadcast(
    broadcast_id: str,
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
):
    """Get a single broadcast by ID (scoped to user's estate and role)."""
    try:
        return await service.get(
            broadcast_id,
            requester_estate_id=str(current_user.get("estate_id") or ""),
            requester_role=current_user["role"],
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error fetching broadcast")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{broadcast_id}/viewers",
    response_model=ViewerListResponse,
)
async def get_broadcast_viewers(
    broadcast_id: str,
    role: Optional[str] = Query(
        default=None, description="Filter viewers by role"
    ),
    search: Optional[str] = Query(
        default=None, description="Search by name or role"
    ),
    page: int = 1,
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
):
    """List users who have read a broadcast (admin only)."""
    require_admin(
        current_user["role"],
        detail="Only admins can view broadcast readers.",
    )
    try:
        return await service.get_viewers(
            broadcast_id,
            requester_estate_id=(str(current_user.get("estate_id") or "")),
            requester_role=current_user["role"],
            role=role,
            search=search,
            page=page,
            limit=limit,
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error fetching viewers")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{broadcast_id}/read",
    status_code=200,
    response_model=BroadcastReadResponse,
)
async def mark_broadcast_read(
    broadcast_id: str,
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
):
    """Mark a broadcast as read for the current user."""
    return await service.mark_read(
        broadcast_id=broadcast_id,
        user_id=str(current_user["id"]),
        requester_estate_id=str(current_user.get("estate_id") or ""),
        requester_role=current_user["role"],
    )


@router.post(
    "/{broadcast_id}/dismiss",
    status_code=200,
    response_model=BroadcastReadResponse,
)
async def dismiss_broadcast(
    broadcast_id: str,
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
):
    """Dismiss a BROADCAST-category broadcast for the current user."""
    try:
        return await service.dismiss(
            broadcast_id=broadcast_id,
            user_id=str(current_user["id"]),
            requester_estate_id=str(current_user.get("estate_id") or ""),
            requester_role=current_user["role"],
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error dismissing broadcast")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/dismiss-all", status_code=200, response_model=DismissAllResponse
)
async def dismiss_all_broadcasts(
    current_user: dict = Depends(get_current_user_unverified),
    service: BroadcastService = Depends(_get_service),
):
    """Dismiss all BROADCAST-category broadcasts for the current user."""
    estate_id = str(current_user.get("estate_id") or "")
    try:
        return await service.dismiss_all(
            user_id=str(current_user["id"]), estate_id=estate_id
        )
    except Exception:
        logger.exception("Unexpected error dismissing all broadcasts")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.patch("/{broadcast_id}", response_model=BroadcastUpdateResponse)
async def update_broadcast(
    broadcast_id: str,
    payload: UpdateBroadcastRequest,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
):
    """Update a broadcast (sender or root only)."""
    try:
        return await service.update(
            broadcast_id,
            payload,
            requester_id=str(current_user["id"]),
            requester_role=current_user["role"],
            requester_estate_id=str(current_user.get("estate_id") or ""),
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error updating broadcast")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete(
    "/{broadcast_id}",
    status_code=200,
    response_model=BroadcastDeleteResponse,
)
async def delete_broadcast(
    broadcast_id: str,
    current_user: dict = Depends(get_current_user),
    service: BroadcastService = Depends(_get_service),
):
    """Delete a broadcast (sender or root only)."""
    try:
        return await service.delete(
            broadcast_id,
            requester_id=str(current_user["id"]),
            requester_role=current_user["role"],
            requester_estate_id=str(current_user.get("estate_id") or ""),
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error deleting broadcast")
        raise HTTPException(status_code=500, detail="Internal server error")
