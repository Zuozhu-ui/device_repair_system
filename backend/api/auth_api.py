"""
管理员认证 API 路由
提供登录、登出、状态检查接口
"""
from flask import Blueprint, request, jsonify, session

from backend.config import ADMIN_CONFIG
from backend.auth.auth import login_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/api/admin/login", methods=["POST"])
def admin_login():
    """管理员登录"""
    data = request.get_json()
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if username == ADMIN_CONFIG["username"] and password == ADMIN_CONFIG["password"]:
        session["is_admin"] = True
        session.permanent = True
        return jsonify({
            "success": True,
            "message": "登录成功"
        })

    return jsonify({
        "success": False,
        "message": "用户名或密码错误"
    }), 401


@auth_bp.route("/api/admin/logout", methods=["POST"])
def admin_logout():
    """管理员登出"""
    session.pop("is_admin", None)
    return jsonify({
        "success": True,
        "message": "已退出登录"
    })


@auth_bp.route("/api/admin/status", methods=["GET"])
def admin_status():
    """检查登录状态"""
    from backend.auth.auth import check_login
    return jsonify({
        "success": True,
        "is_admin": check_login()
    })
