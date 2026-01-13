from sqlalchemy import select, insert, update, delete
from sqlalchemy.engine import Engine
from sqlalchemy.engine.result import Row
from typing import Optional, List

from src.db.models.location import location_table


class LocationRepository:
    """Repository for location database operations"""
    
    def __init__(self, engine: Engine):
        self.engine = engine
    
    def get_by_id(self, location_id: int) -> Optional[Row]:
        """Get location by primary key ID"""
        with self.engine.connect() as conn:
            stmt = select(location_table).where(location_table.c.id == location_id)
            result = conn.execute(stmt)
            return result.fetchone()
    
    def get_by_user_id(self, user_id: int) -> List[Row]:
        """Get all locations for a user"""
        with self.engine.connect() as conn:
            stmt = select(location_table).where(location_table.c.user_id == user_id)
            result = conn.execute(stmt)
            return result.fetchall()
    
    def get_by_user_and_name(self, user_id: int, name: str) -> Optional[Row]:
        """Get location by user ID and name"""
        with self.engine.connect() as conn:
            stmt = select(location_table).where(
                location_table.c.user_id == user_id,
                location_table.c.name == name
            )
            result = conn.execute(stmt)
            return result.fetchone()
    
    def get_by_type(self, user_id: int, location_type: str) -> List[Row]:
        """Get locations by user ID and type"""
        with self.engine.connect() as conn:
            stmt = select(location_table).where(
                location_table.c.user_id == user_id,
                location_table.c.type == location_type
            )
            result = conn.execute(stmt)
            return result.fetchall()
    
    def create(self, user_id: int, name: str, location_type: Optional[str] = None) -> Row:
        """Create a new location"""
        with self.engine.connect() as conn:
            stmt = insert(location_table).values(
                user_id=user_id,
                name=name,
                type=location_type
            ).returning(location_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def update(self, location_id: int, name: Optional[str] = None,
               location_type: Optional[str] = None) -> Optional[Row]:
        """Update location by ID"""
        with self.engine.connect() as conn:
            values = {}
            if name is not None:
                values['name'] = name
            if location_type is not None:
                values['type'] = location_type
            
            if not values:
                return None
            
            stmt = update(location_table).where(
                location_table.c.id == location_id
            ).values(**values).returning(location_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def delete(self, location_id: int) -> bool:
        """Delete location by ID"""
        with self.engine.connect() as conn:
            stmt = delete(location_table).where(location_table.c.id == location_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount > 0
    
    def delete_by_user_id(self, user_id: int) -> int:
        """Delete all locations for a user. Returns number of deleted rows"""
        with self.engine.connect() as conn:
            stmt = delete(location_table).where(location_table.c.user_id == user_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount
    
    def get_or_create(self, user_id: int, name: str, location_type: Optional[str] = None) -> tuple[Row, bool]:
        """Get existing location or create new one. Returns (location, created)"""
        location = self.get_by_user_and_name(user_id, name)
        if location:
            return location, False
        
        new_location = self.create(user_id, name, location_type)
        return new_location, True
