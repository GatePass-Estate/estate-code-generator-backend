from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.libs.document_filenames import stream_filename
from app.repositories.estate import EstateRepository
from app.repositories.estate_settings import EstateSettingsRepository
from app.repositories.user import UserRepository
from app.repositories.user_documents import UserDocumentsRepository
from app.schemas.admin_view import AdminViewResponse, ListAdminViewResponse
from app.schemas.estate import (
    DeleteEstateResponse,
    GetEstateResponse,
    ListEstateResponse,
    RegisterEstateRequest,
    RegisterEstateResponse,
    SearchEstateRequest,
    UpdateEstateRequest,
    UpdateEstateResponse,
)
from app.schemas.estate_settings import (
    GetEstateSettingsResponse,
    UpdateEstateSettingsRequest,
)
from app.schemas.user import Role, SearchUserRequest, UpdateUserRequest


class EstateService:
    """
    Service layer for handling estate management and related logic.
    """

    def __init__(
        self,
        estate_repository: EstateRepository,
        user_repository: UserRepository,
        estate_settings_repository: EstateSettingsRepository | None = None,
        user_documents_repository: UserDocumentsRepository | None = None,
    ):
        self.estate_repository = estate_repository
        self.user_repository = user_repository
        self.estate_settings_repository = estate_settings_repository
        self.user_documents_repository = user_documents_repository

    async def register_estate(
        self, request: RegisterEstateRequest
    ) -> RegisterEstateResponse:
        """
        Handles estate registration flow.

        Args:
            request (RegisterEstateRequest): The incoming estate data.

        Returns:
            RegisterEstateResponse: Registered estate information.

        Raises:
            HTTPException: If registration fails or admin not found.
        """
        # Validate primary admin exists if provided
        if request.primary_admin_id:
            admin = await self.user_repository.get_user_by_id(
                str(request.primary_admin_id)
            )
            if not admin or not admin.status:
                raise HTTPException(
                    status_code=404,
                    detail="Primary admin not found or not active",
                )

            # Verify user has admin role
            if admin.role not in ("admin", "primary_admin"):
                raise HTTPException(
                    status_code=400,
                    detail="User must have admin role to be primary admin",
                )

        estate_data = {
            "name": request.name,
            "location": request.location,
            "city": request.city,
            "lga": request.lga,
            "state": request.state,
            "country": request.country,
            "postal_code": request.postal_code,
            "primary_admin_id": (
                str(request.primary_admin_id)
                if request.primary_admin_id
                else None
            ),
            "estate_type": (
                request.estate_type.value if request.estate_type else None
            ),
        }

        return await self.estate_repository.create_estate(estate_data)

    async def update_estate(
        self, estate_id: str, request: UpdateEstateRequest
    ) -> UpdateEstateResponse:
        """
        Updates an existing estate.

        Args:
            estate_id (str): The estate ID to update.
            request (UpdateEstateRequest): The update data.

        Returns:
            UpdateEstateResponse: Updated estate information.

        Raises:
            HTTPException: If estate not found or update fails.
        """
        # Check if estate exists
        existing_estate = await self.estate_repository.get_estate_by_id(
            estate_id
        )
        if not existing_estate or existing_estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found")

        # Validate primary admin if being updated
        if request.primary_admin_id:
            admin = await self.user_repository.get_user_by_id(
                str(request.primary_admin_id)
            )
            if not admin or not admin.status:
                raise HTTPException(
                    status_code=404,
                    detail="Primary admin not found or not active",
                )

            # Verify user has admin role
            if admin.role not in ("admin", "primary_admin"):
                raise HTTPException(
                    status_code=400,
                    detail="User must have admin role to be primary admin",
                )

        # Build update data (only include non-None fields)
        update_data = {}
        if request.name is not None:
            update_data["name"] = request.name
        if request.location is not None:
            update_data["location"] = request.location
        if request.city is not None:
            update_data["city"] = request.city
        if request.lga is not None:
            update_data["lga"] = request.lga
        if request.state is not None:
            update_data["state"] = request.state
        if request.country is not None:
            update_data["country"] = request.country
        if request.postal_code is not None:
            update_data["postal_code"] = request.postal_code
        if request.primary_admin_id is not None:
            update_data["primary_admin_id"] = str(request.primary_admin_id)
        if request.estate_type is not None:
            update_data["estate_type"] = request.estate_type

        if not update_data:
            raise HTTPException(status_code=400, detail="No fields to update")

        update_data = UpdateEstateRequest(**update_data)
        estate = await self.estate_repository.update_estate(
            estate_id, update_data
        )

        if not estate:
            raise HTTPException(
                status_code=400, detail="Failed to update estate"
            )

        return estate

    async def get_estate(self, estate_id: str) -> GetEstateResponse:
        """
        Retrieves an estate by ID.

        Args:
            estate_id (str): The estate ID to retrieve.

        Returns:
            GetEstateResponse: Estate information.

        Raises:
            HTTPException: If estate not found.
        """
        estate = await self.estate_repository.get_estate_by_id(estate_id)

        if not estate or estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found")

        return GetEstateResponse(
            id=estate.id,
            name=estate.name,
            location=estate.location,
            city=estate.city,
            lga=estate.lga,
            state=estate.state,
            country=estate.country,
            postal_code=estate.postal_code,
            primary_admin_id=estate.primary_admin_id,
            estate_type=estate.estate_type,
            created_at=estate.created_at,
            updated_at=estate.updated_at,
            is_deleted=estate.is_deleted,
            is_active=estate.is_active,
        )

    async def delete_estate(self, estate_id: str) -> DeleteEstateResponse:
        """
        Soft deletes an estate.

        Args:
            estate_id (str): The estate ID to delete.

        Returns:
            DeleteEstateResponse: Deletion confirmation.

        Raises:
            HTTPException: If estate not found or already deleted.
        """
        # Check if estate exists and is not already deleted
        existing_estate = await self.estate_repository.get_estate_by_id(
            estate_id
        )
        if not existing_estate or existing_estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found")

        return await self.estate_repository.delete_estate(estate_id)

    async def search_estates(
        self, request: SearchEstateRequest
    ) -> ListEstateResponse:
        """
        Searches estates with filters and pagination.

        Args:
            request (SearchEstateRequest): Search parameters.

        Returns:
            ListEstateResponse: Search results with pagination.
        """
        # Convert datetime objects to ISO strings if present
        request.from_date = (
            request.from_date.isoformat() if request.from_date else None
        )
        request.to_date = (
            request.to_date.isoformat() if request.to_date else None
        )
        request.primary_admin_id = (
            str(request.primary_admin_id) if request.primary_admin_id else None
        )

        return await self.estate_repository.search_estates(request)

    async def list_estates(
        self, page: int = 1, limit: int = 10
    ) -> ListEstateResponse:
        """
        Lists all estates with pagination.

        Args:
            page (int): Page number for pagination.
            limit (int): Number of items per page.

        Returns:
            ListEstateResponse: Estate list with pagination.
        """
        request = SearchEstateRequest(page=page, limit=limit)
        return await self.search_estates(request)

    async def get_estates_by_admin(self, admin_id: str) -> ListEstateResponse:
        """
        Retrieves all estates where the user is the primary admin.

        Args:
            admin_id (str): The admin user ID.

        Returns:
            ListEstateResponse: List of estates managed by the admin.

        Raises:
            HTTPException: If admin not found.
        """
        # Validate admin exists
        admin = await self.user_repository.get_user_by_id(admin_id)
        if not admin or not admin.status:
            raise HTTPException(
                status_code=404, detail="Admin not found or not active"
            )

        request = SearchEstateRequest(primary_admin_id=admin_id)
        return await self.search_estates(request)

    async def get_estate_id_from_user_id(self, user_id: str) -> str:
        """
        Gets estate ID from user ID.

        Args:
            user_id (str): The user ID.

        Returns:
            str: The estate ID.

        Raises:
            HTTPException: If user not found.
        """
        user = await self.user_repository.get_user_by_id(user_id)
        if not user or not user.status:
            raise HTTPException(status_code=404, detail="User not found")
        return str(user.estate_id)

    async def validate_admin_access(
        self, admin_id: str, estate_id: str
    ) -> bool:
        """
        Validates if an admin has access to manage a specific estate.

        Args:
            admin_id (str): The admin user ID.
            estate_id (str): The estate ID.

        Returns:
            bool: True if admin has access, False otherwise.

        Raises:
            HTTPException: If admin or estate not found.
        """
        # Check if admin exists and is active
        admin = await self.user_repository.get_user_by_id(admin_id)
        if not admin or not admin.status:
            raise HTTPException(
                status_code=404, detail="Admin not found or not active"
            )

        # Check if admin has admin role
        if admin.role not in ("primary_admin",):
            return False

        # Check if estate exists
        estate = await self.estate_repository.get_estate_by_id(estate_id)
        if not estate or estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found")

        # For admin role, check if they are assigned to this estate
        # This checks if the admin is the primary admin of the estate
        if str(estate.primary_admin_id) == str(admin_id):
            return True

        return False

    async def check_estate_exists(self, estate_id: str) -> bool:
        """
        Checks if an estate exists and is not deleted.

        Args:
            estate_id (str): The estate ID to check.

        Returns:
            bool: True if estate exists and is active, False otherwise.
        """
        return await self.estate_repository.check_estate_exists(estate_id)

    async def transfer_primary_admin(
        self, estate_id: str, admin_id: str, requester_id: str
    ) -> UpdateEstateResponse:
        """
        Transfers the primary admin role from one admin to another.

        Args:
            estate_id (str): The estate ID.
            admin_id (str): The admin user ID to assign.
            requester_id (str): The user ID of the requester.
        """
        response = await self.assign_primary_admin(estate_id, admin_id)
        if not response:
            raise HTTPException(
                status_code=400, detail="Failed to transfer primary admin"
            )
        # Update the users role to primary_admin
        payload = UpdateUserRequest(
            role="primary_admin",
        )
        await self.user_repository.update_user(user_id=admin_id, data=payload)
        # Update the previous users role to admin
        payload = UpdateUserRequest(
            role="admin",
        )
        await self.user_repository.update_user(
            user_id=requester_id, data=payload
        )
        return response

    async def assign_primary_admin(
        self, estate_id: str, admin_id: str
    ) -> UpdateEstateResponse:
        """
        Assigns a primary admin to an estate.

        Args:
            estate_id (str): The estate ID.
            admin_id (str): The admin user ID to assign.

        Returns:
            UpdateEstateResponse: Updated estate information.

        Raises:
            HTTPException: If estate or admin not found.
        """
        request = UpdateEstateRequest(primary_admin_id=admin_id)
        return await self.update_estate(estate_id, request)

    async def deactivate_estate(
        self, estate_id: str, actor_user_id: str
    ) -> None:
        """
        Deactivates an estate (reversible). Sets is_active=False and records
        who deactivated it and when.

        Raises:
            HTTPException 404: Estate not found or deleted.
            HTTPException 400: Estate is already inactive.
        """
        estate = await self.estate_repository.get_estate_by_id(estate_id)
        if not estate or estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found.")
        if not estate.is_active:
            raise HTTPException(
                status_code=400, detail="Estate is already deactivated."
            )
        now = datetime.now(timezone.utc)
        await self.estate_repository.patch_estate(
            estate_id,
            {
                "is_active": False,
                "deactivated_by": actor_user_id,
                "deactivated_at": now.isoformat(),
            },
        )

    async def reactivate_estate(
        self, estate_id: str, actor_user_id: str
    ) -> None:
        """
        Reactivates a previously deactivated estate. Clears is_active=True
        and nulls deactivated_by / deactivated_at.

        Raises:
            HTTPException 404: Estate not found or deleted.
            HTTPException 400: Estate is already active.
        """
        estate = await self.estate_repository.get_estate_by_id(estate_id)
        if not estate or estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found.")
        if estate.is_active:
            raise HTTPException(
                status_code=400, detail="Estate is already active."
            )
        await self.estate_repository.patch_estate(
            estate_id,
            {
                "is_active": True,
                "deactivated_by": None,
                "deactivated_at": None,
            },
        )

    async def schedule_deactivate_estate(
        self,
        estate_id: str,
        actor_user_id: str,
        deactivate_at,
        schedule_repo,
    ) -> dict:
        """
        Validates and schedules an estate deactivation via Redis.

        Validates the estate exists and is currently active, then overwrites
        any existing scheduled entry for this estate.

        Args:
            estate_id: The ID of the estate to deactivate.
            actor_user_id: The ID of the root user scheduling the action.
            deactivate_at: The datetime at which to deactivate the estate.
            schedule_repo: The schedule repository instance.

        Returns:
            dict: Success message, deactivate_at_utc, and primary_admin_id.

        Raises:
            HTTPException 400: If deactivate_at is in the past or exceeds
                the maximum scheduling window.
            HTTPException 404: If the estate is not found.
        """
        import json
        from datetime import datetime, timedelta, timezone

        from app.core.config import settings
        from app.repositories.schedule import (
            SCHEDULED_ESTATE_DEACTIVATIONS_KEY,
        )

        estate = await self.estate_repository.get_estate_by_id(estate_id)
        if not estate or estate.is_deleted:
            raise HTTPException(status_code=404, detail="Estate not found.")

        deactivate_at_utc = (
            deactivate_at.replace(tzinfo=timezone.utc)
            if deactivate_at.tzinfo is None
            else deactivate_at.astimezone(timezone.utc)
        )
        now_utc = datetime.now(timezone.utc)
        if deactivate_at_utc <= now_utc:
            raise HTTPException(
                status_code=400,
                detail="deactivate_at must be in the future.",
            )
        max_days = settings.SCHEDULE_CLOSE_MAX_DAYS
        if deactivate_at_utc > now_utc + timedelta(days=max_days):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"deactivate_at cannot be more than {max_days} days"
                    " in the future."
                ),
            )

        await schedule_repo.remove_by_field(
            SCHEDULED_ESTATE_DEACTIVATIONS_KEY, "estate_id", estate_id
        )
        await schedule_repo.add(
            key=SCHEDULED_ESTATE_DEACTIVATIONS_KEY,
            score=deactivate_at_utc.timestamp(),
            member=json.dumps(
                {
                    "estate_id": estate_id,
                    "actor_user_id": actor_user_id,
                }
            ),
        )
        return {
            "success": True,
            "message": "Estate deactivation scheduled.",
            "deactivate_at": deactivate_at_utc,
            "primary_admin_id": (
                str(estate.primary_admin_id)
                if estate.primary_admin_id
                else None
            ),
        }

    async def cancel_scheduled_deactivation(
        self, estate_id: str, schedule_repo
    ) -> None:
        """
        Cancels a pending scheduled estate deactivation.

        Args:
            estate_id: The ID of the estate whose deactivation to cancel.
            schedule_repo: The schedule repository instance.

        Raises:
            HTTPException 404: If no scheduled deactivation exists.
        """
        from app.repositories.schedule import (
            SCHEDULED_ESTATE_DEACTIVATIONS_KEY,
        )

        removed = await schedule_repo.remove_by_field(
            SCHEDULED_ESTATE_DEACTIVATIONS_KEY, "estate_id", estate_id
        )
        if not removed:
            raise HTTPException(
                status_code=404,
                detail="No scheduled deactivation found for this estate.",
            )

    # ── Admin directory ────────────────────────────────────────────

    async def list_estate_admins(
        self,
        estate_id: str,
        page: int = 1,
        limit: int = 20,
    ) -> ListAdminViewResponse:
        """Return active admins and primary admins for an estate."""
        result = await self.user_repository.search_users(
            SearchUserRequest(
                estate_id=estate_id,
                roles=[Role.ADMIN, Role.PRIMARY_ADMIN],
                status=True,
                page=page,
                limit=limit,
            )
        )
        items = [
            AdminViewResponse(
                id=u.id,
                first_name=u.first_name,
                last_name=u.last_name,
                email=u.email,
                phone_number=u.phone_number,
                home_address=u.home_address,
                role=u.role,
            )
            for u in result.items
        ]
        return ListAdminViewResponse(
            total=result.total,
            page=result.page,
            limit=result.limit,
            items=items,
        )

    async def stream_admin_photo(
        self,
        admin_id: str,
        estate_id: str,
    ) -> dict[str, Any]:
        """Stream an admin's profile photo after verifying membership.

        Returns a dict with ``media_type``, ``filename``, and ``body``
        (async generator) suitable for a ``StreamingResponse``.
        """
        if not self.user_documents_repository:
            raise HTTPException(
                status_code=500,
                detail="Document repository not configured.",
            )

        # Verify target is an admin in the estate
        result = await self.user_repository.search_users(
            SearchUserRequest(
                estate_id=estate_id,
                roles=[Role.ADMIN, Role.PRIMARY_ADMIN],
                status=True,
                limit=100,
            )
        )
        admin_ids = {str(u.id) for u in result.items}
        if admin_id not in admin_ids:
            raise HTTPException(
                status_code=404,
                detail="Admin not found in this estate.",
            )

        doc_repo = self.user_documents_repository
        doc_meta = await doc_repo.get_active_by_user_and_type(
            admin_id, "profile_picture"
        )
        if not doc_meta:
            raise HTTPException(
                status_code=404,
                detail="Admin has no profile photo.",
            )

        stream = await doc_repo.stream_from_db_service(
            admin_id, "profile_picture"
        )
        db_resp = stream.response
        filename = stream_filename(
            content_type=doc_meta.get("content_type")
            or db_resp.headers.get("content-type", "application/octet-stream"),
            original_filename=doc_meta.get("original_filename"),
        )

        async def pipe():
            try:
                async for chunk in db_resp.aiter_bytes(chunk_size=64 * 1024):
                    yield chunk
            finally:
                await stream.close()

        return {
            "media_type": db_resp.headers.get(
                "content-type", "application/octet-stream"
            ),
            "filename": filename,
            "body": pipe(),
        }

    # ── Estate settings ────────────────────────────────────────────

    async def get_estate_settings(
        self, estate_id: str
    ) -> GetEstateSettingsResponse:
        """Return the estate's feature-flag settings."""
        if not self.estate_settings_repository:
            raise HTTPException(
                status_code=500,
                detail="Settings repository not configured.",
            )
        row = await self.estate_settings_repository.get_by_estate_id(estate_id)
        if not row:
            # Auto-create with defaults
            created = await self.estate_settings_repository.create(estate_id)
            return GetEstateSettingsResponse(
                id=str(created["id"]),
                estate_id=estate_id,
                require_kyc=True,
            )
        return GetEstateSettingsResponse(
            id=str(row["id"]),
            estate_id=str(row["estate_id"]),
            require_kyc=row["require_kyc"],
        )

    async def update_estate_settings(
        self,
        estate_id: str,
        request: UpdateEstateSettingsRequest,
    ) -> GetEstateSettingsResponse:
        """Toggle estate feature flags."""
        if not self.estate_settings_repository:
            raise HTTPException(
                status_code=500,
                detail="Settings repository not configured.",
            )
        update_data = request.model_dump(exclude_unset=True)
        if not update_data:
            raise HTTPException(status_code=400, detail="No fields to update.")

        row = await self.estate_settings_repository.get_by_estate_id(estate_id)
        if not row:
            # Auto-create with the requested values
            created = await self.estate_settings_repository.create(
                estate_id, **update_data
            )
            return GetEstateSettingsResponse(
                id=str(created["id"]),
                estate_id=estate_id,
                require_kyc=update_data.get("require_kyc", True),
            )

        await self.estate_settings_repository.update(
            str(row["id"]), update_data
        )
        # Merge the update into the existing row for the response
        merged = {**row, **update_data}
        return GetEstateSettingsResponse(
            id=str(row["id"]),
            estate_id=str(row["estate_id"]),
            require_kyc=merged["require_kyc"],
        )
