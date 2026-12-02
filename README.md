# ⚡ Opne: 실시간 AI 맞춤법 린터

코드 개발 에디터(VS Code, Cursor 등)의 **실시간 Linter(린터)**처럼, PC 사용자가 글을 작성할 때 오탈자나 어색한 맞춤법을 실시간으로 감지하여 적절한 수정안과 사유를 화면에 플로팅 툴팁으로 안내하는 지능형 에이전트 프로그램입니다.

**API 키 없이도 바로 동작합니다.** 키가 없으면 내장 규칙 엔진 + Kiwi 형태소 분석기 + 오픈소스 트랜스포머(KoGrammar)로 PC 안에서만 검사하고, 바른(Bareun)·Gemini API 키를 `.env`에 넣으면 더 정확한 교정을 받을 수 있습니다.

---

## 🤖 사용하는 교정 엔진

| 엔진 | 필요한 것 | 역할 |
| :--- | :--- | :--- |
| 내장 규칙 엔진 | 없음 | 자주 틀리는 표기·문맥 혼동어(결재/결제 등) |
| Kiwi 형태소 분석기 (`kiwipiepy`) | 없음 | 띄어쓰기, 부정어 판별 |
| KoGrammar (`theSOL1/kogrammar-distil`) | 없음 (최초 1회 자동 다운로드) | API 키가 없을 때 쓰는 로컬 트랜스포머 교정 모델 (KoBART 기반, 국립국어원 말뭉치로 파인튜닝) |
| 바른(Bareun) 맞춤법 API | `BAREUN_API_KEY` | 형태소 분석 기반 맞춤법·띄어쓰기 1단계 교정 |
| Gemini / OpenAI | `GEMINI_API_KEY` 또는 `OPENAI_API_KEY` | 문맥·동음이의어 보완 (문장이 끝났거나 직접 검사할 때만 호출) |

---

## 🚀 실행 방법

1. **[run.bat](run.bat) 파일을 더블 클릭**합니다. (API를 쓰지 않고 로컬 엔진만 쓰려면 [run_local.bat](run_local.bat))
2. 필요한 패키지를 스스로 검사하여 부족하면 **자동으로 설치**합니다.
3. 처음 실행하면 `.env.example`을 복사해 `.env`를 만듭니다. API 키를 쓰려면 `.env`에 키를 넣고 다시 실행하세요. (키가 없으면 로컬 엔진으로 동작)
4. **메인 제어 센터 GUI 대시보드**가 열리며 실시간 감지가 시작됩니다.

---

## 🖥️ 메인 제어 센터 GUI (Control Dashboard)

- **실시간 감지 ON / OFF 스위치**: 단축키 `Ctrl + Shift + S`와 실시간 동기화
- **AI 엔진 상태 표시**: 지금 실제로 쓰이는 교정 엔진(예: 바른 + Gemini, 규칙 + 로컬 KoGrammar)을 표시
- **맞춤법 즉석 테스트 (Playground)**: 대시보드 안에서 문장을 입력하고 바로 교정 결과 확인
- **실시간 교정 히스토리**: 감지된 오타와 교정 내역을 시간순으로 기록
- **단어장**: 신조어·전문용어를 등록·삭제 (등록한 단어는 오류로 지적하지 않음)
- **설정**: 검사 시점, 재검사 간격, Gemini 사용 시점, 끝 부호·채팅체 무시, 로컬 전용 모드

---

## 🧭 교정 파이프라인

> [!NOTE]
> **규칙 엔진 → 바른(Bareun) → RAG → Gemini/KoGrammar → 출력 Guardrail** 순서의 계층형 교정 파이프라인입니다.

