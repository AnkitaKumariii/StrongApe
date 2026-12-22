from sqlalchemy.exc import IntegrityError
from typing import Optional, List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func
from app.models.post import Post, PostLike
from app.models.comment import PostComment
from app.services.notification import NotificationService
from app.models.user import User
from app.schemas.post import PostCreate
from app.core.errors import NotFoundException, ForbiddenException

class PostService:
    @staticmethod
    async def create_post(db: AsyncSession, user_id: int, obj_in: PostCreate) -> Post:
        db_post = Post(
            user_id=user_id,
            content=obj_in.content,
            post_type=obj_in.post_type,
            post_metadata=None,
            media_url=obj_in.media_url
        )
        db.add(db_post)
        await db.commit()
        await db.refresh(db_post)
        
        # Load author relationship
        result = await db.execute(
            select(Post)
            .where(Post.id == db_post.id)
            .options(selectinload(Post.author))
        )
        return result.scalars().first()

    @staticmethod
    async def list_posts(
        db: AsyncSession,
        current_user_id: int,
        limit: int = 20,
        skip: int = 0,
        author_id: Optional[int] = None,
        post_type: Optional[str] = None,
    ) -> List[dict]:
        # Query posts sorted by date, optionally for one author and/or type
        query = select(Post).options(selectinload(Post.author))
        if author_id is not None:
            query = query.where(Post.user_id == author_id)
        if post_type is not None:
            query = query.where(Post.post_type == post_type)
        result = await db.execute(
            query.order_by(Post.created_at.desc(), Post.id.desc()).offset(skip).limit(limit)
        )
        posts = result.scalars().all()
        return await PostService._serialize(db, posts, current_user_id)

    @staticmethod
    async def _serialize(db: AsyncSession, posts, current_user_id: int) -> List[dict]:
        # Count likes and comments in the database instead of loading every like row.
        ids = [p.id for p in posts]
        comment_counts: dict = {}
        like_counts: dict = {}
        liked: set = set()
        if ids:
            rows = await db.execute(
                select(PostComment.post_id, func.count())
                .where(PostComment.post_id.in_(ids))
                .group_by(PostComment.post_id)
            )
            comment_counts = {pid: int(n) for pid, n in rows.all()}
            rows = await db.execute(
                select(PostLike.post_id, func.count())
                .where(PostLike.post_id.in_(ids))
                .group_by(PostLike.post_id)
            )
            like_counts = {pid: int(n) for pid, n in rows.all()}
            rows = await db.execute(
                select(PostLike.post_id)
                .where(PostLike.post_id.in_(ids), PostLike.user_id == current_user_id)
            )
            liked = set(rows.scalars().all())

        feed_posts = []
        for post in posts:
            feed_posts.append({
                "id": post.id,
                "user_id": post.user_id,
                "content": post.content,
                "post_type": post.post_type,
                "post_metadata": post.post_metadata,
                "media_url": post.media_url,
                "created_at": post.created_at,
                "author": post.author,
                "likes_count": like_counts.get(post.id, 0),
                "has_liked": post.id in liked,
                "comments_count": comment_counts.get(post.id, 0),
            })
        return feed_posts

    @staticmethod
    async def get_post(db: AsyncSession, post_id: int, current_user_id: int) -> dict:
        result = await db.execute(
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.author))
        )
        post = result.scalars().first()
        if not post:
            raise NotFoundException("Post not found")
        return (await PostService._serialize(db, [post], current_user_id))[0]

    @staticmethod
    async def list_comments(db: AsyncSession, post_id: int, limit: int = 100) -> List[PostComment]:
        if not await db.scalar(select(Post.id).where(Post.id == post_id)):
            raise NotFoundException("Post not found")
        result = await db.execute(
            select(PostComment)
            .where(PostComment.post_id == post_id)
            .options(selectinload(PostComment.author))
            .order_by(PostComment.created_at.asc(), PostComment.id.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def add_comment(db: AsyncSession, post_id: int, user_id: int, content: str) -> PostComment:
        post = (await db.execute(select(Post).where(Post.id == post_id))).scalars().first()
        if not post:
            raise NotFoundException("Post not found")
        comment = PostComment(post_id=post_id, user_id=user_id, content=content)
        db.add(comment)
        await NotificationService.notify(
            db, user_id=post.user_id, actor_id=user_id, type="comment", post_id=post_id,
            text=content[:120],
        )
        await db.commit()
        result = await db.execute(
            select(PostComment).where(PostComment.id == comment.id).options(selectinload(PostComment.author))
        )
        return result.scalars().first()

    @staticmethod
    async def delete_comment(db: AsyncSession, post_id: int, comment_id: int, user_id: int) -> None:
        result = await db.execute(
            select(PostComment)
            .where((PostComment.id == comment_id) & (PostComment.post_id == post_id))
            .options(selectinload(PostComment.post))
        )
        comment = result.scalars().first()
        if not comment:
            raise NotFoundException("Comment not found")
        # The commenter or the post's author may remove a comment.
        if user_id not in (comment.user_id, comment.post.user_id):
            raise ForbiddenException("You can't delete this comment")
        await db.delete(comment)
        await db.commit()

    @staticmethod
    async def toggle_like(db: AsyncSession, post_id: int, user_id: int) -> Tuple[bool, int]:
        # Check if post exists
        post_check = await db.execute(select(Post).where(Post.id == post_id))
        post = post_check.scalars().first()
        if not post:
            raise NotFoundException("Post not found")
            
        # Check if user already liked
        like_check = await db.execute(
            select(PostLike).where((PostLike.post_id == post_id) & (PostLike.user_id == user_id))
        )
        existing_like = like_check.scalars().first()
        
        if existing_like:
            # Unlike
            await db.delete(existing_like)
            liked = False
        else:
            # Like
            new_like = PostLike(post_id=post_id, user_id=user_id)
            db.add(new_like)
            liked = True
            await NotificationService.notify(
                db, user_id=post.user_id, actor_id=user_id, type="like", post_id=post_id
            )

        try:
            await db.commit()
        except IntegrityError:
            # A second tap raced this one and already saved the like: keep it liked.
            await db.rollback()
            liked = True
        
        # Recalculate likes count
        count_res = await db.execute(
            select(func.count()).select_from(PostLike).where(PostLike.post_id == post_id)
        )
        likes_count = count_res.scalar_one()
        
        return liked, likes_count

    @staticmethod
    async def delete_post(db: AsyncSession, user_id: int, post_id: int) -> bool:
        result = await db.execute(select(Post).where(Post.id == post_id))
        post = result.scalars().first()
        if not post:
            raise NotFoundException("Post not found")
        if post.user_id != user_id:
            raise ForbiddenException("You do not have permission to delete this post")
        
        await db.delete(post)
        await db.commit()
        return True
