import logging
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import UUID4

from app.core.config import settings
from app.core.exceptions import NotFoundError, ScheduleError
from app.libs.auth import (
    auth_token_from_request,
    get_current_user,
    get_user_details,
)
from app.libs.http_handler import AsyncHttpHandler, get_http_handler
from app.libs.notify import fire_notify
from gatepass_entitlement import (
    ADVANCED_CODE_MANAGEMENT_KEY,
    require_service_entitlement,
)
from gatepass_rbac import check_permission, check_status
from app.schemas.code_service import (
    CreateRequestResident,
    CreateRequestVisitor,
    CreateResponse,
    ExtendResponse,
    FreezeResponse,
    GetResponseResident,
    GetResponseVisitor,
    ListResponse,
    Receiver,
    ShareCodeResponse,
)
from app.services.code_service import (
    CodeService as Service,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def get_service(
    ahttp_client: AsyncHttpHandler = Depends(get_http_handler),
) -> Service:
    """
    Get an instance of Service.

    Returns:
        Service: Instance of Service
    """
    return Service(ahttp_client=ahttp_client)


@router.post(
    "",
    response_model=CreateResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "Validity period exceeds allowed schedule"},
        500: {"description": "Internal server error"},
        200: {"description": "item saved successfully"},
    },
    description="Create a new item",
)
async def generate(
    receiver: str,
    request: CreateRequestVisitor | CreateRequestResident,
    background_tasks: BackgroundTasks,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
    auth_token: str | None = Depends(auth_token_from_request),
) -> CreateResponse:
    """
    Generate a visitor or resident access code.

    Visitor requests may include optional ``validity_period`` (total UTC
    range) and ``validity_window`` (daily hours). Omitted period defaults to
    one hour from creation. A custom period, a period longer than one
    hour, or a daily window requires ``advanced_code_management``. The
    total validity period may not start or end more than 2 weeks from
    the current time.

    Raises:
        HTTPException: 400 if the validity period exceeds 2 weeks; 403
            if a paid schedule is requested without entitlement; 500
            otherwise.
    """
    try:
        # Option 1: Direct enum validation
        receiver = Receiver(receiver)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid receiver type. Must be one of: "
                f"{[r.value for r in Receiver]}"
            ),
        )

    # Extract complete user_details
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )

    # Extract role of the requester
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    # Check permission to register users
    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403, detail="You are not authorized to generate codes."
        )

    try:
        result = await service.generate(
            request=request,
            receiver=receiver,
            user_details=user_details,
            auth_token=auth_token,
        )

        if (
            isinstance(request, CreateRequestVisitor)
            and request.send_code_to_email
            and request.guest_email
        ):
            background_tasks.add_task(
                fire_notify,
                {
                    "type": "GUEST_CODE_SENT",
                    "title": "Your access code",
                    "body": (f"Your access code is: " f"{result.hashed_code}"),
                    "recipient_emails": [request.guest_email],
                    "metadata": {
                        "visitor_name": (request.visitor_fullname),
                        "code": result.hashed_code,
                        "valid_until": result.valid_until,
                        "additional_note": (request.additional_note),
                        "estate_id": str(request.estate_id),
                    },
                },
            )

        return result
    except HTTPException:
        raise
    except ScheduleError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception(
            f"An unexpected error happened while creating the item\nError: {e}"
        )
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e


