"""
知识沉淀与管理模块
支持检修案例上传、审核、知识库更新、大模型输出标注修正
"""
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from backend.config import UPLOAD_CONFIG
from backend.rag.vector_store import VectorStoreService


class KnowledgeManager:
    """知识沉淀管理器"""

    def __init__(self):
        self.vector_service = VectorStoreService()
        os.makedirs(UPLOAD_CONFIG["upload_dir"], exist_ok=True)

        # 审核队列文件
        self.review_queue_file = str(Path(UPLOAD_CONFIG["upload_dir"]).parent / "data" / "review_queue.json")
        os.makedirs(os.path.dirname(self.review_queue_file), exist_ok=True)
        if not os.path.exists(self.review_queue_file):
            with open(self.review_queue_file, "w", encoding="utf-8") as f:
                json.dump([], f)

        # 标注修正记录文件
        self.annotation_file = str(Path(UPLOAD_CONFIG["upload_dir"]).parent / "data" / "annotations.json")
        if not os.path.exists(self.annotation_file):
            with open(self.annotation_file, "w", encoding="utf-8") as f:
                json.dump([], f)

    def upload_case(self, title: str, content: str, author: str = "", device_type: str = "") -> dict:
        """
        上传检修案例

        参数:
            title: 案例标题
            content: 案例内容
            author: 提交人
            device_type: 设备类型

        返回:
            {"success": bool, "message": str, "case_id": str}
        """
        case_id = str(uuid.uuid4())[:8]
        case = {
            "id": case_id,
            "type": "case",
            "title": title,
            "content": content,
            "author": author,
            "device_type": device_type,
            "status": "pending_review",  # pending_review / approved / rejected
            "created_at": datetime.now().isoformat(),
            "reviewed_at": None,
            "review_comment": ""
        }

        # 保存到审核队列
        with open(self.review_queue_file, "r", encoding="utf-8") as f:
            queue = json.load(f)
        queue.append(case)
        with open(self.review_queue_file, "w", encoding="utf-8") as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)

        return {
            "success": True,
            "message": "案例已提交，等待审核",
            "case_id": case_id
        }

    def upload_file_entry(self, file_path: str, original_filename: str, author: str = "") -> dict:
        """
        上传文件到审核队列（不直接入库）

        参数:
            file_path: 保存的文件完整路径
            original_filename: 原始文件名
            author: 提交人

        返回:
            {"success": bool, "message": str, "entry_id": str}
        """
        entry_id = str(uuid.uuid4())[:8]
        entry = {
            "id": entry_id,
            "type": "file",
            "title": original_filename,
            "content": "",
            "file_path": file_path,
            "original_filename": original_filename,
            "author": author,
            "device_type": "",
            "status": "pending_review",
            "created_at": datetime.now().isoformat(),
            "reviewed_at": None,
            "review_comment": ""
        }

        with open(self.review_queue_file, "r", encoding="utf-8") as f:
            queue = json.load(f)
        queue.append(entry)
        with open(self.review_queue_file, "w", encoding="utf-8") as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)

        return {
            "success": True,
            "message": "文件已提交，等待审核",
            "entry_id": entry_id
        }

    def get_review_queue(self, status: Optional[str] = None) -> list:
        """
        获取审核队列

        参数:
            status: 筛选状态，None 表示全部

        返回:
            list: 案例列表
        """
        with open(self.review_queue_file, "r", encoding="utf-8") as f:
            queue = json.load(f)

        if status:
            return [c for c in queue if c["status"] == status]
        return queue

    def review_case(self, case_id: str, approve: bool, comment: str = "") -> dict:
        """
        审核案例

        参数:
            case_id: 案例 ID
            approve: 是否通过
            comment: 审核意见

        返回:
            {"success": bool, "message": str}
        """
        with open(self.review_queue_file, "r", encoding="utf-8") as f:
            queue = json.load(f)

        for case in queue:
            if case["id"] == case_id:
                case["status"] = "approved" if approve else "rejected"
                case["reviewed_at"] = datetime.now().isoformat()
                case["review_comment"] = comment

                if case.get("type") == "file":
                    # 文件类型审核
                    if approve:
                        result = self.vector_service.load_document(case["file_path"])
                        with open(self.review_queue_file, "w", encoding="utf-8") as f:
                            json.dump(queue, f, ensure_ascii=False, indent=2)
                        if not result["success"]:
                            return {"success": False, "message": f"审核已通过，但知识库加载失败: {result['message']}"}
                        return {"success": True, "message": f"文件已通过审核，{result['message']}"}
                    else:
                        # 拒绝时清理文件
                        if os.path.exists(case["file_path"]):
                            os.remove(case["file_path"])
                        with open(self.review_queue_file, "w", encoding="utf-8") as f:
                            json.dump(queue, f, ensure_ascii=False, indent=2)
                        return {"success": True, "message": "文件已被拒绝并删除"}
                else:
                    # 文本案例审核（原有逻辑）
                    if approve:
                        content = f"## 检修案例：{case['title']}\n\n{case['content']}"
                        if case.get("device_type"):
                            content = f"设备类型：{case['device_type']}\n\n{content}"

                        temp_file = Path(UPLOAD_CONFIG["upload_dir"]) / f"case_{case_id}.txt"
                        with open(temp_file, "w", encoding="utf-8") as f:
                            f.write(content)

                        result = self.vector_service.load_document(str(temp_file))

                        with open(self.review_queue_file, "w", encoding="utf-8") as f:
                            json.dump(queue, f, ensure_ascii=False, indent=2)

                        if not result["success"]:
                            return {
                                "success": False,
                                "message": f"审核已通过，但知识库加载失败: {result['message']}"
                            }

                        return {
                            "success": True,
                            "message": f"案例已通过审核，{result['message']}"
                        }

                    with open(self.review_queue_file, "w", encoding="utf-8") as f:
                        json.dump(queue, f, ensure_ascii=False, indent=2)

                    return {
                        "success": True,
                        "message": "案例已被拒绝"
                    }

        return {"success": False, "message": "案例不存在"}

    def add_annotation(self, query: str, original_output: str, corrected_output: str, annotator: str = "") -> dict:
        """
        添加标注修正记录（用于优化大模型输出）

        参数:
            query: 用户问题
            original_output: 原始输出
            corrected_output: 修正后输出
            annotator: 标注人

        返回:
            {"success": bool, "message": str}
        """
        annotation = {
            "id": str(uuid.uuid4())[:8],
            "query": query,
            "original_output": original_output,
            "corrected_output": corrected_output,
            "annotator": annotator,
            "status": "pending_review",  # pending_review / approved / rejected
            "created_at": datetime.now().isoformat(),
            "reviewed_at": None,
            "review_comment": ""
        }

        with open(self.annotation_file, "r", encoding="utf-8") as f:
            annotations = json.load(f)
        annotations.append(annotation)
        with open(self.annotation_file, "w", encoding="utf-8") as f:
            json.dump(annotations, f, ensure_ascii=False, indent=2)

        return {
            "success": True,
            "message": "标注已提交，等待管理员审核",
            "annotation_id": annotation["id"]
        }

    def get_annotations(self) -> list:
        """获取所有标注修正记录"""
        with open(self.annotation_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_pending_annotations(self) -> list:
        """获取待审核的标注修正记录"""
        all_annos = self.get_annotations()
        return [a for a in all_annos if a.get("status", "approved") == "pending_review"]

    def review_annotation(self, annotation_id: str, approve: bool, comment: str = "") -> dict:
        """
        审核标注修正

        参数:
            annotation_id: 标注 ID
            approve: 是否通过
            comment: 审核意见

        返回:
            {"success": bool, "message": str}
        """
        annotations = self.get_annotations()
        for anno in annotations:
            if anno["id"] == annotation_id:
                anno["status"] = "approved" if approve else "rejected"
                anno["reviewed_at"] = datetime.now().isoformat()
                anno["review_comment"] = comment

                with open(self.annotation_file, "w", encoding="utf-8") as f:
                    json.dump(annotations, f, ensure_ascii=False, indent=2)

                if approve:
                    # 构建标注修正内容并加入知识库
                    content = f"## 知识标注修正\n\n**用户问题**: {anno['query']}\n\n**原始输出**: {anno.get('original_output', '')}\n\n**修正后的正确答案**: {anno['corrected_output']}"
                    temp_file = Path(UPLOAD_CONFIG["upload_dir"]) / f"annotation_{annotation_id}.txt"
                    with open(temp_file, "w", encoding="utf-8") as f:
                        f.write(content)

                    result = self.vector_service.load_document(str(temp_file))

                    if not result["success"]:
                        return {"success": False, "message": f"标注已通过，但知识库加载失败: {result['message']}"}

                    return {"success": True, "message": f"标注已通过审核，{result['message']}"}
                else:
                    return {"success": True, "message": "标注已被拒绝"}
        return {"success": False, "message": "标注记录不存在"}

    def get_statistics(self) -> dict:
        """获取知识库统计信息"""
        stats = {
            "total_cases_pending": len(self.get_review_queue("pending_review")),
            "total_cases_approved": len(self.get_review_queue("approved")),
            "total_cases_rejected": len(self.get_review_queue("rejected")),
            "total_annotations": len(self.get_annotations()),
            "total_annotations_pending": len(self.get_pending_annotations()),
        }

        # 统计向量库中的文档数
        try:
            doc_count = self.vector_service.vector_store._collection.count()
            stats["vector_doc_count"] = doc_count

            # 统计图片描述数量（count 不支持 where，改用 get + 计数）
            all_data = self.vector_service.vector_store._collection.get(limit=doc_count + 1)
            img_count = 0
            if all_data and all_data["metadatas"]:
                for m in all_data["metadatas"]:
                    if m and m.get("type") == "pdf_image":
                        img_count += 1
            stats["vector_image_count"] = img_count
            stats["vector_text_count"] = doc_count - img_count
        except Exception:
            stats["vector_doc_count"] = 0
            stats["vector_image_count"] = 0
            stats["vector_text_count"] = 0

        return stats


    def get_file_preview(self, case_id: str, max_chars: int = 2000) -> dict:
        """
        获取审核队列中文件类型条目的文件内容预览

        参数:
            case_id: 审核条目 ID
            max_chars: 返回的最大字符数

        返回:
            {"success": bool, "content": str, "filename": str}
        """
        queue = self.get_review_queue()
        for entry in queue:
            if entry["id"] == case_id and entry.get("type") == "file":
                file_path = entry.get("file_path", "")
                if not file_path or not os.path.exists(file_path):
                    return {"success": False, "content": "文件不存在"}
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read(max_chars)
                    return {
                        "success": True,
                        "content": content,
                        "filename": entry.get("original_filename", ""),
                        "truncated": len(content) >= max_chars
                    }
                except Exception as e:
                    return {"success": False, "content": f"无法读取文件: {str(e)}"}
        return {"success": False, "content": "条目不存在"}

if __name__ == "__main__":
    km = KnowledgeManager()

    # 测试上传案例
    result = km.upload_case(
        title="发动机异响排查案例",
        content="故障现象：发动机怠速时有异响。检查发现气门间隙过大，调整后异响消失。",
        author="张工",
        device_type="摩托车发动机"
    )
    print(f"上传结果: {result}")

    # 测试审核
    review_result = km.review_case(result["case_id"], approve=True)
    print(f"审核结果: {review_result}")

    # 测试标注
    anno = km.add_annotation(
        query="火花塞间隙是多少",
        original_output="火花塞间隙一般为1-2mm",
        corrected_output="火花塞间隙标准值为0.7~0.9mm",
        annotator="李工"
    )
    print(f"标注结果: {anno}")
