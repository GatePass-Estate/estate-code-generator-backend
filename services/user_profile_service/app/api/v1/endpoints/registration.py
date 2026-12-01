import logging
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
)
from gatepass_rbac import require_roles

from app.core.config import settings
from app.libs.http_handler import AsyncHttpHandler, get_http_handler
from app.libs.notify import fire_notify
from app.repositories.registration_link import (
    RegistrationLinkRepository,
)
from app.repositories.pending_registration import (
    PendingRegistrationRepository,
)
from app.repositories.estate import EstateRepository
from app.repositories.user import UserRepository
from app.schemas.registration import (
    ApplyRegistrationRequest,
    ApplyRegistrationResponse,
    GenerateLinkRequest,
    GenerateLinkResponse,
    PendingRegistrationListResponse,
    PendingRegistrationResponse,
    RegistrationLinkListResponse,
    RegistrationStatus,
    ValidateLinkResponse,
)
from app.schemas.user import RegisterUserResponse
from app.services.auth import (
    auth_token_from_request,
    get_current_user,
)
from app.services.registration import RegistrationService

logger = logging.getLogger(__name__)

router = APIRouter()


def get_registration_service(
    ahttp_client: AsyncHttpHandler = Depends(get_http_handler),
) -> RegistrationService:
    return RegistrationService(
        link_repository=RegistrationLinkRepository(ahttp_client),
        pending_repository=PendingRegistrationRepository(ahttp_client),
        user_repository=UserRepository(ahttp_client),
        estate_repository=EstateRepository(ahttp_client),
    )


def _resolve_estate_id(
    current_user: dict,
    estate_id: str | None = None,
) -> str:
    """
    Resolve estate_id: root can specify any estate_id,
    non-root defaults to their own estate.
    """
    if current_user["role"] == "root":
        if not estate_id:
            raise HTTPException(
                status_code=400,
                detail="Root users must specify an estate_id",
            )
        return estate_id

    user_estate = current_user.get("estate_id")
    if not user_estate:
        raise HTTPException(
            status_code=400,
            detail="No estate associated with this user",
        )
    return str(user_estate)


# --- Registration Links (primary_admin, root) ---


@router.post(
    "/link",
    response_model=GenerateLinkResponse,
    description="Generate a registration link for the estate",
)
async def generate_link(
    request: GenerateLinkRequest,
    estate_id: str | None = Query(
        default=None,
        description="Estate ID (required for root users)",
    ),
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("primary_admin", "root"),
        detail="Only primary admins can generate " "registration links.",
    )

    resolved_estate_id = _resolve_estate_id(current_user, estate_id)

    return await service.generate_link(
        estate_id=resolved_estate_id,
        created_by=str(current_user["id"]),
        request=request,
    )


@router.get(
    "/link",
    response_model=RegistrationLinkListResponse,
    description="List active registration links for the estate",
)
async def list_links(
    estate_id: str | None = Query(
        default=None,
        description="Estate ID (required for root users)",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, le=100),
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("primary_admin", "root"),
        detail="Only primary admins can view " "registration links.",
    )

    resolved_estate_id = _resolve_estate_id(current_user, estate_id)

    return await service.list_links(
        estate_id=resolved_estate_id, page=page, limit=limit
    )


@router.delete(
    "/link/{link_id}",
    description="Revoke a registration link",
)
async def revoke_link(
    link_id: str,
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("primary_admin", "root"),
        detail="Only primary admins can revoke " "registration links.",
    )

    await service.revoke_link(link_id)
    return {"revoked": True}


# --- Public Validate + Apply ---


@router.get(
    "/validate",
    response_model=ValidateLinkResponse,
    description="Validate a registration link token (public)",
)
async def validate_link(
    token: str = Query(..., description="Registration link token"),
    service: RegistrationService = Depends(get_registration_service),
):
    return await service.validate_link(token)


@router.post(
    "/apply",
    response_model=ApplyRegistrationResponse,
    description="Submit a self-registration application (public)",
)
async def apply_registration(
    request: ApplyRegistrationRequest,
    background_tasks: BackgroundTasks,
    service: RegistrationService = Depends(get_registration_service),
):
    result = await service.apply(request)

    # Notify estate admins (push + in-app) about new registration
    pending = await service.get_pending(result.id)
    background_tasks.add_task(
        fire_notify,
        {
            "type": "REGISTRATION_PENDING",
            "title": "New registration request",
            "body": (
                f"{request.first_name} {request.last_name} "
                f"has requested to join your estate "
                f"as a {request.role.value}."
            ),
            "fan_out": {
                "estate_id": pending.estate_id,
                "roles": ["admin", "primary_admin"],
            },
            "metadata": {
                "pending_registration_id": result.id,
                "applicant_name": (
                    f"{request.first_name} {request.last_name}"
                ),
                "applicant_email": request.email,
                "requested_role": request.role.value,
            },
        },
    )

    return result


# --- Pending Registrations (admin, primary_admin, root) ---


@router.get(
    "/pending",
    response_model=PendingRegistrationListResponse,
    description="List pending registrations for the estate",
)
async def list_pending(
    estate_id: str | None = Query(
        default=None,
        description="Estate ID (required for root users)",
    ),
    status: RegistrationStatus | None = Query(
        default=None, description="Filter by status"
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, le=100),
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("admin", "primary_admin", "root"),
        detail="Only admins can view pending registrations.",
    )

    resolved_estate_id = _resolve_estate_id(current_user, estate_id)

    return await service.list_pending(
        estate_id=resolved_estate_id,
        status=status.value if status else None,
        page=page,
        limit=limit,
    )


@router.get(
    "/pending/{registration_id}",
    response_model=PendingRegistrationResponse,
    description="View a pending registration",
)
async def get_pending(
    registration_id: str,
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("admin", "primary_admin", "root"),
        detail="Only admins can view pending registrations.",
    )

    return await service.get_pending(registration_id)


@router.post(
    "/pending/{registration_id}/accept",
    description="Accept a pending registration",
    response_model=RegisterUserResponse,
)
async def accept_registration(
    registration_id: str,
    background_tasks: BackgroundTasks,
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
    auth_token: str | None = Depends(auth_token_from_request),
):
    require_roles(
        current_user["role"],
        ("admin", "primary_admin", "root"),
        detail="Only admins can accept registrations.",
    )

    result = await service.accept(
        registration_id=registration_id,
        reviewed_by=str(current_user["id"]),
        auth_token=auth_token,
    )

    user = result["user"]
    token = result["token"]

    # Send email verification notification
    verification_url = (
        f"{settings.FRONTEND_BASE_URL}"
        f"/activate?{urlencode({'token': token})}"
    )
    background_tasks.add_task(
        fire_notify,
        {
            "type": "EMAIL_VERIFICATION",
            "title": "Verify your email address",
            "body": "Please verify your email address"
            "to activate your account.",
            "recipient_user_ids": [str(user.id)],
            "metadata": {
                "verification_url": verification_url,
            },
        },
    )

    return user


@router.post(
    "/pending/{registration_id}/deny",
    description="Deny a pending registration",
)
async def deny_registration(
    registration_id: str,
    service: RegistrationService = Depends(get_registration_service),
    current_user: dict = Depends(get_current_user),
):
    require_roles(
        current_user["role"],
        ("admin", "primary_admin", "root"),
        detail="Only admins can deny registrations.",
    )

    return await service.deny(
        registration_id=registration_id,
        reviewed_by=str(current_user["id"]),
    )
