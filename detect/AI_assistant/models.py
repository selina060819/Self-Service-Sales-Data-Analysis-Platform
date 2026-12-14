from django.db import models

# Create your models here.
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine,text
from pathlib import Path

# 显式读取项目根目录的 .env，避免误读 AI_assistant 目录里的旧配置
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
#构建只读数据库链接
engine = create_engine(
f"mysql+pymysql://{os.getenv('MYSQL_USER')}:{os.getenv('MYSQL_PASSWORD')}"
f"@{os.getenv('MYSQL_HOST')}:{os.getenv('MYSQL_PORT')}/{os.getenv('MYSQL_NAME')}"
f"?charset=utf8mb4",
pool_pre_ping=True,
)
#从 MySQL 数据库中读取所有表及其字段结构，拼成一段纯文本的 schema 描述
def schema_text():
    with engine.connect() as conn:
        tables = [row[0] for row in conn.execute(text("SHOW TABLES")).fetchall()]
        parts = []
        for table in tables:
            columns = conn.execute(text(f"SHOW FULL COLUMNS FROM `{table}`")).fetchall()
            col_text = ", ".join(f"{c[0]}({c[1]})" for c in columns)
            parts.append(f"表 {table}: {col_text}")
    return "\n".join(parts)