```mermaid
flowchart TD
    A["사용자 입력 텍스트 (UI Automation 실시간 감지)"] --> B{"1단계: Bareun 형태소 검사기"}
    B -->|"기초 오타·띄어쓰기·조사 (0.1s)"| C["1차 형태소 교정안 도출"]
    B -->|"오프라인 / Fallback"| D["내장 한국어 지능형 규칙 엔진"]
    
    C --> E["2단계: RAG 규정집 검색 & 장기 기억(Memory)"]
    D --> E
    
    E --> F["3단계: Gemini Agent / KoBART 앙상블"]
    F -->|"문맥 파악 · 어조 다듬기 · 동음이의어 보정"| G["최종 지능형 교정안"]
    
    G --> H["Validator Agent (코사인 유사도 의미 보존 검증)"]
    H -->|"오류 감지 시"| I["플로팅 린터 팝업 (HWP 빨간 밑줄 표기)"]
    H -->|"정상 문장"| J["검사 통과 (팝업 미노출)"]
```

- **0단계 (규칙 엔진)**: 확실한 오류는 원문에서 먼저 고침.
- **1단계 (Bareun API)**: 형태소 분석을 통해 띄어쓰기, 표준어, 맞춤법, 조사/어미 오류를 정밀 검출. (키가 없으면 Kiwi로 띄어쓰기 보완)
- **2단계 (Gemini / KoGrammar)**: 형태소 분석기가 놓치기 쉬운 문맥상 어색한 단어, 동음이의어(결제/결재 등)를 보완.
- **가드레일 (출력 검증)**: 자모 n-gram 벡터의 코사인 유사도가 0.30 미만이면(엉뚱한 문장) 보류하고, 숫자나 부정어(안·못·않)가 바뀌면(뜻 뒤집힘) 보류한 뒤 최종 교정안 채택.

---

## 🎬 시연 영상 (실행 결과)

이미지를 누르면 영상이 열립니다. (영상 파일은 [demo](demo) 폴더에 있습니다)

| 1. 기본 사용 (55초) | 2. 단축키 검사 · 설정 · 단어장 (38초) | 3. Tab으로 자동 교정 (10초) |
| :---: | :---: | :---: |
| [![기본 사용](demo/demo_1_basic.jpg)](demo/demo_1_basic.mp4) | [![단축키 검사·설정·단어장](demo/demo_2_hotkey_settings.jpg)](demo/demo_2_hotkey_settings.mp4) | [![Tab 자동 교정](demo/demo_3_tab_autofix.jpg)](demo/demo_3_tab_autofix.mp4) |
| 메모장·카카오톡·브라우저에서 글을 쓰면 실시간으로 틀린 말을 찾아 팝업으로 안내 | `Ctrl + Alt + Space`로 입력창 전체 검사, 설정 창과 단어장 사용 | 팝업이 떠 있을 때 `Tab`을 누르면 입력창의 틀린 부분만 교정안으로 바뀜 |

---

## ⌨️ 단축키 안내

| 단축키 | 기능 설명 |
| :--- | :--- |
| **`Ctrl + Shift + S`** | **실시간 감지 ON / OFF 토글** (화면 우측 하단에 상태 토스트 표시) |
| **`Ctrl + Alt + C`** | **클립보드 텍스트 즉시 검사** (블록 지정 후 복사(Ctrl+C)하고 누르면 바로 분석) |
| **`Ctrl + Alt + Space`** | **지금 입력창 전체 즉시 검사** |
| **`Tab`** | 검사 팝업이 떠 있을 때 **입력창의 틀린 부분을 교정안으로 바로 고침** (직접 못 고치는 창이면 교정안을 클립보드에 복사) |
| **`Esc`** | 안내 팝업 닫기 (무시) |

> 팝업은 글을 쓰던 창의 포커스를 뺏지 않도록 키보드 입력을 받지 않습니다. 단어장 등록은 팝업의 **'단어장 등록'** 버튼을 클릭하세요.
> 팝업이 떠 있는 동안 Tab·Esc는 Opne가 받으므로 다른 프로그램에는 전달되지 않습니다.

