# ⚡ AgenticLinter: 오픈소스 트랜스포머 기반 실시간 AI 맞춤법 린터

코드 개발 에디터(VS Code, Cursor 등)의 **실시간 Linter(린터)**처럼, PC 사용자가 글을 작성할 때 오탈자나 어색한 맞춤법을 실시간으로 감지하여 적절한 수정안과 사유를 화면에 플로팅 툴팁으로 안내하는 지능형 에이전트 프로그램입니다.

**외부 유료/클라우드 API 키(OpenAI, Gemini 등) 입력이 일절 필요 없으며**, Hugging Face에 공개된 한국어 오픈소스 트랜스포머(KoBART) 모델과 지능형 한국어 규칙 엔진을 결합하여 다운로드 즉시 무료로 완전 자립 동작합니다.

---

## 📚 지능시스템 01~11강 핵심 이론 연계

| 강의 | 적용 기술 | 프로그램 내 구현 모듈 |
| :--- | :--- | :--- |
| **01~02강** | **NLP 텍스트 전처리 & 토큰화** | `core/preprocessor.py`<br>• 연속 공백 정규화 및 문장 분절(Sentence Boundary Detection)<br>• 한글 음절 초성/중성/종성 분해 및 두벌식 키스트로크 오토마타 조립 |
| **03~04강** | **임베딩 & Transformer 구조** | `core/transformer_model.py` & `core/embedding.py`<br>• **Hugging Face 오픈소스 트랜스포머(KoBART Seq2Seq)** 모델 탑재<br>• 자모 N-gram 코사인 유사도(Cosine Similarity)를 통한 원문 의미 왜곡 방지 가드레일 |
| **05강** | **프롬프트 엔지니어링 & ICL** | `core/llm_client.py`<br>• 다중 에러 추출(Diff Parser) 및 정형화된 JSON 에러 스키마(`wrong`, `fixed`, `reason`) 생성 |
| **06 & 11강**| **RAG & Long-term Memory** | `core/memory.py`<br>• 한국어 어문 규정 RAG 검색기 + 사용자 개인 단어장(고유명사) 영구 기억 저장소 |
| **07~08강** | **AI 에이전트 시스템 설계** | `core/agents.py`<br>• **Perception**(입력 버퍼 감지) ➔ **Reasoning**(추론) ➔ **Action**(오버레이 UI) 제어 루프 |
| **09강** | **Tool Calling & MCP** | `core/tools.py`<br>• `search_spelling_rule`, `add_user_vocabulary` 등 에이전트 도구 카탈로그 표준화 |
| **10강** | **Multi-Agent Collaboration** | `core/agents.py`<br>• **Watcher**(감시) ➔ **Proofreader**(교정) ➔ **Validator**(검증) ➔ **UI Coordinator**(안내) |

---

## 🤖 탑재된 오픈소스 AI 모델 소개

