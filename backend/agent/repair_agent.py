"""
检修作业 Agent 模块
提供标准化作业指引、工具调用等功能
"""
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser

from backend.rag.rag_service import RagService
from backend.models.factory import chat_model
from backend.config import MODEL_CONFIG

# 标准化作业指引提示词
GUIDE_PROMPT = """你是一个专业的设备检修指导专家。根据用户要执行的检修操作，提供标准化的步骤化指引。

对于每个检修操作，请按以下结构回答：

## 检修项目：[操作名称]

### 所需工具
列出需要的工具列表

### 安全注意事项
⚠️ 重点标注安全风险

### 操作步骤
1. 第一步：...
2. 第二步：...
   ...

### 关键参数
- 扭矩要求：...
- 间隙标准：...
- 其他参数：...

### 合规提醒
- [ ] 确认已...
- [ ] 检查是否...
- [ ] 确保...

请根据以下参考资料提供准确的步骤化指引：

{context}

用户要进行的操作：{input}

请输出标准化的检修指引："""


class RepairGuideAgent:
    """检修作业指引 Agent"""

    def __init__(self):
        self.rag = RagService()
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", GUIDE_PROMPT),
            MessagesPlaceholder("history"),
            ("user", "{input}")
        ])
        self.model = chat_model

    def get_guide(self, query: str) -> str:
        """
        获取标准化作业指引

        参数:
            query: 用户输入，如"如何拆卸火花塞"

        返回:
            str: 结构化指引文本
        """
        # 先检索相关文档
        docs = self.rag.vector_service.get_retriever().invoke(query)

        context_parts = []
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get("source", "维修手册")
            page = doc.metadata.get("page", "")
            page_info = f" (第{page}页)" if page else ""
            context_parts.append(f"[参考{i}]{page_info}：{doc.page_content}")

        context = "\n\n".join(context_parts)

        chain = self.prompt | self.model | StrOutputParser()
        return chain.invoke({
            "context": context,
            "input": query,
            "history": []
        })

    def get_guide_stream(self, query: str):
        """流式获取作业指引（使用 DashScope 原生流式 API）"""
        import dashscope

        docs = self.rag.vector_service.get_retriever().invoke(query)

        context_parts = []
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get("source", "维修手册")
            page = doc.metadata.get("page", "")
            page_info = f" (第{page}页)" if page else ""
            context_parts.append(f"[参考{i}]{page_info}：{doc.page_content}")

        context = "\n\n".join(context_parts)

        prompt_text = GUIDE_PROMPT.replace("{context}", context).replace("{input}", query)

        response = dashscope.Generation.call(
            model=MODEL_CONFIG["chat_model_name"],
            messages=[{"role": "user", "content": prompt_text}],
            stream=True,
        )
        for chunk in response:
            if hasattr(chunk.output, "choices") and chunk.output.choices:
                delta = chunk.output.choices[0].message.content
                if delta:
                    yield delta

    def safety_check(self, operation: str) -> str:
        """
        安全检查 - 识别检修操作中的安全隐患

        参数:
            operation: 检修操作描述

        返回:
            str: 安全检查结果
        """
        prompt = f"""作为设备检修安全专家，请分析以下操作的安全风险：

操作：{operation}

请列出：
1. 主要安全风险
2. 防护措施
3. 操作前必须确认的事项"""

        chain = ChatPromptTemplate.from_messages([
            ("system", "你是一个专业的设备检修安全专家，回答简洁准确。"),
            ("user", "{input}")
        ]) | self.model | StrOutputParser()

        return chain.invoke({"input": prompt})


if __name__ == "__main__":
    agent = RepairGuideAgent()
    print("=== 检修指引测试 ===")
    guide = agent.get_guide("拆卸火花塞的步骤")
    print(guide)

    print("\n=== 安全检查测试 ===")
    safety = agent.safety_check("拆卸发动机")
    print(safety)
