"""
RAG 检索服务模块
提供知识检索和问答功能
"""
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableLambda

from backend.rag.vector_store import VectorStoreService
from backend.models.factory import chat_model
from backend.config import CHROMA_CONFIG, MODEL_CONFIG

# RAG 提示词模板
RAG_PROMPT_TEMPLATE = """你是一个专业的设备检修助手。请根据以下参考资料，准确、专业地回答用户的检修问题。

要求：
1. 优先使用参考资料中的信息，不要编造不存在的维修步骤或数据
2. 如果参考资料不足以回答问题，请明确告知用户
3. 涉及扭矩、间隙等关键参数时，必须精确引用原文数据
4. 回答要结构化、清晰，适合现场检修人员阅读
5. 如果涉及安全注意事项，请特别标注

参考资料：
{context}

对话历史：
{history}

用户问题：{input}

请给出专业、准确的回答："""


class RagService:
    """RAG 检索服务"""

    def __init__(self):
        self.vector_service = VectorStoreService()
        self.prompt = PromptTemplate.from_template(RAG_PROMPT_TEMPLATE)
        self.model = chat_model

    def search(self, query: str, k: int = None) -> list:
        """
        纯检索，不生成回答

        返回:
            [{"content": str, "source": str, "page": int, "score": float}]
        """
        if k is None:
            k = CHROMA_CONFIG["k"]

        retriever = self.vector_service.vector_store.as_retriever(
            search_kwargs={"k": k}
        )
        docs = retriever.invoke(query)

        results = []
        for doc in docs:
            results.append({
                "content": doc.page_content,
                "source": doc.metadata.get("source", ""),
                "page": doc.metadata.get("page", ""),
                "type": doc.metadata.get("type", ""),
                "score": doc.metadata.get("score", 0),
            })
        return results

    def retrieve(self, query: str) -> tuple:
        """
        检索相关文档，返回 (context_str, sources_list)

        sources_list: [{"source": str, "page": str, "content": str}, ...]
        """
        retriever = self.vector_service.get_retriever()
        docs = retriever.invoke(query)

        context_parts = []
        sources = []
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get("source", "未知来源")
            page = doc.metadata.get("page", "")
            page_info = f" (第{page}页)" if page else ""
            context_parts.append(f"[参考{i}]{page_info}：{doc.page_content}")
            snippet = doc.page_content[:200]
            if len(doc.page_content) > 200:
                snippet += "..."
            sources.append({
                "source": source,
                "page": str(page) if page else "",
                "type": doc.metadata.get("type", ""),
                "content": snippet
            })

        context = "\n\n".join(context_parts)
        return context, sources

    def ask(self, query: str, history: str = "") -> str:
        """
        检索 + 生成回答

        参数:
            query: 用户问题
            history: 对话历史文本（可选）

        返回:
            str: AI 生成的回答文本
        """
        context, _ = self.retrieve(query)
        prompt_text = self.prompt.format(context=context, history=history, input=query)
        return self._call_llm(prompt_text)

    def ask_with_refs(self, query: str, history: str = "") -> dict:
        """
        检索 + 生成回答（含参考来源）

        参数:
            query: 用户问题
            history: 对话历史文本（可选）

        返回:
            {"answer": str, "references": list}
        """
        context, sources = self.retrieve(query)
        prompt_text = self.prompt.format(context=context, history=history, input=query)
        answer = self._call_llm(prompt_text)
        return {"answer": answer, "references": sources}

    def ask_stream(self, query: str, history: str = ""):
        """
        流式检索 + 生成回答（使用 DashScope 原生流式 API）

        yield: str (逐块返回)
        """
        context, _ = self.retrieve(query)
        for chunk in self.generate_stream(context, query, history):
            yield chunk

    def generate_stream(self, context: str, query: str, history: str = ""):
        """
        基于已检索的上下文，流式生成回答

        yield: str (逐块返回)
        """
        prompt_text = self.prompt.format(context=context, history=history, input=query)

        response = self._stream_llm(prompt_text)
        for chunk in response:
            if hasattr(chunk.output, "choices") and chunk.output.choices:
                delta = chunk.output.choices[0].message.content
                if delta:
                    yield delta

    def _call_llm(self, prompt: str) -> str:
        """调用 DashScope 非流式生成"""
        import dashscope
        response = dashscope.Generation.call(
            model=MODEL_CONFIG["chat_model_name"],
            messages=[{"role": "user", "content": prompt}],
            stream=False,
        )
        if hasattr(response.output, "choices") and response.output.choices:
            return response.output.choices[0].message.content or ""
        return ""

    def _stream_llm(self, prompt: str):
        """调用 DashScope 流式生成"""
        import dashscope
        return dashscope.Generation.call(
            model=MODEL_CONFIG["chat_model_name"],
            messages=[{"role": "user", "content": prompt}],
            stream=True,
        )


if __name__ == "__main__":
    rag = RagService()
    print("=== 测试 RAG 检索 ===")
    answer = rag.ask("如何拆卸火花塞？需要什么工具？")
    print(answer)
    print("\n=== 测试纯检索 ===")
    results = rag.search("气门间隙标准值")
    for r in results:
        print(f"[{r['source']} 第{r['page']}页] {r['content'][:100]}...")
