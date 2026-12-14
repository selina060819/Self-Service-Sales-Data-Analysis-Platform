"""读取 .env、连接 MySQL，并使用 pyecharts 生成前端所需的图表配置。"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from pyecharts.charts import Bar, Line, Pie
from pyecharts import options as opts


# 1. 读取项目根目录中的配置，不把数据库密码写在代码里。
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')
MYSQL_HOST = os.getenv('MYSQL_HOST', '127.0.0.1')
MYSQL_PORT = int(os.getenv('MYSQL_PORT', '3306'))
MYSQL_USER = os.getenv('MYSQL_USER')
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD')
MYSQL_NAME = os.getenv('MYSQL_NAME')

if not MYSQL_USER or not MYSQL_NAME or MYSQL_PASSWORD is None:
    raise RuntimeError('数据库配置不完整，请检查 .env 中的 MYSQL_USER、MYSQL_PASSWORD、MYSQL_NAME')

# 2. 创建连接引擎；真正查询时才获取连接。
database_url = URL.create(
    drivername='mysql+pymysql',
    username=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    port=MYSQL_PORT,
    database=MYSQL_NAME,
    query={'charset': 'utf8mb4'},
)
engine = create_engine(
    database_url,
    pool_pre_ping=True,
    connect_args={'connect_timeout': 5, 'read_timeout': 10, 'write_timeout': 10},
)

COLORS = ['#ca578a', '#e49bb9', '#bb8bbf', '#efbbcf', '#dc7c9f']


def query_rows(sql, params=None):
    """执行固定 SQL；mappings 允许使用 row['amount'] 读取结果。"""
    with engine.connect() as connection:
        result = connection.execute(text(sql), params or {})
        return result.mappings().all()


def to_option(chart, has_data=True):
    """pyecharts 配置文本转成字典，交给视图的 JsonResponse。"""
    if not has_data:
        chart.set_global_opts(title_opts=opts.TitleOpts(
            subtitle='暂无符合条件的数据', pos_left='center'))
    return json.loads(chart.dump_options())


def top_products(limit=5):
    """保留原接口函数名，实际统计商品类别金额排行。"""
    rows = query_rows('''
        SELECT product_category AS name,
               SUM(total_purchase_amount) AS amount
        FROM cleaned_ecommerce_data
        WHERE product_category IS NOT NULL
          AND TRIM(product_category) <> ''
          AND total_purchase_amount IS NOT NULL
        GROUP BY product_category
        ORDER BY amount DESC, name ASC
        LIMIT :limit
    ''', {'limit': limit})
    names = [row['name'] for row in rows]
    amounts = [round(float(row['amount']) / 10000, 2) for row in rows]

    chart = (
        Bar()
        .add_xaxis(names)
        .add_yaxis('销售额', amounts, label_opts=opts.LabelOpts(is_show=False))
        .set_colors(COLORS)
        .set_global_opts(
            title_opts=opts.TitleOpts(title='商品类别销售额排行', pos_left='center'),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger='axis'),
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=20)),
            # 【修改点】只写单位，去掉 formatter
            yaxis_opts=opts.AxisOpts(name='金额 (万元)'),
        )
    )
    return to_option(chart, bool(rows))


def monthly_trend():
    """按年月汇总，避免把不同年份的同一个月合并。"""
    columns = query_rows("SHOW COLUMNS FROM cleaned_ecommerce_data LIKE 'purchase_date'")
    if not columns or str(columns[0]['Type']).lower().split('(')[0] not in ('date', 'datetime', 'timestamp'):
        raise ValueError('purchase_date 必须保存完整日期：当前字段不是 DATE/DATETIME/TIMESTAMP，无法按月份统计，请从原 CSV 重新导入完整日期。')
    rows = query_rows('''
        SELECT DATE_FORMAT(purchase_date, '%Y-%m') AS month,
               SUM(total_purchase_amount) AS amount
        FROM cleaned_ecommerce_data
        WHERE purchase_date IS NOT NULL
          AND total_purchase_amount IS NOT NULL
        GROUP BY DATE_FORMAT(purchase_date, '%Y-%m')
        ORDER BY month ASC
    ''')
    months = [row['month'] for row in rows]
    amounts = [round(float(row['amount']) / 10000, 2) for row in rows]

    chart = (
        Line()
        .add_xaxis(months)
        .add_yaxis('销售额', amounts,
                   label_opts=opts.LabelOpts(is_show=False),
                   areastyle_opts=opts.AreaStyleOpts(opacity=0.2))
        .set_colors(COLORS)
        .set_global_opts(
            title_opts=opts.TitleOpts(title='月度销售额趋势', pos_left='center'),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger='axis'),
            xaxis_opts=opts.AxisOpts(type_='category', boundary_gap=False),
            # 【修改点】只写单位，去掉 formatter
            yaxis_opts=opts.AxisOpts(name='金额 (万元)'),
        )
    )
    return to_option(chart, bool(rows))


def category_pie():
    """查询全部类别计算占比；负金额不能直接作为饼图扇区。"""
    rows = query_rows('''
        SELECT product_category AS name,
               SUM(total_purchase_amount) AS amount
        FROM cleaned_ecommerce_data
        WHERE product_category IS NOT NULL
          AND TRIM(product_category) <> ''
          AND total_purchase_amount IS NOT NULL
        GROUP BY product_category
        ORDER BY amount DESC, name ASC
    ''')
    pairs = [[row['name'], float(row['amount'])] for row in rows]
    if any(amount < 0 for _, amount in pairs):
        raise ValueError('类别汇总存在负金额，请先明确退货统计规则')
    chart = (
        Pie()
        .add('销售额', pairs, radius=['35%', '65%'], center=['50%', '50%'])
        .set_colors(COLORS)
        .set_global_opts(
            title_opts=opts.TitleOpts(title='商品类别销售额占比', pos_left='center', is_show=False),
            legend_opts=opts.LegendOpts(pos_bottom='0%', pos_left='center'),
            tooltip_opts=opts.TooltipOpts(trigger='item', formatter='{b}: {c} ({d}%)'),
        )
        .set_series_opts(label_opts=opts.LabelOpts(is_show=False))
    )
    return to_option(chart, bool(pairs) and any(value > 0 for _, value in pairs))

def payment_distribution():
    """统计不同支付方式的购买记录数，生成横向柱状图。"""

    # 1. 按支付方式分组，统计每组记录数
    rows = query_rows("""
        SELECT
            TRIM(payment_method) AS payment,
            COUNT(*) AS record_count
        FROM cleaned_ecommerce_data
        WHERE payment_method IS NOT NULL
          AND TRIM(payment_method) <> ''
        GROUP BY TRIM(payment_method)
        ORDER BY record_count ASC, payment ASC
    """)

    # 2. 整理类别名称和记录数量
    payments = [row["payment"] for row in rows]
    counts = [int(row["record_count"]) for row in rows]

    # 3. 创建横向柱状图
    chart = (
        Bar()
        .add_xaxis(payments)
        .add_yaxis(
            series_name="购买记录数",
            y_axis=counts,
            label_opts=opts.LabelOpts(
                is_show=True,
                position="right",
            ),
        )
        .reversal_axis()
        .set_colors(COLORS)
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="各支付方式购买记录数",
                pos_left="center",
                is_show=False
            ),
            legend_opts=opts.LegendOpts(
                is_show=False,
            ),
            tooltip_opts=opts.TooltipOpts(
                trigger="axis",
            ),
            xaxis_opts=opts.AxisOpts(
                name="记录数",
                min_interval=1,
            ),
            yaxis_opts=opts.AxisOpts(
                type_="category",
            ),
        )
    )

    # 4. 返回配置字典
    return to_option(chart, bool(rows))

def age_average_amount():
    """统计不同年龄段的平均每条购买记录金额。"""

    # 1. 将年龄划分为不同区间，再计算平均金额
    rows = query_rows("""
        SELECT
            CASE
                WHEN age < 18 THEN '18岁以下'
                WHEN age < 25 THEN '18—24岁'
                WHEN age < 35 THEN '25—34岁'
                WHEN age < 45 THEN '35—44岁'
                WHEN age < 55 THEN '45—54岁'
                ELSE '55岁及以上'
            END AS age_group,

            COUNT(*) AS record_count,

            ROUND(
                AVG(total_purchase_amount),
                2
            ) AS average_amount

        FROM cleaned_ecommerce_data

        WHERE age IS NOT NULL
          AND total_purchase_amount IS NOT NULL

        GROUP BY age_group

        ORDER BY MIN(age)
    """)

    # 2. 整理年龄段与平均金额
    age_groups = [row["age_group"] for row in rows]
    averages = [
        float(row["average_amount"])
        for row in rows
    ]

    # 3. 创建柱状图
    chart = (
        Bar()
        .add_xaxis(age_groups)
        .add_yaxis(
            series_name="平均购买金额",
            y_axis=averages,
            label_opts=opts.LabelOpts(
                is_show=True,
                position="top",
            ),
        )
        .set_colors(COLORS)
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="不同年龄段平均购买金额",
                subtitle="按购买记录计算，不含年龄或金额缺失的记录",
                pos_left="center",
            ),
            legend_opts=opts.LegendOpts(
                is_show=False,
            ),
            tooltip_opts=opts.TooltipOpts(
                trigger="axis",
            ),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(
                    rotate=20,
                ),
            ),
            yaxis_opts=opts.AxisOpts(
                name="平均金额",
            ),
        )
    )

    return to_option(chart, bool(rows))

def gender_pie():
    """统计男女比例"""
    rows = query_rows("""
        SELECT gender AS name, COUNT(*) AS count
        FROM cleaned_ecommerce_data
        WHERE gender IS NOT NULL AND TRIM(gender) <> ''
        GROUP BY gender
    """)
    pairs = [[row['name'], int(row['count'])] for row in rows]
    chart = (
        Pie()
        # 半径从 ['40%', '70%'] 改小一点，比如 ['30%', '55%']
        .add('性别分布', pairs, radius=['30%', '55%'])
        .set_colors(['#5470c6', '#ee6666', '#fac858'])
        .set_global_opts(
            title_opts=opts.TitleOpts(title='用户性别分布', pos_left='center'),
            legend_opts=opts.LegendOpts(pos_bottom='0%', pos_left='center'),
            tooltip_opts=opts.TooltipOpts(trigger='item', formatter='{b}: {c} ({d}%)'),
        )
    )
    return to_option(chart, bool(pairs))


def age_sales_bar():
    """统计不同年龄段的平均消费额"""
    rows = query_rows("""
        SELECT age AS name, ROUND(AVG(total_purchase_amount), 2) AS amount
        FROM cleaned_ecommerce_data
        WHERE age IS NOT NULL
        GROUP BY age
        ORDER BY age ASC
    """)
    ages = [str(row['name']) for row in rows]
    amounts = [float(row['amount']) for row in rows]

    if amounts:
        min_val = min(amounts)
        max_val = max(amounts)
        # 计算上下间距，并直接转为整数，防止小数引发渲染 Bug
        padding = int((max_val - min_val) * 0.15)  # 上下各留 15% 的空间
        if padding == 0: padding = 50

        y_min = int(min_val) - padding
        y_max = int(max_val) + padding
    else:
        y_min, y_max = 0, 1000

    chart = (
        Bar()
        .add_xaxis(ages)
        .add_yaxis('平均消费额', amounts, label_opts=opts.LabelOpts(is_show=False))
        .set_colors(['#c64a7f'])
        .set_global_opts(
            title_opts=opts.TitleOpts(title='各年龄段平均消费金额', pos_left='center'),
            xaxis_opts=opts.AxisOpts(name='年龄'),
            yaxis_opts=opts.AxisOpts(
                name='金额 (元)',
                min_=y_min,  # 传入整数最小值
                max_=y_max,  # 传入整数最大值
                axislabel_opts=opts.LabelOpts(formatter="{value}")
            ),
            tooltip_opts=opts.TooltipOpts(trigger='axis'),
            # 【关键修改】去掉了 datazoom，防止初始渲染冲突
        )
    )
    return to_option(chart, bool(rows))
