"""
设备检修知识检索与作业系统 - 模型工厂
"""
import logging
import sys
import os

# 临时抑制 dashscope 的 print 调试输出
_devnull = open(os.devnull, 'w')
_old_stdout = sys.stdout
sys.stdout = _devnull

from langchain_community.embeddings import DashScopeEmbeddings
from langchain_community.chat_models import ChatTongyi

sys.stdout = _old_stdout
_devnull.close()

logging.getLogger("dashscope").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

from backend.config import MODEL_CONFIG


class ChatModelFactory:
    @staticmethod
    def generator() -> ChatTongyi:
        return ChatTongyi(model=MODEL_CONFIG["chat_model_name"])


class EmbeddingModelFactory:
    @staticmethod
    def generator() -> DashScopeEmbeddings:
        return DashScopeEmbeddings(model=MODEL_CONFIG["embedding_model_name"])


chat_model = ChatModelFactory.generator()
embed_model = EmbeddingModelFactory.generator()
