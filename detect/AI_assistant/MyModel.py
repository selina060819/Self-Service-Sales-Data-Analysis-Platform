"""你原来的 MyModel 单例；只改了 .env 的读取位置，兼容当前项目的变量命名。"""
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

import os

# MyModel.py 位于 AI_assistant/ 下，.env 在项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def get_env(*names, default=""):
    for name in names:
        value = os.getenv(name)
        if value:
            return value.strip()
    return default


class MyModel:
    _model = None

    @staticmethod
    def get_line_model():
        if MyModel._model is None:
            model_name = get_env("model", "MODEL_NAME")
            api_key = get_env("api_key", "OPENAI_API_KEY")
            base_url = get_env("base_url", "OPENAI_BASE_URL")

            if not all([model_name, api_key, base_url]):
                raise RuntimeError(
                    "模型配置不完整，请检查项目根目录 .env 中的 model、api_key、base_url"
                )

            MyModel._model = ChatOpenAI(
                model=model_name,
                api_key=api_key,
                base_url=base_url,
                temperature=0.7,
                streaming=True,
                timeout=30,
                max_retries=0,
            )
        return MyModel._model
