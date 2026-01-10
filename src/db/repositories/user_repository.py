from sqlalchemy import select, insert, update, delete
from sqlalchemy.engine import Engine
from sqlalchemy.engine.result import Row
from typing import Optional

from src.db.models.user import user_table


class UserRepository:
    """Repository for user database operations"""
    
    def __init__(self, engine: Engine):
        self.engine = engine
    
    def get_by_id(self, user_id: int) -> Optional[Row]:
        """Get user by primary key ID"""
        with self.engine.connect() as conn:
            stmt = select(user_table).where(user_table.c.id == user_id)
            result = conn.execute(stmt)
            return result.fetchone()
    
    def get_by_tg_id(self, tg_id: int) -> Optional[Row]:
        """Get user by Telegram ID"""
        with self.engine.connect() as conn:
            stmt = select(user_table).where(user_table.c.tg_id == tg_id)
            result = conn.execute(stmt)
            return result.fetchone()
    
    def get_by_username(self, tg_username: str) -> Optional[Row]:
        """Get user by Telegram username"""
        with self.engine.connect() as conn:
            stmt = select(user_table).where(user_table.c.tg_username == tg_username)
            result = conn.execute(stmt)
            return result.fetchone()
    
    def create(self, tg_id: int, tg_username: Optional[str] = None, 
               height: Optional[float] = None, weight: Optional[float] = None) -> Row:
        """Create a new user"""
        with self.engine.connect() as conn:
            stmt = insert(user_table).values(
                tg_id=tg_id,
                tg_username=tg_username,
                height=height,
                weight=weight
            ).returning(user_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def update(self, user_id: int, tg_username: Optional[str] = None,
               height: Optional[float] = None, weight: Optional[float] = None) -> Optional[Row]:
        """Update user by ID"""
        with self.engine.connect() as conn:
            values = {}
            if tg_username is not None:
                values['tg_username'] = tg_username
            if height is not None:
                values['height'] = height
            if weight is not None:
                values['weight'] = weight
            
            if not values:
                return None
            
            stmt = update(user_table).where(
                user_table.c.id == user_id
            ).values(**values).returning(user_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def update_by_tg_id(self, tg_id: int, tg_username: Optional[str] = None,
                        height: Optional[float] = None, weight: Optional[float] = None) -> Optional[Row]:
        """Update user by Telegram ID"""
        with self.engine.connect() as conn:
            values = {}
            if tg_username is not None:
                values['tg_username'] = tg_username
            if height is not None:
                values['height'] = height
            if weight is not None:
                values['weight'] = weight
            
            if not values:
                return None
            
            stmt = update(user_table).where(
                user_table.c.tg_id == tg_id
            ).values(**values).returning(user_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def delete(self, user_id: int) -> bool:
        """Delete user by ID"""
        with self.engine.connect() as conn:
            stmt = delete(user_table).where(user_table.c.id == user_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount > 0
    
    def delete_by_tg_id(self, tg_id: int) -> bool:
        """Delete user by Telegram ID"""
        with self.engine.connect() as conn:
            stmt = delete(user_table).where(user_table.c.tg_id == tg_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount > 0
    
    def get_or_create(self, tg_id: int, tg_username: Optional[str] = None) -> tuple[Row, bool]:
        """Get existing user or create new one. Returns (user, created)"""
        user = self.get_by_tg_id(tg_id)
        if user:
            return user, False
        
        new_user = self.create(tg_id, tg_username)
        return new_user, True
