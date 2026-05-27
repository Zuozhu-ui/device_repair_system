"""
管理员认证模块
提供 login_required 装饰器和登录状态检查
"""
from functools import wraps
from flask import session, jsonify

def login_required(f):
    """API 端点装饰器：未登录返回 401"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_admin"):
            return jsonify({"success": False, "message": "请先以管理员身份登录"}), 401
        return f(*args, **kwargs)
    return decorated


def check_login() -> bool:
    """检查当前是否已登录"""
    return bool(session.get("is_admin"))