---

## ⚖️ 오픈소스 라이선스 고지 및 준수 사항 (Open Source Licenses & Compliance)

본 프로젝트는 오픈소스 생태계의 소프트웨어와 사전 학습된 모델을 활용하며, 각 오픈소스의 라이선스 규정을 엄격히 준수합니다.

### 1. 사용된 오픈소스 목록

| 분류 | 소프트웨어 / 모델명 | 원저작자 / 프로젝트 | 라이선스 |
| :--- | :--- | :--- | :--- |
| **AI 모델** | **KoGrammar (`theSOL1/kogrammar-distil`, `kogrammar-base`)** | theSOL1 (Base: gogamza/kobart-base-v2) | **Apache License 2.0** |
| **AI 모델** | **KoBART Base v2** | gogamza (SK Telecom KoBART 기반) | **Apache License 2.0** |
| **라이브러리**| **Hugging Face Transformers** | Hugging Face Inc. | **Apache License 2.0** |
| **라이브러리**| **PyTorch (`torch`)** | Meta Platforms, Inc. | **Modified BSD License** |
| **라이브러리**| **pynput** | Moses Palmer | **GNU LGPL-3.0** |
| **라이브러리**| **NumPy** | NumPy Developers | **BSD 3-Clause License** |
| **라이브러리**| **python-dotenv** | Saurabh Kumar | **BSD 3-Clause License** |
| **라이브러리**| **Kiwi (`kiwipiepy`)** | bab2min | **Apache License 2.0** |
| **라이브러리**| **bareunpy** | Baikal AI | **BSD 3-Clause License** |
| **라이브러리**| **uiautomation** | yinkaisheng | **Apache License 2.0** |
| **라이브러리**| **requests** | Python Software Foundation | **Apache License 2.0** |

---

### 2. 라이선스 준수 상태 종합 요약 (Compliance Status Summary)

| 대상 컴포넌트 | 적용 라이선스 | 주요 법적 요건 | 본 프로젝트의 준수 방식 | 최종 상태 |
| :--- | :--- | :--- | :--- | :---: |
| **KoGrammar**<br>(`theSOL1/kogrammar-distil`) | **Apache 2.0** | • 원저작자 고지<br>• 라이선스 사본 포함<br>• 모델 수정 여부 명시 | • theSOL1 및 KoBART 원저작자 표기 완료<br>• 공식 Hugging Face Hub에서 직접 다운로드하여 무수정 추론 용도로만 호출<br>• `README.md` 및 `LICENSE` 파일에 전문 수록 | **✅ 준수 완료** |
| **Hugging Face Transformers** | **Apache 2.0** | • 저작권 및 라이선스 고지<br>• 상표권 무단 사용 금지 | • Hugging Face Inc. 저작권 표기<br>• 표준 외부 라이브러리로 활용 | **✅ 준수 완료** |
| **PyTorch (`torch`)** | **Modified BSD**<br>(BSD 3-Clause) | • 저작권 표기 유지<br>• 보증 부인(Disclaimer) 고지<br>• 기여자 이름 무단 홍보 금지 | • Meta Platforms 저작권 명시<br>• 무보증/면책 조항 전문 수록 완료 | **✅ 준수 완료** |
| **pynput** | **GNU LGPL-3.0** | • **동적 링크(Dynamic Linking)** 준수<br>• 라이브러리 수정 시 해당 코드 공개 | • `pynput` 내부 코드를 수정하지 않고 외부 pip 모듈로 **동적 임포트(`import pynput`)**만 수행<br>• 본 프로그램 독자 소스코드의 GPL 전염/강제 공개 의무 없음 | **✅ 준수 완료** |
| **NumPy & python-dotenv** | **BSD 3-Clause** | • 저작권 및 면책 고지 유지 | • 각 라이브러리 저작권 및 라이선스 표기 완료 | **✅ 준수 완료** |