- **모델명**: [KoBART Spell-Checker (`heewon/kobart-spell-checker`)](https://huggingface.co/heewon/kobart-spell-checker)
- **모델 설명**:
  - **SK Telecom의 KoBART(Korean BART) 아키텍처를 기반으로 한국어 맞춤법 교정에 특화 파인튜닝된 Seq2Seq 트랜스포머 모델입니다.**
  - **지능시스템 04강 (Transformer와 대규모 언어모델 구조)의 핵심 이론을 완벽하게 구현한 모듈입니다.**
  - 한국어 위키백과, 뉴스, 도서 등 수십 GB의 대규모 말뭉치로 사전 훈련(Pre-trained)된 인코더-디코더(BART) 구조 위에, 국립국어원 표준 교정 데이터셋을 노이즈 복원(Denoising Autoencoder) 방식으로 학습시켜 문맥에 맞는 자연스러운 맞춤법 및 띄어쓰기 교정을 수행합니다.

---

## 🚀 원클릭 실행 방법 (API 키 입력 불필요)

처음 프로그램을 다운받은 사람도 번거로운 설정 없이 더블 클릭 한 번으로 모든 게 해결됩니다.

1. **[run.bat](run.bat) 파일을 마우스로 더블 클릭**합니다.
2. 실행 시 필요한 패키지(`transformers`, `torch`, `pynput` 등)를 스스로 검사하여 부족할 경우 **자동으로 다운로드 및 설치**합니다.
3. 실행과 동시에 모던한 **메인 제어 센터 GUI 대시보드**가 열리며, **별도의 API 키 입력 없이 즉시 실시간 감지가 시작**됩니다.

---

## 🖥️ 메인 제어 센터 GUI (Control Dashboard)

프로그램이 실행되면 콘솔 창뿐만 아니라 직관적이고 세련된 다크 테마의 **제어 센터 GUI 창**이 함께 제공됩니다:

- **실시간 감지 ON / OFF 스위치**: 마우스 클릭 한 번으로 백그라운드 키보드 감지를 켜고 끌 수 있습니다. (단축키 `Ctrl + Shift + S`와 실시간 동기화)
- **AI 엔진 상태 모니터**: 상단 뱃지로 오픈소스 트랜스포머 AI 모델의 준비 및 가동 상태를 실시간 표시합니다.
- **맞춤법 즉석 테스트 (Playground)**: 메모장을 켜지 않고도 대시보드 안에서 문장을 입력하고 즉시 AI 교정 결과를 테스트해 볼 수 있습니다.
- **실시간 교정 히스토리 (Live History)**: 어디서든 글을 쓰다 감지된 오타와 교정 내역이 테이블에 시간순으로 실시간 기록됩니다.
- **단축키 안내 및 린터 오버레이 팝업**: 화면 우측 하단의 플로팅 린터 팝업 카드와 완벽하게 연동됩니다.

---

## ⌨️ 단축키 안내

| 단축키 | 기능 설명 |
| :--- | :--- |
| **`Ctrl + Shift + S`** | **실시간 감지 ON / OFF 토글** (작업표시줄 우측 하단에 상태 토스트 표시) |
| **`Ctrl + Alt + C`** | **클립보드 텍스트 즉시 검사** (블록 지정 후 복사(Ctrl+C) 후 단축키 누르면 즉시 분석) |
| **`Tab`** | 검사 안내 팝업에서 **교정안 클립보드 자동 복사** (이후 `Ctrl+V`로 바로 교체) |
| **`A`** | 오류로 표시된 단어를 **사용자 단어장에 등록** (앞으로 오탈자로 경고하지 않음) |
| **`Esc`** | 안내 팝업 닫기 (무시) |

---

## ⚖️ 오픈소스 라이선스 고지 및 준수 사항 (Open Source Licenses & Compliance)

본 프로젝트는 오픈소스 생태계의 소프트웨어와 사전 학습된 모델을 활용하며, 각 오픈소스의 라이선스 규정을 엄격히 준수합니다.

### 1. 사용된 오픈소스 목록

| 분류 | 소프트웨어 / 모델명 | 원저작자 / 프로젝트 | 라이선스 |
| :--- | :--- | :--- | :--- |
| **AI 모델** | **KoBART Spell-Checker** | heewon (Base: SK Telecom) | **Apache License 2.0** |
| **AI 모델** | **SKT KoBART Base** | SK Telecom | **Apache License 2.0** |
| **라이브러리**| **Hugging Face Transformers** | Hugging Face Inc. | **Apache License 2.0** |
| **라이브러리**| **PyTorch (`torch`)** | Meta Platforms, Inc. | **Modified BSD License** |
| **라이브러리**| **pynput** | Moses Palmer | **GNU LGPL-3.0** |
| **라이브러리**| **NumPy** | NumPy Developers | **BSD 3-Clause License** |
| **라이브러리**| **python-dotenv** | Saurabh Kumar | **BSD 3-Clause License** |

---

### 2. 라이선스 준수 상태 종합 요약 (Compliance Status Summary)

| 대상 컴포넌트 | 적용 라이선스 | 주요 법적 요건 | 본 프로젝트의 준수 방식 | 최종 상태 |
| :--- | :--- | :--- | :--- | :---: |
| **KoBART Spell-Checker**<br>(`heewon/kobart-spell-checker`) | **Apache 2.0** | • 원저작자 고지<br>• 라이선스 사본 포함<br>• 모델 수정 여부 명시 | • SKT 및 heewon 원저작자 표기 완료<br>• 공식 Hugging Face Hub에서 직접 다운로드하여 무수정 추론 용도로만 호출<br>• `README.md` 및 `LICENSE` 파일에 전문 수록 | **✅ 준수 완료** |
| **Hugging Face Transformers** | **Apache 2.0** | • 저작권 및 라이선스 고지<br>• 상표권 무단 사용 금지 | • Hugging Face Inc. 저작권 표기<br>• 표준 외부 라이브러리로 활용 | **✅ 준수 완료** |
| **PyTorch (`torch`)** | **Modified BSD**<br>(BSD 3-Clause) | • 저작권 표기 유지<br>• 보증 부인(Disclaimer) 고지<br>• 기여자 이름 무단 홍보 금지 | • Meta Platforms 저작권 명시<br>• 무보증/면책 조항 전문 수록 완료 | **✅ 준수 완료** |
| **pynput** | **GNU LGPL-3.0** | • **동적 링크(Dynamic Linking)** 준수<br>• 라이브러리 수정 시 해당 코드 공개 | • `pynput` 내부 코드를 수정하지 않고 외부 pip 모듈로 **동적 임포트(`import pynput`)**만 수행<br>• 본 프로그램 독자 소스코드의 GPL 전염/강제 공개 의무 없음 | **✅ 준수 완료** |
| **NumPy & python-dotenv** | **BSD 3-Clause** | • 저작권 및 면책 고지 유지 | • 각 라이브러리 저작권 및 라이선스 표기 완료 | **✅ 준수 완료** |
