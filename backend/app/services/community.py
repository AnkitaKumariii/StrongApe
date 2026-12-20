from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from app.models.community import Community, CommunityMember
from app.schemas.community import CommunityCreate, CommunityUpdate
from app.core.errors import NotFoundException, BadRequestException, ForbiddenException

class CommunityService:
    @staticmethod
    async def create_community(db: AsyncSession, obj_in: CommunityCreate, creator_id: int) -> Community:
        # Check if name exists
        existing = await db.execute(select(Community).where(Community.name == obj_in.name))
        if existing.scalars().first():
            raise BadRequestException("A community with this name already exists")
            
        db_comm = Community(
            name=obj_in.name,
            description=obj_in.description,
            cover_image_url=obj_in.cover_image_url,
            category=obj_in.category
        )
        db.add(db_comm)
        try:
            await db.flush()  # get the id without committing

            # Auto-join creator as admin
            admin_member = CommunityMember(
                community_id=db_comm.id,
                user_id=creator_id,
                role="admin"
            )
            db.add(admin_member)
            await db.commit()
        except IntegrityError:
            # Someone created the same name between our check and the insert.
            await db.rollback()
            raise BadRequestException("A community with this name already exists")
        await db.refresh(db_comm)
        return db_comm

    @staticmethod
    async def update_community(
        db: AsyncSession,
        community_id: int,
        obj_in: CommunityUpdate,
        current_user_id: int
    ) -> dict:
        result = await db.execute(
            select(Community)
            .where(Community.id == community_id)
            .options(selectinload(Community.members))
        )
        comm = result.scalars().first()
        if not comm:
            raise NotFoundException("Community not found")

        # Check if current user is admin of this community
        is_admin = any(
            m.user_id == current_user_id and m.role == "admin"
            for m in comm.members
        )
        if not is_admin:
            raise ForbiddenException("Only community admins can edit this community")

        # Check name uniqueness if name is being changed
        if obj_in.name and obj_in.name != comm.name:
            existing = await db.execute(
                select(Community).where(Community.name == obj_in.name)
            )
            if existing.scalars().first():
                raise BadRequestException("A community with this name already exists")

        # Apply updates
        if obj_in.name is not None:
            comm.name = obj_in.name
        if obj_in.description is not None:
            comm.description = obj_in.description
        if obj_in.category is not None:
            comm.category = obj_in.category

        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise BadRequestException("A community with this name already exists")
        await db.refresh(comm)

        # Re-load members for fresh count
        result2 = await db.execute(
            select(Community)
            .where(Community.id == community_id)
            .options(selectinload(Community.members))
        )
        comm = result2.scalars().first()
        member_count = len(comm.members)

        return {
            "id": comm.id,
            "name": comm.name,
            "description": comm.description,
            "cover_image_url": comm.cover_image_url,
            "category": comm.category,
            "created_at": comm.created_at,
            "member_count": member_count,
            "is_member": True,
            "is_admin": True,
        }

    @staticmethod
    async def _serialize_many(db: AsyncSession, communities, user_id: int, joined: bool = False) -> List[dict]:
        """Member counts and the user's role, counted in the database."""
        ids = [c.id for c in communities]
        counts: dict = {}
        roles: dict = {}
        if ids:
            rows = await db.execute(
                select(CommunityMember.community_id, func.count())
                .where(CommunityMember.community_id.in_(ids))
                .group_by(CommunityMember.community_id)
            )
            counts = {cid: int(n) for cid, n in rows.all()}
            rows = await db.execute(
                select(CommunityMember.community_id, CommunityMember.role)
                .where(CommunityMember.community_id.in_(ids), CommunityMember.user_id == user_id)
            )
            roles = dict(rows.all())
        return [
            {
                "id": comm.id,
                "name": comm.name,
                "description": comm.description,
                "cover_image_url": comm.cover_image_url,
                "category": comm.category,
                "created_at": comm.created_at,
                "member_count": counts.get(comm.id, 0),
                "is_member": joined or comm.id in roles,
                "is_admin": roles.get(comm.id) == "admin",
            }
            for comm in communities
        ]

    @staticmethod
    async def list_communities(
        db: AsyncSession,
        current_user_id: int,
        category: Optional[str] = None,
        limit: int = 50,
        skip: int = 0,
    ) -> List[dict]:
        query = select(Community)
        if category:
            query = query.where(Community.category == category)
        result = await db.execute(
            query.order_by(Community.created_at.desc(), Community.id.desc()).offset(skip).limit(limit)
        )
        return await CommunityService._serialize_many(db, result.scalars().all(), current_user_id)

    @staticmethod
    async def list_joined_communities(
        db: AsyncSession, user_id: int, limit: int = 100, skip: int = 0
    ) -> List[dict]:
        result = await db.execute(
            select(Community)
            .join(CommunityMember, Community.id == CommunityMember.community_id)
            .where(CommunityMember.user_id == user_id)
            .order_by(CommunityMember.joined_at.desc(), Community.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return await CommunityService._serialize_many(db, result.scalars().all(), user_id, joined=True)

    @staticmethod
    async def join_community(db: AsyncSession, community_id: int, user_id: int) -> CommunityMember:
        comm_check = await db.execute(select(Community).where(Community.id == community_id))
        if not comm_check.scalars().first():
            raise NotFoundException("Community not found")
            
        member_check = await db.execute(
            select(CommunityMember).where(
                (CommunityMember.community_id == community_id) & 
                (CommunityMember.user_id == user_id)
            )
        )
        if member_check.scalars().first():
            raise BadRequestException("You are already a member of this community")
            
        new_member = CommunityMember(community_id=community_id, user_id=user_id, role="member")
        db.add(new_member)
        try:
            await db.commit()
        except IntegrityError:
            # A double click sent two joins at once; the first one won.
            await db.rollback()
            raise BadRequestException("You are already a member of this community")
        await db.refresh(new_member)
        return new_member

    @staticmethod
    async def get_community(db: AsyncSession, community_id: int, current_user_id: int) -> dict:
        result = await db.execute(
            select(Community)
            .where(Community.id == community_id)
            .options(selectinload(Community.members))
        )
        comm = result.scalars().first()
        if not comm:
            raise NotFoundException("Community not found")
            
        member_count = len(comm.members)
        is_member = any(m.user_id == current_user_id for m in comm.members)
        is_admin = any(
            m.user_id == current_user_id and m.role == "admin"
            for m in comm.members
        )
        
        return {
            "id": comm.id,
            "name": comm.name,
            "description": comm.description,
            "cover_image_url": comm.cover_image_url,
            "category": comm.category,
            "created_at": comm.created_at,
            "member_count": member_count,
            "is_member": is_member,
            "is_admin": is_admin,
        }

    @staticmethod
    async def delete_community(db: AsyncSession, community_id: int, current_user_id: int) -> None:
        result = await db.execute(
            select(Community)
            .where(Community.id == community_id)
            .options(selectinload(Community.members))
        )
        comm = result.scalars().first()
        if not comm:
            raise NotFoundException("Community not found")

        is_admin = any(
            m.user_id == current_user_id and m.role == "admin"
            for m in comm.members
        )
        if not is_admin:
            raise ForbiddenException("Only community admins can delete this community")

        await db.delete(comm)
        await db.commit()
