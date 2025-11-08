import sqlalchemy as sa

metadata = sa.MetaData()

user_table = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("tg_id", sa.BigInteger),
    sa.Colums("tg_username", sa.String)
)