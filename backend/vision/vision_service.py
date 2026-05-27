"""
多模态视觉识别服务
直接调用 DashScope MultiModalConversation API（绕过 LangChain ChatTongyi 的格式不兼容问题）
"""
import base64
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# 抑制 dashscope 的 print 调试输出
_devnull = open(os.devnull, 'w')
_old_stdout = os.dup(1)
os.dup2(_devnull.fileno(), 1)

from dashscope import MultiModalConversation

os.dup2(_old_stdout, 1)
_devnull.close()

DEFAULT_PROMPT = """请仔细分析这张图片，从以下方面进行识别和评估：

1. **部件识别**：这是什么部件？属于设备的哪个系统？（如发动机系统、点火系统等）
2. **状态评估**：部件的外观状态如何？是否有磨损、裂纹、变形、积碳等异常？
3. **可能故障**：如果存在异常，可能导致什么故障现象？
4. **维修建议**：如果需要维修或更换，有什么注意事项？

请用中文回答，结构清晰。"""


class VisionService:
    """多模态视觉识别服务"""

    def __init__(self, model_name: str = "qwen-vl-max"):
        self.model_name = model_name

    def analyze(self, image_bytes: bytes, prompt: str = None) -> str:
        """
        分析图片内容

        参数:
            image_bytes: 图片二进制数据
            prompt: 分析提示词，默认使用标准检修分析模板

        返回:
            str: AI 分析结果文本
        """
        if prompt is None or prompt.strip() == "":
            prompt = DEFAULT_PROMPT

        # 自动检测图片格式
        mime = self._detect_mime(image_bytes)
        image_base64 = base64.b64encode(image_bytes).decode("utf-8")
        image_data_uri = f"data:{mime};base64,{image_base64}"

        messages = [
            {
                "role": "user",
                "content": [
                    {"image": image_data_uri},
                    {"text": prompt},
                ],
            }
        ]

        try:
            response = MultiModalConversation.call(
                model=self.model_name,
                messages=messages,
            )

            if response.status_code != 200:
                error_msg = getattr(response, "message", "未知错误")
                logger.error(f"DashScope API 错误 [{response.status_code}]: {error_msg}")
                return f"分析失败: {error_msg}"

            content = response.output.choices[0].message.content
            if isinstance(content, list):
                texts = [item.get("text", "") for item in content if "text" in item]
                return "\n".join(texts)
            return str(content)

        except Exception as e:
            logger.error(f"视觉分析异常: {e}", exc_info=True)
            return f"分析异常: {str(e)}"

    @staticmethod
    def _detect_mime(data: bytes) -> str:
        """根据文件头检测 MIME 类型"""
        if data[:4] == b"\x89PNG":
            return "image/png"
        if data[:2] in (b"\xFF\xD8",):
            return "image/jpeg"
        if data[:4] == b"RIFF":
            return "image/webp"
        if data[:2] == b"BM":
            return "image/bmp"
        return "image/jpeg"  # 默认
