import pandas as pd
import joblib
from sqlalchemy import create_engine, text
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
import os
from dotenv import load_dotenv
from pathlib import Path

# 读取 .env 配置
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
engine = create_engine(
    f"mysql+pymysql://{os.getenv('MYSQL_USER')}:{os.getenv('MYSQL_PASSWORD')}@{os.getenv('MYSQL_HOST')}:{os.getenv('MYSQL_PORT')}/{os.getenv('MYSQL_NAME')}?charset=utf8mb4")


def train_model():
    print("📡 正在从数据库读取数据并聚合客户特征...")
    # 提取特征：按客户ID分组，计算平均年龄、总消费、退货次数、是否流失
    sql = """
        SELECT 
            customer_id,
            AVG(age) AS avg_age,
            MAX(gender) AS gender,
            SUM(total_purchase_amount) AS total_spent,
            SUM(returns) AS return_count,
            MAX(churn) AS churn
        FROM cleaned_ecommerce_data
        GROUP BY customer_id
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(sql), conn)

    print(f"✅ 共提取 {len(df)} 名客户的聚合数据。")

    # 数据预处理
    df['gender'] = df['gender'].map({'Male': 1, 'Female': 0}).fillna(0)
    df = df.dropna()  # 丢弃缺失值

    X = df[['avg_age', 'gender', 'total_spent', 'return_count']]
    y = df['churn']

    # 划分训练集和测试集
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    print("🤖 正在训练随机森林模型...")
    model = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42)
    model.fit(X_train, y_train)

    # 评估模型
    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    print(f"🎯 模型准确率 (Accuracy): {acc * 100:.2f}%")

    # 保存模型
    model_path = os.path.join(os.path.dirname(__file__), 'churn_model.pkl')
    joblib.dump(model, model_path)
    print(f"💾 模型已保存至: {model_path}")


if __name__ == '__main__':
    train_model()