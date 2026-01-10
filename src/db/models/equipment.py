import sqlalchemy as sa
from sqlalchemy import ForeignKey
from .base import metadata

equipment_table = sa.Table(
    "equipment",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("location_id", sa.Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("type", sa.String, nullable=False),
    sa.Column("weight", sa.Float),
    sa.Column("max_weight", sa.Float),
    sa.UniqueConstraint("user_id", "location_id", "type", name="uq_user_location_equipment")
)