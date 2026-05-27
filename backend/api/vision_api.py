"""
多模态视觉识别 API 路由
"""
from flask import Blueprint, request, jsonify

from backend.vision.vision_service import VisionService

vision_bp = Blueprint("vision", __name__)
vs = VisionService()

ALLOWED_FORMATS = {"image/jpeg", "image/png", "image/webp", "image/bmp"}
MAX_SIZE = 10 * 1024 * 1024  # 10MB


@vision_bp.route("/api/vision/analyze", methods=["POST"])
def api_vision_analyze():
    """图片分析 API"""
    if "image" not in request.files:
        return jsonify({"success": False, "message": "请上传图片"}), 400

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "message": "未选择图片"}), 400

    image_bytes = file.read()
    if len(image_bytes) == 0:
        return jsonify({"success": False, "message": "图片内容为空"}), 400

    if len(image_bytes) > MAX_SIZE:
        return jsonify({"success": False, "message": "图片大小超过 10MB 限制"}), 400

    prompt = request.form.get("prompt", "").strip()

    try:
        analysis = vs.analyze(image_bytes, prompt)
        return jsonify({"success": True, "analysis": analysis})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@vision_bp.route("/api/vision/search", methods=["POST"])
def api_vision_search():
    """以图搜图：上传图片，AI 识别后自动检索知识库中的相关案例"""
    if "image" not in request.files:
        return jsonify({"success": False, "message": "请上传图片"}), 400

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "message": "未选择图片"}), 400

    image_bytes = file.read()
    if len(image_bytes) == 0:
        return jsonify({"success": False, "message": "图片内容为空"}), 400

    if len(image_bytes) > MAX_SIZE:
        return jsonify({"success": False, "message": "图片大小超过 10MB 限制"}), 400

    prompt = request.form.get("prompt", "").strip()

    try:
        # Step 1: 视觉分析识别部件
        analysis = vs.analyze(image_bytes, prompt)

        # Step 2: 将分析结果作为查询，检索知识库
        from backend.rag.rag_service import RagService
        rag = RagService()
        search_results = rag.search(analysis, k=5)

        return jsonify({
            "success": True,
            "analysis": analysis,
            "search_results": search_results,
            "search_count": len(search_results)
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
