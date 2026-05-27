"""
检索相关 API 路由
"""
from flask import Blueprint, request, jsonify, Response, stream_with_context
import json
from pathlib import Path

from backend.rag.rag_service import RagService
from backend.rag.vector_store import VectorStoreService
from backend.chat.history_manager import HistoryManager

search_bp = Blueprint("search", __name__)

# 全局服务实例
rag_service = None
vector_service = None
history_manager = None


def init_search(app):
    global rag_service, vector_service, history_manager
    rag_service = RagService()
    vector_service = VectorStoreService()
    from backend.config import ROOT_DIR
    history_manager = HistoryManager(
        persist_path=str(Path(ROOT_DIR) / "data" / "sessions.json")
    )


@search_bp.route("/api/search", methods=["POST"])
def api_search():
    """知识检索 API（纯检索，不生成回答）"""
    data = request.get_json()
    query = data.get("query", "").strip()
    k = data.get("k", 5)

    if not query:
        return jsonify({"success": False, "message": "请输入搜索内容"}), 400

    try:
        results = rag_service.search(query, k=k)
        return jsonify({
            "success": True,
            "results": results,
            "count": len(results)
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@search_bp.route("/api/ask", methods=["POST"])
def api_ask():
    """知识问答 API（RAG 检索 + 生成回答）"""
    data = request.get_json()
    query = data.get("query", "").strip()

    if not query:
        return jsonify({"success": False, "message": "请输入问题"}), 400

    stream = data.get("stream", False)
    session_id = data.get("session_id", "").strip()

    # 会话管理
    if not session_id or not history_manager.get_session(session_id):
        session_id = history_manager.create_session()

    # 获取对话历史
    history_text = history_manager.get_history(session_id)

    if stream:
        def generate():
            yield json.dumps({"success": True, "session_id": session_id}) + "\n"
            context, sources = rag_service.retrieve(query)
            full_answer = ""
            for chunk in rag_service.generate_stream(context, query, history_text):
                full_answer += chunk
                yield json.dumps({"chunk": chunk}) + "\n"
            yield json.dumps({"done": True}) + "\n"
            yield json.dumps({"references": sources}) + "\n"
            # 保存对话历史
            history_manager.add_message(session_id, "user", query)
            history_manager.add_message(session_id, "assistant", full_answer)

        return Response(
            stream_with_context(generate()),
            mimetype="application/x-ndjson"
        )

    try:
        result = rag_service.ask_with_refs(query, history_text)
        # 保存对话历史
        history_manager.add_message(session_id, "user", query)
        history_manager.add_message(session_id, "assistant", result["answer"])
        return jsonify({
            "success": True,
            "session_id": session_id,
            "answer": result["answer"],
            "references": result["references"]
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@search_bp.route("/api/guide", methods=["POST"])
def api_guide():
    """标准化作业指引 API"""
    from backend.agent.repair_agent import RepairGuideAgent

    data = request.get_json()
    query = data.get("query", "").strip()

    if not query:
        return jsonify({"success": False, "message": "请输入检修操作"}), 400

    stream = data.get("stream", False)

    if stream:
        def generate():
            yield json.dumps({"success": True}) + "\n"
            agent = RepairGuideAgent()
            for chunk in agent.get_guide_stream(query):
                yield json.dumps({"chunk": chunk}) + "\n"
            yield json.dumps({"done": True}) + "\n"

        return Response(
            stream_with_context(generate()),
            mimetype="application/x-ndjson"
        )

    try:
        agent = RepairGuideAgent()
        guide = agent.get_guide(query)
        return jsonify({
            "success": True,
            "guide": guide
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@search_bp.route("/api/safety-check", methods=["POST"])
def api_safety_check():
    """安全检查 API"""
    from backend.agent.repair_agent import RepairGuideAgent

    data = request.get_json()
    operation = data.get("operation", "").strip()

    if not operation:
        return jsonify({"success": False, "message": "请输入检修操作"}), 400

    try:
        agent = RepairGuideAgent()
        result = agent.safety_check(operation)
        return jsonify({
            "success": True,
            "result": result
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@search_bp.route("/api/knowledge/load", methods=["POST"])
def api_load_knowledge():
    """加载知识库（扫描 data/manual 目录）"""
    try:
        result = vector_service.load_data_directory()
        return jsonify({
            "success": True,
            "message": f"成功加载 {result['success']} 个文件，跳过 {result['skipped']} 个，失败 {result['failed']} 个，共 {result['total_chunks']} 个知识块",
            "stats": result
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@search_bp.route("/api/knowledge/statistics", methods=["GET"])
def api_knowledge_statistics():
    """知识库统计"""
    from backend.knowledge_manager import KnowledgeManager
    try:
        km = KnowledgeManager()
        stats = km.get_statistics()
        return jsonify({"success": True, "stats": stats})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