@router.get(
    "/{code}",
    response_model=GetResponseResident | GetResponseVisitor,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        200: {"description": "Retrieved the item"},
    },
    description=(
        "Validate an access code at the gate. Persists a visitor/resident "
        "log entry and best-effort triggers spatial anomaly analysis."
    ),
)
async def validate(
    code: str,
    background_tasks: BackgroundTasks,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
    auth_token: str | None = Depends(auth_token_from_request),
) -> GetResponseResident | GetResponseVisitor:
    """
    Validate an access code (security scan at the gate).

    On success this persists a visitor or resident log row. Spatial
    analyze is a code-service sub-gate: ``access_anomaly_detection_tier_1``
    is checked before the AI trigger; deny skips analyze and still
    returns the validation. Anomaly runs only here because a real
    visit/access event was recorded — listing codes does not. Flagged
    events notify estate admins and primary admins.

    Arguments:
        code: The generated access code to be validated.

    Returns:
        A GET response model containing reference to the retrieved item.

    Raises:
        HTTPException: If there is an internal server error
    """
    # Extract complete user_details
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )

    # Extract role of the requester
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    # Check permission to register users
    if not await check_permission(
        service.ahttp_client, requester_role, "can_validate_code"
    ):
        raise HTTPException(
            status_code=403, detail="You are not authorized to validate codes."
        )

    try:
        result = await service.validate(
            code=code,
            user_details=user_details,
            auth_token=auth_token,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except Exception as e:
        logger.exception("An unexpected error happened while getting the item")
        raise HTTPException(
            status_code=500, detail="Internal server error!"
        ) from e

    now = datetime.now(timezone.utc).isoformat()
    resident_id = str(result.user_id)

    if isinstance(result, GetResponseVisitor) and result.is_valid:
        background_tasks.add_task(
            fire_notify,
            {
                "type": "GUEST_CODE_USED",
                "title": "Visitor arrived",
                "body": (
                    f"{result.visitor_fullname} has arrived at your estate."
                ),
                "recipient_user_ids": [resident_id],
                "metadata": {
                    "visitor_name": result.visitor_fullname,
                    "code_id": result.hashed_code,
                    "visit_time": now,
                },
            },
        )
    elif isinstance(result, GetResponseResident) and result.is_valid:
        background_tasks.add_task(
            fire_notify,
            {
                "type": "RESIDENT_CODE_USED",
                "title": "Access code used",
                "body": "Your resident access code was scanned.",
                "recipient_user_ids": [resident_id],
                "metadata": {
                    "code_id": code,
                    "access_time": now,
                },
            },
        )

    return result


@router.get(
    "/all/{user_id}",
    response_model=ListResponse | GetResponseResident,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        200: {"description": "Retrieved items"},
    },
    description=(
        "List access codes for a user. Read-only: does not persist logs or "
        "trigger spatial anomaly analysis (that happens on validate only)."
    ),
)
async def get_all_codes_by_user(
    user_id: UUID4,
    receiver: str,
    upcoming: bool = False,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
) -> ListResponse | GetResponseResident:
    """
    List access codes linked to a user (management / history view).

    This is a read-only listing. It does not write visitor/resident log rows
    and therefore does not trigger spatial anomaly analysis — anomaly is
    tied to gate validation (``GET /{code}``), which records a real visit.

    Arguments:
        user_id: The user ID to be retrieved for.
        receiver: The status of the code owner (visitor and resident)
        upcoming: When true, return only visitor codes whose validity period
            has not started yet. Only valid with receiver=visitor.

    Returns:
        A List response model containing reference to the retrieved items if
        the receiver is 'visitor', or a single item if the receiver is
        'resident'.

    Raises:
        HTTPException: If there is an internal server error
    """
    try:
        # Option 1: Direct enum validation
        receiver = Receiver(receiver)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid receiver type. Must be one of: "
                f"{[r.value for r in Receiver]}"
            ),
        )

    if upcoming and receiver != Receiver.VISITOR:
        raise HTTPException(
            status_code=400,
            detail="The upcoming filter is only supported for visitor codes.",
        )

    # Extract complete user_details
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )

    # Extract role of the requester
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    # Check permission to register users
    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to get all codes for this user.",
        )

    # Ownership / estate-scoping check: users can only view their own
    # codes unless they are an admin or security guard in the same estate.
    if str(user_id) != str(current_user["id"]):
        if requester_role not in ("admin", "primary_admin", "security"):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own codes.",
            )
        target_user = await get_user_details(
            service.ahttp_client, str(user_id)
        )
        if not target_user or target_user.get("estate_id") != user_details.get(
            "estate_id"
        ):
            raise HTTPException(
                status_code=403,
                detail="Cannot view codes from another estate.",
            )

    try:
        return await service.get_items_by_user(
            user_id=user_id,
            receiver=receiver,
            user_details=user_details,
            upcoming=upcoming,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except Exception as e:
        logger.exception("An unexpected error happened while getting the item")
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e


@router.delete(
    "/{code}",
    response_model=bool,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        200: {"description": "Retrieved the item"},
    },
    description="Delete an item by code",
)
async def delete(
    code: str,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
) -> bool:
    """
    Delete an item by its associated code in the cache.

    Arguments:
        code: The generated access code to be deleted.

    Returns:
        A boolean indicating whether the item was deleted successfully.

    Raises:
        HTTPException: If there is an internal server error
    """
    # Extract complete user_details
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )

    # Extract role of the requester
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    # Check permission to register users
    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to delete codes.",
        )

    try:
        return await service.delete(code=code, user_details=user_details)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail="Item not found") from e
    except Exception as e:
        logger.exception("An unexpected error happened while getting the item")
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e


