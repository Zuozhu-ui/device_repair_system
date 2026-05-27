"""
设备检修知识检索与作业系统 - Flask 主应用
"""
import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, render_template, send_from_directory
from flask_cors import CORS
from pathlib import Path
from datetime import timedelta

from backend.config import SERVER_CONFIG
from backend.api.search_api import search_bp, init_search
from backend.api.knowledge_api import knowledge_bp
from backend.api.vision_api import vision_bp
from backend.api.auth_api import auth_bp

# 项目根目录
ROOT_DIR = Path(__file__).parent.parent

app = Flask(__name__,
    template_folder=str(ROOT_DIR / "frontend"),
    static_folder=str(ROOT_DIR / "frontend")
)
app.secret_key = "device_repair_system_secret_2026"
app.permanent_session_lifetime = timedelta(hours=8)
CORS(app)

# 注册蓝图
app.register_blueprint(search_bp)
app.register_blueprint(knowledge_bp)
app.register_blueprint(vision_bp)
app.register_blueprint(auth_bp)


# ==================== 页面路由 ====================

@app.route("/")
def index():
    """首页"""
    return send_from_directory(str(ROOT_DIR / "frontend"), "index.html")


@app.route("/guide")
def guide_page():
    """作业指引页面"""
    return send_from_directory(str(ROOT_DIR / "frontend"), "guide.html")


@app.route("/knowledge")
def knowledge_page():
    """知识管理页面"""
    return send_from_directory(str(ROOT_DIR / "frontend"), "knowledge.html")


@app.route("/vision")
def vision_page():
    """视觉识别页面"""
    return send_from_directory(str(ROOT_DIR / "frontend"), "vision.html")


@app.route("/admin")
def admin_page():
    """管理员登录页面"""
    return send_from_directory(str(ROOT_DIR / "frontend"), "admin.html")


# ==================== 初始化 ====================

def init_system():
    """系统初始化"""
    print("=" * 60)
    print("  设备检修知识检索与作业系统")
    print("=" * 60)

    # 初始化 RAG 服务
    print("\n[1/2] 初始化检索服务...")
    init_search(app)
    print("  [+] 检索服务初始化完成")

    # 加载知识库
    print("\n[2/2] 加载知识库...")
    from backend.rag.vector_store import VectorStoreService
    vs = VectorStoreService()
    result = vs.load_data_directory()
    print(f"  [+] 成功加载 {result['success']} 个文件, {result['total_chunks']} 个知识块")
    if result["skipped"] > 0:
        print(f"  [-] {result['skipped']} 个文件已存在，跳过")
    if result["failed"] > 0:
        print(f"  [-] {result['failed']} 个文件加载失败")
    print()

    print(f"  访问地址: http://localhost:{SERVER_CONFIG['port']}")
    print("=" * 60)


# ==================== 启动 ====================

if __name__ == "__main__":
    init_system()
    app.run(
        host=SERVER_CONFIG["host"],
        port=SERVER_CONFIG["port"],
        debug=SERVER_CONFIG["debug"]
    )
