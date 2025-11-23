"""
DB Loader
Original project comments:
- Load processed dataframe into SQL table with proper dtypes and chunking.

my note: default to SQLite; can swap DB_URL to postgres/mysql without code changes.
"""
from sqlalchemy import create_engine
import pandas as pd
from config import DB_URL, DB_TABLE, WRITE_IF_EXISTS, TO_SQL_CHUNKSIZE

def load_dataframe_to_db(df: pd.DataFrame) -> None:
    engine = create_engine(DB_URL, future=True)
    with engine.begin() as conn:
        df.to_sql(
            DB_TABLE,
            con=conn,
            if_exists=WRITE_IF_EXISTS,
            index=False,
            chunksize=TO_SQL_CHUNKSIZE,
            method="multi",
        )