@router.patch(
    "/{code}/extend",
    response_model=ExtendResponse,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        200: {"description": "Extend attempted"},
    },
    description="Extend a visitor access code by one hour. Requires advanced_code_management.",
)
async def extend_code(
    code: str,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
    auth_token: str | None = Depends(auth_token_from_request),
) -> ExtendResponse:
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to extend codes.",
        )

    # Sub-gate: extend is paid (advanced_code_management).
    await require_service_entitlement(
        settings.REVENUE_SERVICE_URL,
        estate_id=current_user.get("estate_id"),
        service_key=ADVANCED_CODE_MANAGEMENT_KEY,
        auth_token=auth_token,
    )

    try:
        logger.info(
            "Extend visitor code requested code=%s requester_id=%s",
            code,
            user_details.get("id"),
        )
        return await service.extend_code(code=code, user_details=user_details)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except Exception as e:
        logger.exception(
            "An unexpected error happened while extending the code"
        )
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e


@router.patch(
    "/{code}/freeze",
    response_model=FreezeResponse,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        200: {"description": "Freeze toggled"},
    },
    description="Toggle freeze/pause on a visitor access code. Requires advanced_code_management.",
)
async def freeze_code(
    code: str,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
    auth_token: str | None = Depends(auth_token_from_request),
) -> FreezeResponse:
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to freeze codes.",
        )

    # Sub-gate: freeze is paid (advanced_code_management).
    await require_service_entitlement(
        settings.REVENUE_SERVICE_URL,
        estate_id=current_user.get("estate_id"),
        service_key=ADVANCED_CODE_MANAGEMENT_KEY,
        auth_token=auth_token,
    )

    try:
        logger.info(
            "Freeze visitor code requested code=%s requester_id=%s",
            code,
            user_details.get("id"),
        )
        return await service.toggle_freeze_code(
            code=code, user_details=user_details
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except Exception as e:
        logger.exception(
            "An unexpected error happened while freezing the code"
        )
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e


@router.post(
    "/{code}/share",
    response_model=ShareCodeResponse,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Item not found"},
        400: {"description": "Share limit reached"},
        200: {"description": "Code shared via email"},
    },
    description="Share a visitor access code via email (max 3 times).",
)
async def share_code(
    code: str,
    background_tasks: BackgroundTasks,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
) -> ShareCodeResponse:
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403,
            detail="Your account is not verified yet.",
        )

    if not await check_permission(
        service.ahttp_client,
        requester_role,
        "can_generate_code",
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to share codes.",
        )

    try:
        result = await service.share_code_via_email(
            code=code,
            user_details=user_details,
        )

        background_tasks.add_task(
            fire_notify,
            {
                "type": "GUEST_CODE_SENT",
                "title": "Your access code",
                "body": (f"Your access code is: " f"{result['hashed_code']}"),
                "recipient_emails": [result["guest_email"]],
                "metadata": {
                    "visitor_name": (result["visitor_name"]),
                    "code": result["hashed_code"],
                    "valid_until": (result["valid_until"]),
                    "additional_note": (result.get("additional_note")),
                    "estate_id": str(result["estate_id"]),
                },
            },
        )

        return ShareCodeResponse(
            shared=True,
            email_share_count=result["email_share_count"],
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error sharing code via email")
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        ) from e


@router.patch(
    "/resident/{user_id}",
    response_model=CreateResponse,
    status_code=status.HTTP_200_OK,
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Resident code not found"},
        200: {"description": "Resident code updated successfully"},
    },
    description="Update a resident's access code",
)
async def update_resident_code(
    user_id: UUID4,
    service: Service = Depends(get_service),
    current_user: dict = Depends(get_current_user),
) -> CreateResponse:
    """
    Update a resident's access code by generating a new one.

    Arguments:
        user_id: The user ID of the resident whose code needs to be updated.

    Returns:
        The response model containing the new access code details.

    Raises:
        HTTPException: If there is an internal server error or resident code
        not found
    """
    # Extract complete user_details
    user_details = await get_user_details(
        service.ahttp_client, current_user["id"]
    )

    # Extract role of the requester
    requester_role = current_user["role"]

    if not check_status(user_details):
        raise HTTPException(
            status_code=403, detail="Your account is not verified yet."
        )

    # Check permission to update codes
    if not await check_permission(
        service.ahttp_client, requester_role, "can_generate_code"
    ):
        raise HTTPException(
            status_code=403, detail="You are not authorized to update codes."
        )

    try:
        return await service.update_resident_code(
            user_id=user_id, user_details=user_details
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=f"{e}") from e
    except Exception as e:
        logger.exception(
            "An unexpected error happened while updating resident code"
            f"\nError: {e}"
        )
        raise HTTPException(
            status_code=500, detail="Internal server error"
        ) from e
