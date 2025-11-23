"""
SQL Runner
Original project comments:
- Execute SQL analysis files and return DataFrames for plotting or save as views.

my note: keep it simple—read SQL from files, execute, return resultframes.
"""
from sqlalchemy import create_engine, text
import pandas as pd
from pathlib import Path
from config import DB_URL, SQL_DIR

def _read_sql(path: Path) -> str:
    return path.read_text(encoding="utf-8")

def execute_query_file(file_name: str) -> pd.DataFrame:
    engine = create_engine(DB_URL, future=True)
    sql_text = _read_sql(SQL_DIR / file_name)
    with engine.begin() as conn:
        result = conn.execute(text(sql_text))
        df = pd.DataFrame(result.fetchall(), columns=result.keys())
    return df
