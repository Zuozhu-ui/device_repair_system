"""
设备检修知识检索与作业系统 - 配置文件
"""
import os
from pathlib import Path

# 项目根目录
ROOT_DIR = Path(__file__).parent.parent

# ==================== 知识库配置 ====================
KB_CONFIG = {
    "data_path": str(ROOT_DIR / "data" / "manual"),
    "allow_file_types": [".pdf", ".txt", ".md"],
    "chunk_size": 800,
    "chunk_overlap": 150,
    "separators": ["\n\n", "\n", "。", " ", ""],
}

# ==================== 向量数据库配置 ====================
CHROMA_CONFIG = {
    "collection_name": "repair_manual",
    "persist_directory": str(ROOT_DIR / "chroma_db"),
    "k": 5,
    "md5_hex_store": str(ROOT_DIR / "data" / "md5.text"),
}

# ==================== 大模型配置 ====================
MODEL_CONFIG = {
    "chat_model_name": "qwen3-max",
    "embedding_model_name": "text-embedding-v4",
}

# ==================== 服务配置 ====================
SERVER_CONFIG = {
    "host": "0.0.0.0",
    "port": 5000,
    "debug": True,
}

# ==================== 管理员配置 ====================
ADMIN_CONFIG = {
    "username": "admin",
    "password": "admin123",
}

# ==================== 文件上传配置 ====================
UPLOAD_CONFIG = {
    "upload_dir": str(ROOT_DIR / "uploads"),
    "allowed_extensions": [".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg"],
}
