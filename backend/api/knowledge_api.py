"""
知识沉淀相关 API 路由
"""
from flask import Blueprint, request, jsonify, send_file
import os
from pathlib import Path
import io

from backend.knowledge_manager import KnowledgeManager
from backend.config import UPLOAD_CONFIG
from backend.auth.auth import login_required

knowledge_bp = Blueprint("knowledge", __name__)

# 全局服务实例
km = KnowledgeManager()


@knowledge_bp.route("/api/cases/upload", methods=["POST"])
def api_upload_case():
    """上传检修案例"""
    data = request.get_json()
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()
    author = data.get("author", "").strip()
    device_type = data.get("device_type", "").strip()

    if not title or not content:
        return jsonify({"success": False, "message": "标题和内容不能为空"}), 400

    try:
        result = km.upload_case(title, content, author, device_type)
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/cases/review-queue", methods=["GET"])
@login_required
def api_review_queue():
    """获取审核队列"""
    status = request.args.get("status")
    try:
        queue = km.get_review_queue(status)
        return jsonify({
            "success": True,
            "cases": queue,
            "count": len(queue)
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/cases/review", methods=["POST"])
@login_required
def api_review_case():
    """审核案例"""
    data = request.get_json()
    case_id = data.get("case_id", "")
    approve = data.get("approve", False)
    comment = data.get("comment", "")

    if not case_id:
        return jsonify({"success": False, "message": "案例ID不能为空"}), 400

    try:
        result = km.review_case(case_id, approve, comment)
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/annotations/add", methods=["POST"])
def api_add_annotation():
    """添加标注修正"""
    data = request.get_json()
    query = data.get("query", "").strip()
    original = data.get("original_output", "").strip()
    corrected = data.get("corrected_output", "").strip()
    annotator = data.get("annotator", "").strip()

    if not query or not corrected:
        return jsonify({"success": False, "message": "问题和修正内容不能为空"}), 400

    try:
        result = km.add_annotation(query, original, corrected, annotator)
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/annotations/list", methods=["GET"])
@login_required
def api_list_annotations():
    """获取标注修正列表"""
    try:
        annotations = km.get_annotations()
        return jsonify({
            "success": True,
            "annotations": annotations,
            "count": len(annotations)
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/annotations/pending", methods=["GET"])
@login_required
def api_pending_annotations():
    """获取待审核的标注修正列表"""
    try:
        pending = km.get_pending_annotations()
        return jsonify({
            "success": True,
            "annotations": pending,
            "count": len(pending)
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/annotations/review", methods=["POST"])
@login_required
def api_review_annotation():
    """审核标注修正"""
    data = request.get_json()
    annotation_id = data.get("annotation_id", "")
    approve = data.get("approve", False)
    comment = data.get("comment", "")

    if not annotation_id:
        return jsonify({"success": False, "message": "标注ID不能为空"}), 400

    try:
        result = km.review_annotation(annotation_id, approve, comment)
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/files/preview", methods=["GET"])
@login_required
def api_file_preview():
    """预览审核队列中的文件内容"""
    entry_id = request.args.get("entry_id", "")
    if not entry_id:
        return jsonify({"success": False, "message": "entry_id 不能为空"}), 400

    try:
        result = km.get_file_preview(entry_id)
        if result["success"]:
            return jsonify(result)
        return jsonify(result), 404
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/upload/file", methods=["POST"])
def api_upload_file():
    """
    上传知识文件（PDF/TXT/MD）
    文件保存在 uploads 目录并自动加载到知识库
    """
    if "file" not in request.files:
        return jsonify({"success": False, "message": "请选择文件"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"success": False, "message": "未选择文件"}), 400

    ext = Path(file.filename).suffix.lower()
    if ext not in UPLOAD_CONFIG["allowed_extensions"]:
        return jsonify({
            "success": False,
            "message": f"不支持的文件格式，支持: {', '.join(UPLOAD_CONFIG['allowed_extensions'])}"
        }), 400

    try:
        import uuid
        from werkzeug.utils import secure_filename

        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        save_path = os.path.join(UPLOAD_CONFIG["upload_dir"], unique_name)
        file.save(save_path)

        # 加入审核队列（不直接入库）
        result = km.upload_file_entry(save_path, filename)

        if not result["success"]:
            os.remove(save_path)
            return jsonify(result), 400

        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_bp.route("/api/pdf/page-image", methods=["GET"])
def api_pdf_page_image():
    """获取 PDF 指定页渲染为图片"""
    source = request.args.get("source", "")
    page = request.args.get("page", 1, type=int)

    if not source:
        return jsonify({"success": False, "message": "缺少 source 参数"}), 400

    import fitz
    from backend.config import KB_CONFIG

    pdf_path = None
    for base_dir in [KB_CONFIG["data_path"], UPLOAD_CONFIG["upload_dir"]]:
        p = os.path.join(base_dir, source)
        if os.path.exists(p):
            pdf_path = p
            break

    if not pdf_path:
        for root, _dirs, files in os.walk(KB_CONFIG["data_path"]):
            if source in files:
                pdf_path = os.path.join(root, source)
                break

    if not pdf_path:
        return jsonify({"success": False, "message": "找不到 PDF 文件"}), 404

    try:
        doc = fitz.open(pdf_path)
        if page < 1 or page > len(doc):
            doc.close()
            return jsonify({"success": False, "message": "页码超出范围"}), 400

        pix = doc[page - 1].get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
        img_bytes = pix.tobytes("png")
        doc.close()

        return send_file(io.BytesIO(img_bytes), mimetype="image/png", max_age=3600)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
