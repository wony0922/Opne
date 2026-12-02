"""
[04~05강: LLM 구조와 프롬프트 엔지니어링 & In-Context Learning]
- Google Gemini 2.5 Flash / OpenAI 통합 클라이언트
- 구조화된 JSON 응답 유도 (Structured Output Prompting)
- Few-Shot In-Context Learning을 통한 고품질 교정
- API 키 부재 시 자동 로컬 규칙 기반 Fallback 지원
"""

import json
import requests
import config

from core import api_usage, local_evaluator
from core.korean_rules import KoreanRuleEngine
from core.transformer_model import TransformerSpellChecker
from core.settings import settings
import threading

PROMPT_SYSTEM = """당신은 코드 에디터의 린터(Linter)처럼 실시간으로 한국어 글쓰기를 검사하고 안내하는 'AI 에이전트 린터'입니다.
사용자가 작성한 문장을 정밀 분석하여 맞춤법, 띄어쓰기, 오탈자, 어색한 문맥을 찾아내고 친절한 수정 안내를 제공하세요.

[검사 원칙]
1. 단순 오탈자, 맞춤법 오류, 띄어쓰기 오류를 우선 탐지합니다.
2. 문장의 원래 의미나 작성자의 어투(톤)를 훼손하지 마세요.
3. 전문용어, 영어 약어, 고유명사, 신조어는 문맥상 자연스럽다면 억지로 고치지 마세요.
4. 반드시 아래 JSON 형식으로만 답변하세요. 오류가 없으면 "has_error": false 로 반환하세요.

[Few-Shot 예시]
입력: "오늘 회의 몇일인지 아시는분 있나요? 내일 됄까요?"
출력:
{
  "has_error": true,
  "original": "오늘 회의 몇일인지 아시는분 있나요? 내일 됄까요?",
  "corrected": "오늘 회의 며칠인지 아시는 분 있나요? 내일 될까요?",
  "errors": [
    {
      "wrong": "몇일",
      "fixed": "며칠",
      "reason": "'몇'과 '일'의 결합이 아니므로 소리 나는 대로 '며칠'로 적습니다."
    },
    {
      "wrong": "아시는분",
      "fixed": "아시는 분",
      "reason": "'분'은 의존명사이므로 앞말과 띄어 씁니다."
    },
    {
      "wrong": "됄까요",
      "fixed": "될까요",
      "reason": "'되-' 뒤에 어미 '-ㄹ까요'가 결합한 형태입니다."
    }
  ]
}

입력: "안녕하세요. 인공지능 지능시스템 과제 진행 중입니다."
출력:
{
  "has_error": false,
  "original": "안녕하세요. 인공지능 지능시스템 과제 진행 중입니다.",
  "corrected": "안녕하세요. 인공지능 지능시스템 과제 진행 중입니다.",
  "errors": []
}
"""

class LLMClient:
    def __init__(self):
        self.provider = config.LLM_PROVIDER
        self.gemini_key = config.GEMINI_API_KEY
        self.openai_key = config.OPENAI_API_KEY
        # 04강: 오픈소스 트랜스포머(KoGrammar) — API 키가 없을 때만 쓰는 예비 모델.
        # 키가 있으면 한 번도 호출되지 않으므로 불러오지 않음 (메모리·시작 시간 절약)
        self.transformer_checker = None if config.HAS_CLOUD_LLM else TransformerSpellChecker()
        self._checker_lock = threading.Lock()

    def local_checker(self):
        """로컬 KoGrammar (키가 있어 처음에 안 불러왔다면, 로컬 전용 모드를 켰을 때 그때 불러옴)"""
        with self._checker_lock:
            if self.transformer_checker is None:
                self.transformer_checker = TransformerSpellChecker()
            return self.transformer_checker

    @staticmethod
    def cloud_allowed() -> bool:
        return not settings.get("local_only")

    def proofread(self, text: str, rag_context: str = "", user_vocab: list = None, protected=None) -> dict:
        """
        맞춤법/문맥 교정 수행 (트랜스포머 모델 및 LLM/규칙 엔진)
        """
        # 1. 사용자가 명시적으로 Gemini/OpenAI API 키를 설정한 경우 클라우드 LLM 사용
        cloud = self.cloud_allowed()  # 로컬 전용 모드면 키가 있어도 클라우드를 부르지 않음
        if cloud and self.provider == "gemini" and self.gemini_key and not self.gemini_key.startswith("your_gemini"):
            user_vocab_str = ", ".join(user_vocab) if user_vocab else "없음"
            user_prompt = f"""[사용자 개인 단어장]: {user_vocab_str}
[참고 맞춤법 규정]:\n{rag_context if rag_context else "관련 규정 없음"}
[검사 대상 텍스트]:\n{text}"""
            return self._call_gemini(user_prompt, text)
        elif cloud and self.provider == "openai" and self.openai_key and not self.openai_key.startswith("your_openai"):
            user_vocab_str = ", ".join(user_vocab) if user_vocab else "없음"
            user_prompt = f"""[사용자 개인 단어장]: {user_vocab_str}
[참고 맞춤법 규정]:\n{rag_context if rag_context else "관련 규정 없음"}
[검사 대상 텍스트]:\n{text}"""
            return self._call_openai(user_prompt, text)
        elif self.transformer_checker is not None or not cloud:
            # 2. API 키가 없거나 로컬 전용 모드면 로컬 KoGrammar 후보를 Evaluator로 검사해 통과한 것만 사용
            checker = self.local_checker()
            if not checker.is_loaded:
                return self._fallback_rule_engine(text)  # 모델을 불러오는 동안은 규칙 엔진으로
            return local_evaluator.proofread(checker, text, protected or ())
        else:
            return self._fallback_rule_engine(text)

    def _call_gemini(self, prompt: str, original_text: str) -> dict:
        """Google Gemini API 호출"""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent?key={self.gemini_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": PROMPT_SYSTEM + "\n\n" + prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json"
            }
        }
        try:
            api_usage.record("gemini")
            resp = requests.post(url, headers=headers, json=payload, timeout=8)
            if resp.status_code == 200:
                data = resp.json()
                text_out = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text_out)
        except Exception as e:
            print(f"[LLM] Gemini 호출 오류: {e}")
        return self._fallback_rule_engine(original_text)

    def _call_openai(self, prompt: str, original_text: str) -> dict:
        """OpenAI API 호출"""
        api_usage.record("openai")
        url = "https://api.openai.com/v1/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.openai_key}"
        }
        payload = {
            "model": config.OPENAI_MODEL,
            "messages": [
                {"role": "system", "content": PROMPT_SYSTEM},
                {"role": "user", "content": prompt}
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=8)
            if resp.status_code == 200:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception as e:
            print(f"[LLM] OpenAI 호출 오류: {e}")
        return self._fallback_rule_engine(original_text)

    def _fallback_rule_engine(self, text: str) -> dict:
        """지능형 한국어 규칙 및 패턴 엔진 기반 맞춤법 교정 (API 키 미설정 시에도 광범위하게 오타 자동 탐지)"""
        return KoreanRuleEngine.proofread(text)
