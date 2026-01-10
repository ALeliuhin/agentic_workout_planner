import sqlalchemy as sa
from sqlalchemy import ForeignKey
from .base import metadata

location_table = sa.Table(
    "locations",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("name", sa.String, nullable=False),
    sa.Column("type", sa.String),
    sa.UniqueConstraint("user_id", "name", name="uq_user_location")
)