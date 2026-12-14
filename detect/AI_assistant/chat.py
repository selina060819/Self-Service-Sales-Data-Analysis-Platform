import re
import logging
from sqlalchemy import text

from .MyModel import MyModel
from .models import engine, schema_text as get_schema_text

logger = logging.getLogger(__name__)

# 使用MyModel 单例
model = MyModel.get_line_model()

# ============ 配置 ============
MAX_ROWS = 50
MAX_EXEC_MS = 15000
CELL_MAX_LEN = 200          # 单元格文本截断长度


def gen_sql(question: str) -> str:
    SQL_PROMPT = """你是 SQL 生成器。根据下面的数据库结构，把用户的问题翻译成一条 MySQL 的 SELECT 语句。

规则：
1. 只使用 schema 中存在的表和列，不要臆造表名或列名。
2. 表名、列名用反引号包裹，字符串用单引号。
3. 涉及"最近/最新/最大"时，按对应列倒序并加 LIMIT。
4. 聚合查询要给结果列起别名。
5. 不确定时宁可返回简单查询，也不要 JOIN 不存在的表。
6. 只输出一条 SQL，不要解释，不要 markdown 代码块，不要分号，不要注释。

数据库结构：
{schema}

用户问题：{question}
SQL："""

    raw = model.invoke(
        SQL_PROMPT.format(schema=get_schema_text(), question=question)
    ).content or ""
    return clean_sql(raw)


def clean_sql(raw: str) -> str:
    s = raw.strip()
    s = s.replace("```sql", "").replace("```", "").strip()
    # 去掉注释
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    s = re.sub(r"--[^\n]*", " ", s)
    # 注释去掉后再去末尾分号，避免残留分号触发“多语句”检查
    s = s.strip()
    return s.rstrip(";").strip()


# ============ 安全检查 ============
def is_safe(sql: str) -> bool:
    if not sql:
        return False
    if not re.match(r"^\s*SELECT", sql, re.I):
        return False
    if ";" in sql:                       # 禁止多语句
        return False
    return True


# ============ 执行 ============
def run_sql(sql: str):
    """返回 (columns, rows, total_shown)。执行失败抛异常。"""
    wrapped = f"SELECT * FROM ({sql}) AS _sub LIMIT {MAX_ROWS}"
    with engine.connect() as conn:
        try:
            conn.execute(text(f"SET SESSION MAX_EXECUTION_TIME={MAX_EXEC_MS}"))#限制查询时间
        except Exception:
            pass  # 老版本 MySQL 不支持，忽略
        result = conn.execute(text(wrapped))
        columns = list(result.keys())
        rows = result.fetchmany(MAX_ROWS)
    return columns, rows, len(rows)


# ============ 结果格式化 ============
def format_result(columns, rows) -> str:
    def cell(v):
        if v is None:
            return ""
        s = str(v)
        return s if len(s) <= CELL_MAX_LEN else s[:CELL_MAX_LEN] + "..."

    lines = [" | ".join(columns)]
    for row in rows:
        lines.append(" | ".join(cell(v) for v in row))
    return "\n".join(lines)


# ============ 结果解读 ============
def summarize(question: str, columns, rows) -> str:
    ANSWER_PROMPT = """你是数据解读助手。根据用户问题和查询结果，用简洁中文回答。

要求：
1. 先给一句话结论，再给关键数据支撑。
2. 数字用合理精度，例如 1234567 说成"约 123 万"，不要原样念出。
3. 只依据给定结果，不要推测结果之外的信息。
4. 不要输出 SQL，不要提"查询结果""表格"这类字眼，像正常对话一样回答。
5. 总展示行数：{shown}（若达到上限 {max_rows}，说明可能还有更多数据）。

用户问题：{question}

数据（每行一条记录，第一行为列名）：
{result}
"""
    result_text = format_result(columns, rows)
    return model.invoke(
        ANSWER_PROMPT.format(
            question=question,
            result=result_text,
            shown=len(rows),
            max_rows=MAX_ROWS,
        )
    ).content.strip()


def summarize_empty(question: str) -> str:
    PROMPT = """用户的问题是：{question}
数据库查询没有返回任何数据。请用一句简洁的中文说明"没有查到相关数据"，并提示可能是条件过严或该时间段无记录。不要编造数据。"""
    try:
        return model.invoke(PROMPT.format(question=question)).content.strip()
    except Exception:
        return "没有查到相关数据，可能是筛选条件过严或该时间段没有记录。"


# ============ 自修复 ============
def repair_sql(question: str, sql: str, error: Exception) -> str:
    FIX_PROMPT = """下面的 SQL 执行时出错，请修正后只输出一条 SQL（不要解释、不要代码块、不要分号）。

数据库结构：
{schema}

用户问题：{question}

出错的 SQL：
{sql}

错误信息：
{error}
SQL："""
    raw = model.invoke(
        FIX_PROMPT.format(
            schema=get_schema_text(), question=question, sql=sql, error=str(error)
        )
    ).content or ""
    return clean_sql(raw)


# ============ 主入口 ============
def chat(question: str) -> str:
    try:
        # 1. 生成 SQL
        sql = gen_sql(question)

        # 2. 安全检查
        if not is_safe(sql):
            return "抱歉，这个问题我暂时无法转换成查询。"

        # 3. 执行，失败则修复一次
        try:
            columns, rows, _ = run_sql(sql)
        except Exception as e:
            logger.warning("SQL 执行失败，尝试修复：%s | SQL=%s", e, sql)
            sql2 = repair_sql(question, sql, e)
            if not is_safe(sql2):
                return "抱歉，这个问题我暂时无法转换成查询。"
            try:
                columns, rows, _ = run_sql(sql2)
            except Exception as e2:
                logger.error("修复后仍失败：%s | SQL=%s", e2, sql2)
                return "查询出错了，请换个问法试试。"

        # 4. 空结果
        if not rows:
            return summarize_empty(question)

        # 5. 解读
        return summarize(question, columns, rows)

    except Exception as e:
        logger.exception("chat 处理异常：%s", e)
        return "查询出错了，请换个问法试试。"
