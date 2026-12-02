import logging
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException

from app.core.config import settings
from app.repositories.registration_link import RegistrationLinkRepository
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
    RegistrationLinkResponse,
    ValidateLinkResponse,
)
from app.schemas.user import (
    RegisterUserRequest,
    Role,
    SearchUserRequest,
)
from app.services.token import generate_email_token
from app.libs.password_utils import (
    generate_random_password,
    hash_password,
)
from gatepass_entitlement import assert_seat_available

logger = logging.getLogger(__name__)


class RegistrationService:
    def __init__(
        self,
        link_repository: RegistrationLinkRepository,
        pending_repository: PendingRegistrationRepository,
        user_repository: UserRepository | None = None,
        estate_repository: EstateRepository | None = None,
    ):
        self.link_repo = link_repository
        self.pending_repo = pending_repository
        self.user_repo = user_repository
        self.estate_repo = estate_repository

    # --- Registration Links ---

    async def generate_link(
        self,
        estate_id: str,
        created_by: str,
        request: GenerateLinkRequest,
    ) -> GenerateLinkResponse:
        """Generate a new registration link for the estate.
        Revokes any existing active link first.
        """
        # Revoke existing active links for this estate
        existing = await self.link_repo.list_by_estate(estate_id=estate_id)
        for link in existing.get("items", []):
            if link.get("is_active"):
                await self.link_repo.update(link["id"], {"is_active": False})

        token = secrets.token_urlsafe(32)

        data = {
            "estate_id": estate_id,
            "created_by": created_by,
            "token": token,
            "is_active": True,
        }
        if request.expires_at:
            data["expires_at"] = request.expires_at.isoformat()

        result = await self.link_repo.create(data)

        registration_url = (
            f"{settings.FRONTEND_BASE_URL}" f"/register?token={token}"
        )

        return GenerateLinkResponse(
            id=result["id"],
            token=token,
            registration_url=registration_url,
            is_active=True,
            expires_at=request.expires_at,
            created_at=result["created_at"],
        )

    async def list_links(
        self,
        estate_id: str,
        page: int = 1,
        limit: int = 20,
    ) -> RegistrationLinkListResponse:
        """List active registration links for an estate."""
        result = await self.link_repo.list_by_estate(
            estate_id=estate_id, page=page, limit=limit
        )
        return RegistrationLinkListResponse(
            items=[
                RegistrationLinkResponse(**item)
                for item in result.get("items", [])
            ],
            total=result.get("total", 0),
            page=result.get("page", page),
            limit=result.get("limit", limit),
        )

    async def revoke_link(self, link_id: str) -> dict:
        """Revoke a registration link (set is_active=false)."""
        return await self.link_repo.update(link_id, {"is_active": False})

    # --- Public Validate + Apply ---

    async def validate_link(self, token: str) -> ValidateLinkResponse:
        """
        Validate a registration link token and return
        estate info so the frontend can show the form.
        """
        link = await self.link_repo.get_by_token(token)
        if not link:
            raise HTTPException(
                status_code=400,
                detail="Invalid or expired registration link",
            )

        # Check expiration
        if link.get("expires_at"):
            expires_at = datetime.fromisoformat(link["expires_at"])
            if expires_at < datetime.now(tz=timezone.utc):
                raise HTTPException(
                    status_code=400,
                    detail="Registration link has expired",
                )

        estate_id = link["estate_id"]
        estate_name = ""
        estate_city = None
        estate_postal_code = None
        estate_state = None
        if self.estate_repo:
            estate = await self.estate_repo.get_estate_by_id(estate_id)
            if estate:
                estate_name = estate.name
                estate_city = estate.city
                estate_postal_code = estate.postal_code
                estate_state = estate.state

        return ValidateLinkResponse(
            valid=True,
            estate_name=estate_name,
            estate_city=estate_city,
            estate_postal_code=estate_postal_code,
            estate_state=estate_state,
        )

    async def apply(
        self, request: ApplyRegistrationRequest
    ) -> ApplyRegistrationResponse:
        """
        Public endpoint: submit a self-registration application.
        Validates the token, checks for duplicates, creates pending
        registration.
        """
        # 1. Validate token
        link = await self.link_repo.get_by_token(request.token)
        if not link:
            raise HTTPException(
                status_code=400,
                detail="Invalid or expired registration link",
            )

        # Check expiration
        if link.get("expires_at"):
            expires_at = datetime.fromisoformat(link["expires_at"])
            if expires_at < datetime.now(tz=timezone.utc):
                raise HTTPException(
                    status_code=400,
                    detail="Registration link has expired",
                )

        estate_id = link["estate_id"]
        link_id = link["id"]

        # 2. Check no duplicate email in estate (users table)
        if self.user_repo:
            if await self.user_repo.check_active_email_exists(
                request.email, estate_id
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Email already registered in this estate",
                )

        # 3. Check no duplicate pending registration
        if await self.pending_repo.check_duplicate_email(
            request.email, estate_id
        ):
            raise HTTPException(
                status_code=400,
                detail="A pending registration with this email "
                "already exists",
            )

        # 4. Create pending registration
        data = {
            "estate_id": estate_id,
            "registration_link_id": link_id,
            "first_name": request.first_name,
            "last_name": request.last_name,
            "email": request.email,
            "phone_number": request.phone_number,
            "home_address": request.home_address,
            "gender": request.gender.value,
            "role": request.role.value,
            "status": "pending",
        }
        result = await self.pending_repo.create(data)

        return ApplyRegistrationResponse(id=result["id"])

    # --- Pending Registrations ---

    async def list_pending(
        self,
        estate_id: str,
        status: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> PendingRegistrationListResponse:
        """List pending registrations for an estate."""
        result = await self.pending_repo.list_by_estate(
            estate_id=estate_id,
            status=status,
            page=page,
            limit=limit,
        )
        return PendingRegistrationListResponse(
            items=[
                PendingRegistrationResponse(**item)
                for item in result.get("items", [])
            ],
            total=result.get("total", 0),
            page=result.get("page", page),
            limit=result.get("limit", limit),
        )

    async def get_pending(
        self, registration_id: str
    ) -> PendingRegistrationResponse:
        """Get a single pending registration."""
        result = await self.pending_repo.get(registration_id)
        return PendingRegistrationResponse(**result)

    async def accept(
        self,
        registration_id: str,
        reviewed_by: str,
        auth_token: str | None = None,
    ) -> dict:
        """
        Accept a pending registration:
        1. Check seat availability
        2. Create user via existing registration flow
        3. Update pending status to accepted
        Returns user data and email verification token.
        """
        # Get the pending registration
        pending = await self.pending_repo.get(registration_id)

        if pending.get("status") != "pending":
            raise HTTPException(
                status_code=400,
                detail="Registration is not in pending status",
            )

        estate_id = pending["estate_id"]

        # Check seat availability
        active_users = await self.user_repo.search_users(
            SearchUserRequest(
                estate_id=estate_id,
                status=True,
                page=1,
                limit=1,
            )
        )
        await assert_seat_available(
            settings.REVENUE_SERVICE_URL,
            estate_id=str(estate_id),
            current_active_users=int(active_users.total or 0),
            auth_token=auth_token,
        )

        # Check email not already registered
        if await self.user_repo.check_active_email_exists(
            pending["email"], str(estate_id)
        ):
            raise HTTPException(
                status_code=400,
                detail="Email already registered in this estate",
            )

        # Map pending role to user Role enum
        role_map = {
            "resident": Role.RESIDENT,
            "security": Role.SECURITY,
        }
        user_role = role_map.get(pending["role"])
        if not user_role:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid role: {pending['role']}",
            )

        # Create user
        register_request = RegisterUserRequest(
            first_name=pending["first_name"],
            last_name=pending["last_name"],
            email=pending["email"],
            phone_number=pending.get("phone_number"),
            home_address=pending["home_address"],
            gender=pending["gender"],
            role=user_role,
            estate_id=estate_id,
        )

        raw_password = generate_random_password()
        hashed_password = hash_password(raw_password)

        user = await self.user_repo.create_user(
            register_request, hashed_password
        )
        token = generate_email_token(str(user.id))

        # Update pending registration status
        now = datetime.now(tz=timezone.utc).isoformat()
        await self.pending_repo.update(
            registration_id,
            {
                "status": "accepted",
                "reviewed_by": reviewed_by,
                "reviewed_at": now,
            },
        )

        return {"user": user, "token": token}

    async def deny(self, registration_id: str, reviewed_by: str) -> dict:
        """
        Deny a pending registration.
        Updates status to denied and soft-deletes.
        """
        pending = await self.pending_repo.get(registration_id)

        if pending.get("status") != "pending":
            raise HTTPException(
                status_code=400,
                detail="Registration is not in pending status",
            )

        now = datetime.now(tz=timezone.utc).isoformat()
        await self.pending_repo.update(
            registration_id,
            {
                "status": "denied",
                "reviewed_by": reviewed_by,
                "reviewed_at": now,
            },
        )

        # Soft-delete the record
        await self.pending_repo.delete(registration_id)

        return {"denied": True}
