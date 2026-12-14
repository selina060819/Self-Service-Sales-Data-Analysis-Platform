# 电商数据分析与智能问答平台

基于 Django 的电商销售数据分析系统，提供可视化看板、自然语言智能问答、客户流失预测和报表导出。

## 主要功能

- **可视化看板**：商品类别销售额排行、月度销售趋势、类别占比、支付方式分布、年龄段消费分析等，结果缓存到 Redis。
- **智能问答（AI_assistant）**：用中文提问，系统自动生成 SQL 查询 MySQL，并用自然语言回答。含 Schema 注入防幻觉、SELECT 白名单校验、SQL 自修复等机制。
- **客户流失预测**：随机森林模型，识别高流失风险客户。
- **报表导出**：一键导出多维度经营分析 Excel 报表。
- **邮箱验证码登录**：QQ 邮箱 SMTP 发送验证码，Redis 缓存，会话校验。

## 技术栈

| 层次 | 技术 |
|---|---|
| 后端 | Python 3.10+ / Django 5.2 |
| 数据库 | MySQL（业务数据，SQLAlchemy 直连）/ SQLite（Django 认证会话）/ Redis（缓存） |
| 大模型 | 通义千问 qwen-max，通过 DashScope 的 OpenAI 兼容接口调用 |
| 前端 | 原生 HTML/JS + ECharts + Live2D 看板娘 |
| 机器学习 | scikit-learn 随机森林 + joblib |

## 目录结构

```
detect (2)(1)/
├── detect/                      # Django 项目根目录（manage.py 所在处）
│   ├── detect/                  # 项目配置（settings.py / urls.py）
│   ├── AI_assistant/            # 智能问答模块（本次答辩重点）
│   │   ├── MyModel.py           # 大模型单例封装
│   │   ├── models.py            # MySQL 连接 + 表结构提取
│   │   ├── chat.py              # 核心问答逻辑（生成SQL→校验→执行→解读→自修复）
│   │   ├── views.py             # HTTP 接口
│   │   └── urls.py              # /api/ai/ 路由
│   ├── appname/                 # 图表、登录、流失预测、报表导出
│   ├── frontend/                # 前端页面与静态资源
│   ├── cleaned_ecommerce_data.csv
│   ├── .env.example             # 配置模板（复制为 .env 后填真实值）
│   └── manage.py
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
cd detect
pip install -r requirements.txt
```

### 2. 准备 MySQL 数据库

创建数据库 `cleaned_ecommerce_data`，并导入项目自带的 `cleaned_ecommerce_data.csv`，表名为 `cleaned_ecommerce_data`。字段结构：

```sql
CREATE DATABASE cleaned_ecommerce_data DEFAULT CHARACTER SET utf8mb4;
USE cleaned_ecommerce_data;
CREATE TABLE cleaned_ecommerce_data (
  customer_id INT,
  purchase_date DATETIME,
  product_category VARCHAR(50),
  product_price DECIMAL(10,2),
  quantity INT,
  total_purchase_amount DECIMAL(10,2),
  payment_method VARCHAR(50),
  returns TINYINT,
  customer_name VARCHAR(100),
  age DECIMAL(4,1),
  gender VARCHAR(20),
  churn TINYINT
) DEFAULT CHARSET utf8mb4;
-- 再用 LOAD DATA / Navicat / Workbench 导入 CSV，注意去掉首行表头
```

> 注意：`purchase_date` 必须是 `DATETIME`/`DATE` 类型，否则月度趋势图会拒绝统计。

### 3. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入真实值：

```
model=qwen4-max
api_key=你的阿里云DashScope_API_KEY
base_url=https://dashscope.aliyuncs.com/compatible-mode/v1
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=你的MySQL密码
MYSQL_NAME=cleaned_ecommerce_data
```

> `.env` 已被 `.gitignore` 忽略，不会上传。请勿把真实密钥提交到仓库。

### 4. 配置邮箱（可选，用于验证码登录）

在 `detect/appname/` 下新建 `local_config.py`（该文件已被忽略）：

```python
MAIL_FROM = '你的QQ邮箱@qq.com'
MAIL_AUTH_CODE = '你的QQ邮箱SMTP授权码'
```

### 5. 启动 Redis 并初始化

```bash
# 先启动本机 Redis（默认 127.0.0.1:6379）
python manage.py migrate
python manage.py runserver 8000
```

浏览器访问 <http://127.0.0.1:8000/>。

## 核心接口

| 路径 | 方法 | 说明 |
|---|---|---|
| `/api/ai/csrf/` | GET | 获取 CSRF Token |
| `/api/ai/chat/` | POST | 智能问答，请求体 `{"question": "..."}` |
| `/api/send_vcode/` | POST | 发送邮箱验证码 |
| `/api/login/` | POST | 验证码登录 |
| `/api/session/` | GET | 查询登录状态 |
| `/api/chart/kpi/` | GET | 核心 KPI（需登录） |
| `/api/chart/top-products/` | GET | 商品类别销售额排行（需登录） |
| `/api/chart/monthly-trend/` | GET | 月度销售趋势（需登录） |
| `/api/chart/ml-predict/` | GET | 流失客户预测（需登录） |
| `/api/chart/export-excel/` | GET | 导出 Excel 报表（需登录） |

> 其余图表接口：`category-pie/`、`payment-distribution/`、`age-average-amount/`、`gender-pie/`、`age-sales/`，均在 `/api/chart/` 下。

## 安全说明

- 大模型生成的 SQL 只放行 `SELECT`，禁止多语句，强制 `LIMIT 50` 与 15 秒执行超时。
- 数据库密码、API Key、邮箱授权码、Django SECRET_KEY 均不写入代码，不在仓库中保存。
- 克隆本仓库后必须自行创建 `.env` 和 `local_config.py` 才能正常运行。
