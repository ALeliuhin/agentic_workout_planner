from sqlalchemy import select, insert, update, delete
from sqlalchemy.engine import Engine
from sqlalchemy.engine.result import Row
from typing import Optional, List

from src.db.models.equipment import equipment_table


class EquipmentRepository:
    """Repository for equipment database operations"""
    
    def __init__(self, engine: Engine):
        self.engine = engine
    
    def get_by_id(self, equipment_id: int) -> Optional[Row]:
        """Get equipment by primary key ID"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(equipment_table.c.id == equipment_id)
            result = conn.execute(stmt)
            return result.fetchone()
    
    def get_by_user_id(self, user_id: int) -> List[Row]:
        """Get all equipment for a user"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(equipment_table.c.user_id == user_id)
            result = conn.execute(stmt)
            return result.fetchall()
    
    def get_by_location_id(self, location_id: int) -> List[Row]:
        """Get all equipment at a location"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(equipment_table.c.location_id == location_id)
            result = conn.execute(stmt)
            return result.fetchall()
    
    def get_by_user_and_location(self, user_id: int, location_id: int) -> List[Row]:
        """Get all equipment for a user at a specific location"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(
                equipment_table.c.user_id == user_id,
                equipment_table.c.location_id == location_id
            )
            result = conn.execute(stmt)
            return result.fetchall()
    
    def get_by_type(self, user_id: int, equipment_type: str) -> List[Row]:
        """Get equipment by user ID and type"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(
                equipment_table.c.user_id == user_id,
                equipment_table.c.type == equipment_type
            )
            result = conn.execute(stmt)
            return result.fetchall()
    
    def get_by_user_location_and_type(self, user_id: int, location_id: int, 
                                      equipment_type: str) -> Optional[Row]:
        """Get specific equipment by user, location, and type"""
        with self.engine.connect() as conn:
            stmt = select(equipment_table).where(
                equipment_table.c.user_id == user_id,
                equipment_table.c.location_id == location_id,
                equipment_table.c.type == equipment_type
            )
            result = conn.execute(stmt)
            return result.fetchone()
    
    def create(self, user_id: int, location_id: int, equipment_type: str,
               weight: Optional[float] = None, max_weight: Optional[float] = None) -> Row:
        """Create a new equipment entry"""
        with self.engine.connect() as conn:
            stmt = insert(equipment_table).values(
                user_id=user_id,
                location_id=location_id,
                type=equipment_type,
                weight=weight,
                max_weight=max_weight
            ).returning(equipment_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def update(self, equipment_id: int, weight: Optional[float] = None,
               max_weight: Optional[float] = None) -> Optional[Row]:
        """Update equipment by ID"""
        with self.engine.connect() as conn:
            values = {}
            if weight is not None:
                values['weight'] = weight
            if max_weight is not None:
                values['max_weight'] = max_weight
            
            if not values:
                return None
            
            stmt = update(equipment_table).where(
                equipment_table.c.id == equipment_id
            ).values(**values).returning(equipment_table)
            result = conn.execute(stmt)
            conn.commit()
            return result.fetchone()
    
    def delete(self, equipment_id: int) -> bool:
        """Delete equipment by ID"""
        with self.engine.connect() as conn:
            stmt = delete(equipment_table).where(equipment_table.c.id == equipment_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount > 0
    
    def delete_by_user_id(self, user_id: int) -> int:
        """Delete all equipment for a user. Returns number of deleted rows"""
        with self.engine.connect() as conn:
            stmt = delete(equipment_table).where(equipment_table.c.user_id == user_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount
    
    def delete_by_location_id(self, location_id: int) -> int:
        """Delete all equipment at a location. Returns number of deleted rows"""
        with self.engine.connect() as conn:
            stmt = delete(equipment_table).where(equipment_table.c.location_id == location_id)
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount
    
    def get_or_create(self, user_id: int, location_id: int, equipment_type: str,
                     weight: Optional[float] = None, max_weight: Optional[float] = None) -> tuple[Row, bool]:
        """Get existing equipment or create new one. Returns (equipment, created)"""
        equipment = self.get_by_user_location_and_type(user_id, location_id, equipment_type)
        if equipment:
            return equipment, False
        
        new_equipment = self.create(user_id, location_id, equipment_type, weight, max_weight)
        return new_equipment, True
