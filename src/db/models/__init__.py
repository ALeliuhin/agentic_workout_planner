# Import metadata first
from .base import metadata

# Import tables after metadata is defined
from .user import user_table
from .location import location_table
from .equipment import equipment_table

__all__ = [
    "metadata",
    "user_table",
    "location_table", 
    "equipment_table",
]