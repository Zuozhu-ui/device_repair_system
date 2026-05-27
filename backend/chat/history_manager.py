"""
会话历史管理器
维护多轮对话的上下文，支持会话创建、消息追加、历史查询
"""
import uuid
import json
import os
from datetime import datetime

# 默认保留最近 10 轮对话
MAX_HISTORY_ROUNDS = 10


class HistoryManager:
    """会话历史管理器（内存 + JSON 持久化）"""

    def __init__(self, persist_path: str = None):
        self._sessions: dict = {}
        self._persist_path = persist_path
        if persist_path and os.path.exists(persist_path):
            self._load()

    def create_session(self) -> str:
        """创建新会话，返回 session_id"""
        session_id = uuid.uuid4().hex[:12]
        self._sessions[session_id] = {
            "id": session_id,
            "created_at": datetime.now().isoformat(),
            "messages": [],
        }
        self._save()
        return session_id

    def add_message(self, session_id: str, role: str, content: str):
        """添加消息到会话"""
        session = self._sessions.get(session_id)
        if not session:
            return False
        session["messages"].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
        })
        self._save()
        return True

    def get_history(self, session_id: str, max_rounds: int = MAX_HISTORY_ROUNDS) -> str:
        """
        获取格式化的对话历史文本

        返回:
            str: 格式化的历史，适用于拼入 prompt，如：
                用户：xxx
                助手：xxx
        """
        session = self._sessions.get(session_id)
        if not session or not session["messages"]:
            return ""

        pairs = []
        for msg in session["messages"][-max_rounds * 2:]:
            label = "用户" if msg["role"] == "user" else "助手"
            pairs.append(f"{label}：{msg['content']}")

        return "\n\n".join(pairs)

    def get_session(self, session_id: str) -> dict:
        """获取会话完整信息"""
        return self._sessions.get(session_id)

    def _save(self):
        if not self._persist_path:
            return
        os.makedirs(os.path.dirname(self._persist_path), exist_ok=True)
        with open(self._persist_path, "w", encoding="utf-8") as f:
            json.dump(self._sessions, f, ensure_ascii=False, indent=2)

    def _load(self):
        try:
            with open(self._persist_path, "r", encoding="utf-8") as f:
                self._sessions = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            self._sessions = {}
