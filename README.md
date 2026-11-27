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
3. Hugging Face에서 한국어 맞춤법 모델 가중치를 자동 로드하며, **별도의 API 키 입력 없이 즉시 실시간 감지가 시작**됩니다.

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

### 2. 라이선스별 주요 특징 비교

| 라이선스 | 상업적 이용 | 수정 및 재배포 | 특허권 부여 | 전체 소스코드 공개 의무 |
| :--- | :---: | :---: | :---: | :---: |
| **Apache License 2.0** | 허용 (자유) | 허용 (수정 사항 고지 필요) | 명시적 특허 라이선스 부여 | **없음** (독점 소프트웨어 결합 가능) |
| **BSD 3-Clause** | 허용 (자유) | 허용 (저작권/면책조항 유지) | 별도 조항 없음 | **없음** (자유롭게 결합 및 활용) |
| **GNU LGPL-3.0** | 허용 (자유) | 허용 (라이브러리 형태 동적 링크) | 특허 침해 제약 보호 | **라이브러리 자체 수정 시 해당 라이브러리 소스만 공개** (이를 사용하는 응용 프로그램 전체를 공개할 필요는 없음) |

---

### 3. 최종적으로 반드시 지켜야 할 사항 (Compliance Checklist)

본 프로그램을 과제로 제출하거나, 타인에게 배포 및 수정/활용할 때 법적·윤리적으로 준수해야 하는 핵심 요구사항입니다:

1. **저작권 및 라이선스 고지 유지 (Notice & Attribution)**:
   - 본 프로그램의 소스코드나 바이너리를 재배포할 때, 포함된 원저작자의 **저작권 표시(Copyright Notice)**와 각 라이선스 사본(또는 본 README의 라이선스 고지)을 반드시 그대로 보존해야 합니다.
2. **수정 사항 명시 (State Changes - Apache 2.0)**:
   - Apache 2.0 라이선스가 적용된 파일이나 모델 가중치를 수정하여 배포하는 경우, 해당 파일이 수정되었다는 사실을 안내 파일에 명시해야 합니다.
3. **상표권 사용 금지 (No Trademark Use)**:
   - 원저작자(SK Telecom, Hugging Face, Meta 등)의 상표나 제품명을 보증의 의미로 무단 사용할 수 없습니다.
4. **LGPL-3.0 동적 링크 준수 (Dynamic Linking)**:
   - `pynput`은 LGPL-3.0 라이선스이므로, 파이썬 패키지 의존성(pip 모듈) 형태로 동적 참조(Import)하여 사용해야 합니다. (현재 프로젝트 구조는 표준 pip 모듈을 동적 임포트하므로 본 프로그램의 독자적 코드를 강제로 GPL로 공개할 의무가 발생하지 않습니다.)
5. **보증 부인 및 책임 제한 (Disclaimer of Warranty)**:
   - 모든 오픈소스는 "있는 그대로(AS IS)" 제공되며, 모델의 추론 결과나 소프트웨어 사용으로 인해 발생하는 직·간접적인 손해에 대해 원저작자는 법적 책임을 지지 않습니다.
