import sqlalchemy as sa
from .base import metadata

user_table = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("tg_id", sa.BigInteger, unique=True, nullable=False, index=True),
    sa.Column("tg_username", sa.String),
    sa.Column("height", sa.Float),
    sa.Column("weight", sa.Float)
)