import logging
from datetime import datetime, timezone
from uuid import UUID

from pydantic import UUID4
from sqlalchemy import Select, func, or_, select, cast, String
from sqlalchemy.exc import NoResultFound, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DatabaseError, NotFoundError, ValidationError
from app.models import BroadcastReads as ReadsModel
from app.models import Broadcasts as TableModel
from app.schemas.user_profile.broadcasts import (
    CreateRequest,
    CreateResponse,
    DeleteResponse,
    GetResponse,
    ListResponse,
    SearchRequest,
    UpdateRequest,
    UpdateResponse,
)

logger = logging.getLogger(__name__)


class BroadcastsRepository:
    """
    Repository to operate on broadcasts table.
    """

    def __init__(self, session: AsyncSession) -> None:
        """
        Initializes the repository with the provided session.

        Arguments:
            session: The database session.
        """
        self.session: AsyncSession = session

    async def _getitem(
        self,
        session: AsyncSession,
        **kwargs,
    ) -> TableModel:
        """
        Get an item from the table by its ID.

        Arguments:
            session: The database session.
            id: The ID of the item to retrieve.

        Returns:
            Returns an instance of orm_model if the requested item is found.

        Raises:
            NotFoundError: If the requested item is not found.
            DatabaseError: If there's an error during the database operation.
        """
        id = kwargs.get("id", None)
        query = select(TableModel).where(
            TableModel.is_deleted == False,  # noqa E712
        )
        if isinstance(id, UUID):
            # create the Query object to GET the record with the given ID.
            query = query.where(TableModel.id == id)
        else:
            message = "Please specify a valid ID %s" % id
            logger.exception(message)
            raise DatabaseError(message)

        try:
            # Execute the query and return the result.
            result = await session.execute(query)
            # Get the first record from the result
            return result.unique().scalar_one()
        except NoResultFound as e:
            if id is not None:
                message = "Record with ID %s not found" % id
                logger.exception(message)
                raise NotFoundError(message) from e
            else:
                raise NotFoundError
        except SQLAlchemyError as e:
            message = "Database error in retrieving a record with ID %s" % id
            logger.exception(message)
            raise DatabaseError(message) from e
        except Exception as e:
            message = "Unexpected error in retrieving a record with ID %s" % id
            logger.exception(message)
            raise DatabaseError(message) from e

    async def _setitem(
        self,
        session: AsyncSession,
        request: TableModel,
    ) -> TableModel:
        """
        Create a new record in the database.

        Args:
            session (AsyncSession): The database session.
            request (TableModel): The record to be created in the database.

        Returns:
            TableModel: Returns an instance of orm_model containing the
            created record.

        Raises:
            DatabaseError: If there's an error during the database operation.
        """
        try:
            # Add the record to the session if it doesn't have an ID
            if request.id is None:
                session.add(request)
            # Sends pending changes to the database
            await session.flush()
            # Reloads the given object from the database
            await session.refresh(request)
            # return the record
            return request
        except SQLAlchemyError as e:
            message = "Database error in creating/updating a record"
            logger.exception(message)
            raise DatabaseError(message) from e
        except Exception as e:
            message = "Unexpected error in creating/updating a record"
            logger.exception(message)
            raise DatabaseError(message) from e

    async def _list(
        self,
        query: Select,
        order_by: tuple,
        page: int = 1,
        limit: int = 10,
    ) -> ListResponse:
        """
        Lists all items from the database. The total
        number of items displayed can be calculated as:
        total_retrieved = page * limit

        Arguments:
            query: The query to execute to retrieve the records.
            order_by: The order_by fields to sort the records.
            page: The page number to retrieve.
            limit: The max number of items per page.

        Returns:
            A list of items encapsulated in GetResponse models.

        Raises:
            DatabaseError: If there's an error during the database operation.
            ValidationError: If the query or order_by parameters are invalid
        """
        if not isinstance(query, Select):
            raise ValidationError(
                "query must be an instance of sqlalchemy.sql.selectable.Select"
            )
        if not isinstance(order_by, tuple):
            raise ValidationError("order_by must be a tuple")

        # Create a query to get the total number of records.
        count_query = select(func.count()).select_from(query.subquery())

        # Limit the query to the specified page and page size.
        paginated_query = (
            query.order_by(*order_by)
            .limit(limit)
            .offset((page - 1) * limit)
            .distinct()
        )
        try:
            # Execute the count_query and get the total number of records.
            total = await self.session.scalar(count_query)

            # Get the records from the database.
            records = (
                (await self.session.execute(paginated_query))
                .unique()
                .scalars()
                .all()
            )

            # Convert the records to a List schema model.
            return ListResponse(
                items=[
                    GetResponse.model_validate(record) for record in records
                ],  # convert the records to a list of GET schema models.
                total=total,
                page=page,
                limit=limit,
            )
        except SQLAlchemyError as e:
            message = "Database error in retrieving records"
            logger.exception(message)
            raise DatabaseError(message) from e
        except Exception as e:
            message = "Unexpected error in retrieving records"
            logger.exception(message)
            raise DatabaseError(message) from e

    async def create(self, request: CreateRequest) -> CreateResponse:
        """
        Create a new item in the table.

        Arguments:
            request: The request body for creating a new item in the table.

        Returns:
            The CreateResponse object after creating the item in the table.

        Raises:
            DatabaseError: If there's an error during the database operation.
        """
        try:
            # Create the record in the database
            record = await self._setitem(
                session=self.session,
                request=TableModel(
                    **request.model_dump(exclude_unset=True)
                ),  # convert the request to a database model instance.
            )
            # convert the record to a CREATE schema model.
            created_record = CreateResponse.model_validate(record.__dict__)
            # return the created record.
            return created_record
        except DatabaseError as e:
            message = "Database error in creating the prompt template"
            logger.exception(message)
            raise DatabaseError(message) from e

    async def delete(self, id: UUID4) -> DeleteResponse:
        """
        Soft Deletes an item from the table.

        Arguments:
            id: The ID of the item to delete.
        Returns:
            The DeleteResponse object after deleting the item from the table.

        Raises:
            DatabaseError: If there's an error during the database operation.
            NotFoundError: If the item with the provided ID is not found.
        """
        try:
            # Get the record from the database, then delete it.
            record = await self._getitem(session=self.session, id=id)
            record.is_deleted = True
            record.deleted_at = datetime.now(tz=timezone.utc)
            # Commit the changes to the database.
            await self.session.flush()
            # return the DELETE response.
            return DeleteResponse.model_validate(record)
        except NoResultFound as e:
            message = "Record with ID %s not found" % id
            logger.exception(message)
            raise NotFoundError(message) from e
        except DatabaseError as e:
            message = "Database error in deleting a record with ID %s" % id
            logger.exception(message)
            raise DatabaseError(message) from e

    async def get(self, id: UUID4) -> GetResponse:
        """
        Get an item by ID, annotated with read_count.

        Arguments:
            id: The ID of the item to retrieve.

        Returns:
            A GetResponse object after retrieving the item by id.

        Raises:
            DatabaseError: If there's an error during the database operation.
            NotFoundError: If the item with the provided ID is not found.
        """
        try:
            record = await self._getitem(session=self.session, id=id)
            count = await self.session.scalar(
                select(func.count()).where(ReadsModel.broadcast_id == id)
            )
            response = GetResponse.model_validate(record, from_attributes=True)
            response.read_count = count or 0
            return response
        except NotFoundError as e:
            message = "Record with ID %s not found" % id
            logger.exception(message)
            raise NotFoundError(message) from e
        except DatabaseError as e:
            message = "Database error in getting a record with ID %s" % id
            logger.exception(message)
            raise DatabaseError(message) from e

    async def update(
        self, id: UUID4, request: UpdateRequest
    ) -> UpdateResponse:
        """
        Update an existing item with matching id.

        Arguments:
            id: The ID of the item to update.
            request: The request body for updating a item matching the id.

        Returns:
            An UpdateResponse object after updating the item in the table.

        Raises:
            NotFoundError: If the item with the provided ID is not found.
            DatabaseError: If there's an error during the database operation.
        """
        try:
            # Get the record from the database and convert to CREATE schema
            record = await self._getitem(session=self.session, id=id)
            # Update the data fields for the record with the new values.
            record.update(
                **request.model_dump(exclude_unset=True, exclude_none=True)
            )
            # update the table with the new record and mark the updated_at
            # timestamp as the current time (done within the database).
            record = await self._setitem(session=self.session, request=record)
            # convert the record to a schema model.
            return UpdateResponse.model_validate(record)
        except NotFoundError as e:
            message = "Record with ID %s not found" % id
            logger.exception(message)
            raise NotFoundError(message) from e
        except DatabaseError as e:
            message = "Database error in updating a record with ID %s" % id
            logger.exception(message)
            raise DatabaseError(message) from e

    async def list(self, page: int = 1, limit: int = 20) -> ListResponse:
        """
        List all items from the database that are not archived.
        The list is sorted by the created_at field in descending order.

        Arguments:
            page: The page number to retrieve.
            limit: The max number of items per page.

        Returns:
            A ListResponse object containing the list of items which are not
            archived.

        Raises:
            DatabaseError: If there's an error during the database operation.
        """
        # Create a query to get all records from the database.
        query = select(TableModel).where(
            (
                TableModel.is_deleted == False  # noqa E712
            )
        )
        # Order the records by the created_at timestamp in descending order.
        order_by = (TableModel.created_at.desc(),)
        try:
            return await self._list(
                query=query, order_by=order_by, page=page, limit=limit
            )
        except DatabaseError as e:
            message = "Database error in getting a list of items"
            logger.exception(message)
            raise DatabaseError(message) from e

    def _build_search_filters(self, request: SearchRequest) -> Select:
        """Build the filtered query for broadcast search."""
        query = select(TableModel).where(
            TableModel.is_deleted == False  # noqa E712
        )

        if request.estate_id is not None:
            if request.include_global:
                query = query.where(
                    or_(
                        TableModel.estate_id == request.estate_id,
                        TableModel.estate_id.is_(None),
                    )
                )
            else:
                query = query.where(TableModel.estate_id == request.estate_id)
        if request.sender_id is not None:
            query = query.where(TableModel.sender_id == request.sender_id)
        if request.title is not None:
            query = query.where(
                func.lower(TableModel.title) == request.title.lower()
            )
        if request.priority is not None:
            query = query.where(
                func.lower(cast(TableModel.priority, String))
                == request.priority.value.lower()
            )
        if request.audience is not None:
            query = query.where(TableModel.audience.overlap(request.audience))
        if request.category is not None:
            query = query.where(
                func.lower(cast(TableModel.category, String))
                == request.category.value.lower()
            )
        if request.status is not None:
            query = query.where(TableModel.status == request.status)
        if request.expires_at is not None:
            query = query.where(TableModel.expires_at == request.expires_at)
        if request.exclude_expired:
            query = query.where(
                or_(
                    TableModel.expires_at.is_(None),
                    TableModel.expires_at > func.now(),
                )
            )
        if request.exclude_dismissed_by_user_id is not None:
            dismissed_subq = select(ReadsModel.broadcast_id).where(
                ReadsModel.user_id == request.exclude_dismissed_by_user_id,
                ReadsModel.is_dismissed.is_(True),
            )
            query = query.where(TableModel.id.not_in(dismissed_subq))
        if request.search is not None:
            pattern = f"%{request.search.lower()}%"
            query = query.where(
                or_(
                    func.lower(TableModel.title).like(pattern),
                    func.lower(TableModel.message).like(pattern),
                    func.lower(cast(TableModel.category, String)).like(
                        pattern
                    ),
                    cast(TableModel.audience, String).ilike(pattern),
                )
            )
        if request.from_date is not None:
            query = query.where(TableModel.created_at >= request.from_date)
        if request.to_date is not None:
            query = query.where(TableModel.created_at <= request.to_date)
        return query

    async def search(
        self, request: SearchRequest, page: int = 1, limit: int = 20
    ) -> ListResponse:
        """
        Filters items based on the provided search criteria and returns
        a list of them meeting the criteria, annotated with read_count.
        """
        query = self._build_search_filters(request)

        # Correlated subquery for read count
        read_count_subq = (
            select(func.count())
            .where(ReadsModel.broadcast_id == TableModel.id)
            .correlate(TableModel)
            .scalar_subquery()
            .label("read_count")
        )

        # Count total before pagination
        count_query = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count_query)

        # Paginated query with read_count annotation
        annotated = (
            query.add_columns(read_count_subq)
            .order_by(TableModel.created_at.desc())
            .limit(limit)
            .offset((page - 1) * limit)
        )

        try:
            rows = (await self.session.execute(annotated)).all()
            items = []
            for broadcast, read_count in rows:
                item = GetResponse.model_validate(
                    broadcast, from_attributes=True
                )
                item.read_count = read_count or 0
                items.append(item)
            return ListResponse(
                items=items,
                total=total,
                page=page,
                limit=limit,
            )
        except SQLAlchemyError as e:
            message = "Database error in searching for items"
            logger.exception(message)
            raise DatabaseError(message) from e
