"""
向量数据库服务模块
管理 ChromaDB 的初始化、文档加载、检索功能
"""
import os
import hashlib
import base64
import logging
from pathlib import Path
from typing import List

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.config import KB_CONFIG, CHROMA_CONFIG
from backend.models.factory import embed_model

logger = logging.getLogger(__name__)


def get_file_md5(file_path: str) -> str:
    """计算文件的 MD5 值"""
    md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            md5.update(chunk)
    return md5.hexdigest()


class VectorStoreService:
    """向量数据库服务"""

    def __init__(self):
        os.makedirs(CHROMA_CONFIG["persist_directory"], exist_ok=True)

        self.vector_store = Chroma(
            collection_name=CHROMA_CONFIG["collection_name"],
            persist_directory=CHROMA_CONFIG["persist_directory"],
            embedding_function=embed_model,
        )

        self.spliter = RecursiveCharacterTextSplitter(
            chunk_size=KB_CONFIG["chunk_size"],
            chunk_overlap=KB_CONFIG["chunk_overlap"],
            separators=KB_CONFIG["separators"],
            length_function=len,
        )

    def get_retriever(self):
        """获取检索器"""
        return self.vector_store.as_retriever(
            search_kwargs={"k": CHROMA_CONFIG["k"]}
        )

    def _check_md5(self, md5_hex: str) -> bool:
        """检查 MD5 是否已处理过"""
        md5_file = CHROMA_CONFIG["md5_hex_store"]
        if not os.path.exists(md5_file):
            open(md5_file, "w", encoding="utf-8").close()
            return False
        with open(md5_file, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip() == md5_hex:
                    return True
        return False

    def _save_md5(self, md5_hex: str):
        """保存 MD5 记录"""
        with open(CHROMA_CONFIG["md5_hex_store"], "a", encoding="utf-8") as f:
            f.write(md5_hex + "\n")

    def _load_pdf(self, file_path: str, describe_images: bool = True) -> List[Document]:
        """加载 PDF 文件（含图片提取与描述）"""
        import fitz
        doc = fitz.open(file_path)
        documents = []
        file_name = Path(file_path).name

        total_pages = len(doc)
        for page_num in range(total_pages):
            page = doc[page_num]

            # 提取文本
            text = page.get_text().strip()
            if text:
                documents.append(Document(
                    page_content=text,
                    metadata={
                        "source": file_name,
                        "page": page_num + 1,
                        "type": "pdf"
                    }
                ))

            # 提取并描述图片（只有 describe_images=True 时才调用 VL API）
            if describe_images:
                image_docs = self._extract_page_images(doc, page, file_name, page_num + 1)
                documents.extend(image_docs)

        doc.close()

        image_count = sum(1 for d in documents if d.metadata.get("type") == "pdf_image")
        if image_count > 0:
            logger.info(f"  [PDF] {file_name}: 提取 {image_count} 张图片描述")

        return documents

    def _extract_page_images(self, doc, page, file_name: str, page_num: int) -> List[Document]:
        """提取 PDF 页面中的图片并生成文字描述"""
        import fitz
        image_list = page.get_images(full=True)
        docs = []
        MIN_SIZE = 64  # 跳过小图标

        for img_idx, img in enumerate(image_list):
            xref = img[0]
            try:
                pix = fitz.Pixmap(doc, xref)
                if pix.width < MIN_SIZE or pix.height < MIN_SIZE:
                    continue

                # 转换 CMYK 或其它颜色空间
                if pix.n > 4:
                    pix = fitz.Pixmap(fitz.csRGB, pix)

                img_bytes = pix.tobytes("png")

                description = self._describe_image(img_bytes)
                if description:
                    docs.append(Document(
                        page_content=f"\n[图片 {img_idx + 1}: {description}]\n",
                        metadata={
                            "source": file_name,
                            "page": page_num,
                            "type": "pdf_image",
                        }
                    ))
            except Exception as e:
                logger.warning(f"  跳过图片 (第{page_num}页): {e}")
                continue

        return docs

    def _describe_image(self, image_bytes: bytes) -> str:
        """调用多模态模型描述图片内容"""
        try:
            from dashscope import MultiModalConversation

            image_data_uri = f"data:image/png;base64,{base64.b64encode(image_bytes).decode('utf-8')}"
            prompt = "你是一个设备维修专家。请详细描述这张图片中的内容，包括：设备部件、结构、标注文字、参数数字（扭矩、间隙、公差等）。只输出描述内容，不要额外解释。"

            response = MultiModalConversation.call(
                model="qwen-vl-max",
                messages=[{
                    "role": "user",
                    "content": [
                        {"image": image_data_uri},
                        {"text": prompt},
                    ],
                }],
            )

            if response.status_code == 200:
                content = response.output.choices[0].message.content
                if isinstance(content, list):
                    texts = [item.get("text", "") for item in content if "text" in item]
                    return "\n".join(texts).strip()
                return str(content).strip()
            else:
                logger.warning(f"图片描述 API 返回 {response.status_code}")
                return ""
        except Exception as e:
            logger.warning(f"图片描述生成失败: {e}")
            return ""

    def _load_txt(self, file_path: str) -> List[Document]:
        """加载 TXT 文件"""
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return [Document(
            page_content=content,
            metadata={
                "source": Path(file_path).name,
                "type": "txt"
            }
        )]

    def load_document(self, file_path: str, describe_images: bool = True) -> dict:
        """
        加载单个文档到向量库

        参数:
            file_path: 文件路径
            describe_images: PDF 是否提取图片并生成描述（设为 False 跳过，加快批量加载速度）

        返回:
            {"success": bool, "message": str, "chunks": int}
        """
        md5_hex = get_file_md5(file_path)
        if self._check_md5(md5_hex):
            return {"success": True, "message": "文件已存在知识库中，跳过", "chunks": 0}

        # 根据扩展名选择加载方式
        ext = Path(file_path).suffix.lower()
        if ext == ".pdf":
            documents = self._load_pdf(file_path, describe_images=describe_images)
        elif ext in (".txt", ".md"):
            documents = self._load_txt(file_path)
        else:
            return {"success": False, "message": f"不支持的文件格式: {ext}", "chunks": 0}

        if not documents:
            return {"success": False, "message": "文件内容为空", "chunks": 0}

        # 文本分块
        split_docs = self.spliter.split_documents(documents)

        if not split_docs:
            return {"success": False, "message": "分块后内容为空", "chunks": 0}

        # 存入向量库
        self.vector_store.add_documents(split_docs)
        self._save_md5(md5_hex)

        return {
            "success": True,
            "message": f"成功加载 {len(split_docs)} 个知识块",
            "chunks": len(split_docs)
        }

    def load_data_directory(self) -> dict:
        """
        批量加载 data 目录下所有支持的文件

        返回:
            {"success": int, "skipped": int, "failed": int, "total_chunks": int}
        """
        data_path = KB_CONFIG["data_path"]
        if not os.path.exists(data_path):
            return {"success": 0, "skipped": 0, "failed": 0, "total_chunks": 0}

        stats = {"success": 0, "skipped": 0, "failed": 0, "total_chunks": 0}

        for file_name in os.listdir(data_path):
            file_path = os.path.join(data_path, file_name)
            if not os.path.isfile(file_path):
                continue

            ext = Path(file_name).suffix.lower()
            if ext not in KB_CONFIG["allow_file_types"]:
                continue

            result = self.load_document(file_path, describe_images=True)
            if result["success"]:
                if result["chunks"] > 0:
                    stats["success"] += 1
                    stats["total_chunks"] += result["chunks"]
                else:
                    stats["skipped"] += 1
            else:
                stats["failed"] += 1

        return stats


if __name__ == "__main__":
    vs = VectorStoreService()
    result = vs.load_data_directory()
    print(f"加载结果: {result}")
