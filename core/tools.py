"""
[09강: Tool Calling & MCP(Model Context Protocol) 개념]
- 에이전트가 사용할 수 있는 도구(Tools)의 정의 및 실행 인터페이스
"""

import json
from typing import Dict, Any, Callable

class ToolRegistry:
    """에이전트 Tool Registry (함수 카탈로그)"""
    def __init__(self, rag_engine, memory_engine):
        self.rag = rag_engine
        self.memory = memory_engine
        self.tools: Dict[str, Callable] = {}
        self.schemas: list = []
        self._register_default_tools()

    def register_tool(self, name: str, description: str, parameters: dict, func: Callable):
        self.tools[name] = func
        self.schemas.append({
            "name": name,
            "description": description,
            "parameters": parameters
        })

    def _register_default_tools(self):
        # 1. 맞춤법 규정 검색 도구
        self.register_tool(
            name="search_spelling_rule",
            description="한국어 맞춤법 및 띄어쓰기 공식 규정집 검색",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "검색할 단어 또는 표현"}
                },
                "required": ["query"]
            },
            func=self._tool_search_rule
        )

        # 2. 사용자 고유명사/단어 등록 도구
        self.register_tool(
            name="add_user_vocabulary",
            description="오탈자로 오인되지 않도록 사용자 단어장에 새로운 용어 추가",
            parameters={
                "type": "object",
                "properties": {
                    "word": {"type": "string", "description": "등록할 단어"}
                },
                "required": ["word"]
            },
            func=self._tool_add_vocab
        )

    def _tool_search_rule(self, query: str) -> str:
        rules = self.rag.retrieve_relevant_rules(query, top_k=2)
        if not rules:
            return "관련된 규정을 찾지 못했습니다."
        return json.dumps(rules, ensure_ascii=False)

    def _tool_add_vocab(self, word: str) -> str:
        self.memory.add_user_word(word)
        return f"단어 '{word}'가 사용자 단어장에 등록되었습니다."

    def execute_tool(self, tool_name: str, arguments: dict) -> Any:
        if tool_name in self.tools:
            return self.tools[tool_name](**arguments)
        return f"Error: Tool '{tool_name}' not found."
