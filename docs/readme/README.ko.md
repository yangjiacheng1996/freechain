# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **계정 없음 · 라이선스 키 없음 · 능동적 외부 통신 없음 · LangChain 의존성 없음**
> — freegraph 그래프 런타임 위에 구축된 에이전트 프레임워크: 도구를 쓰고, 승인을 위해
> 일시 정지할 수 있고, 영속화·재생 가능한 에이전트를 수십 줄의 Python 으로 작성합니다.

![freechain badges](../assets/badges.svg)

**한국어** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**상태**: M1–M4 및 영어 문서 라운드 완료; 최초 기능 버전 **0.1.1** 릴리스 (yank 된 0.1.0 대체).

> **독립 구현 선언**: freechain 은 **완전한 독립 구현**이며 LangChain Inc. 제품이
> 아니고, 이 회사와 어떤 관계나 추천도 없습니다. LangChain / LangSmith / LangGraph 등
> 명칭은 기술적 대조(동일 이름 API 를 통한 마이그레이션 용이성) 위해서만 사용합니다.
> 심볼 단위 대조 매트릭스는 [`COMPAT.md`](../../COMPAT.md) 참조.

```mermaid
flowchart LR
    U["당신의 코드 / AI 에이전트"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain 프레임워크 계층"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["모델 노드"] -->|"tool_calls"| T["Tool Node 도구 실행"]
            T -->|"ToolMessage 보완"| M
            M -->|"tool_calls 없음"| G["Goal 검토(유휴 경계)"]
            G -->|"continue"| M
        end
        MW["Middleware 듀얼 트랙<br/>before/after agent·model(노드 트랙)<br/>wrap model/tool(래퍼 트랙)"] -.횡단.-> LOOP
    end
    LOOP --> FG["freegraph 런타임<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI 호환 · 벤더 SDK 제로"]
```

##freechain 으로 무엇을 만들 수 있나

| 만들고 싶은 것… | freechain 이 주는 것… |
|---|---|
| 코딩 / 운영 에이전트(도구·shell·파일 읽기쓰기) | `create_agent` + 열린 `Tool` 계약 + Shell / Filesystem / Skills 미들웨어 |
| 고객 지원 / 사내 어시스턴트(기민 작업 승인, PII 마스킹, 요약, 세션 간 기억) | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` 미들웨어 |
| 다단계 자동화 / RPA(재시도·폴백·호출 한도·중단 재개) | `Retry` / `Fallback` / `CallLimit` 미들웨어 + freegraph interrupt / checkpoint |
| 도구 카탈로그가 거대한 에이전트(컨텍스트에 안 들어감) | `ToolSearch`(BM25 지연 로드) / `LLMToolSelector`(LLM 선택) |
| 멀티 에이전트 협력(메인 에이전트가 서브 에이전트에 위임) | `SubAgentMiddleware`(격리 서브 에이전트 + 네이티브 비동기 경로) |
| LangChain 에서의 마이그레이션 | v1 과 동명한 코어 API + [`COMPAT.md`](../../COMPAT.md) 심볼 대조 + 39 개의差分 시나리오 |

## 30 초 만에 이해: 한 장의 그림

위 그림이 전체 구조입니다: **당신이 마주하는 것은 `create_agent` 하나뿐**; 모델과
도구는 ReAct 루프에서 왕복하고, Goal 플러그인은 유휴 경계에서 "목표가 정말 달성됐는가"
를 강제 검토합니다; 미들웨어는 여섯 종류의 훅으로 횡단 주입됩니다; 아래는 freegraph 가
상태 / 라우팅 / 영속화 / 중단 / 스트리밍을 제공합니다. 오른쪽은 벤더 SDK 제로 OpenAI
호환 프로바이더입니다.

## 기능 일람(기능 – demo 증명 – 문서 일대일 대응)

> 각 기능에는 세 개의入口가 있습니다: **일러스트**(보기), **오프라인 demo 스크립트**
> (돌려보며 이해), **문서 챕터**(깊이 이해). 일괄 실행:
> `uv run python examples/features/run_all.py`(24/24 오프라인·키 없음·통신 없음).
> 일러스트는 의존성 제로 생성기 [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py)
> 가出力합니다. 문서 챕터는 현재 중국어 간체입니다; 영어 문서는 계획 중입니다.

| 일러스트 | 기능 | demo 증명 | 문서 |
|---|---|---|---|
| ![메시지와 리듀서](../assets/features/01_messages.svg) | **메시지와 리듀서** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![도구 시스템](../assets/features/02_tools.svg) | **도구 시스템** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![모델 계약](../assets/features/03_models.svg) | **모델 계약** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![구조화 출력](../assets/features/04_structured_output.svg) | **구조화 출력** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![스트리밍](../assets/features/05_streaming.svg) | **스트리밍** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![에이전트와 ReAct 루프](../assets/features/06_agents.svg) | **에이전트와 ReAct 루프** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Goal 강제 검토](../assets/features/07_goal.svg) | **Goal 강제 검토** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware 듀얼 트랙](../assets/features/08_middleware.svg) | **Middleware 듀얼 트랙** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![영속화 / 중단 / Store](../assets/features/09_persistence.svg) | **영속화 / 중단 / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![재시도와 폴백](../assets/features/10_retry_fallback.svg) | **재시도와 폴백** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness 일람](../en/harness/index.md) |
| ![호출 한도](../assets/features/11_call_limits.svg) | **호출 한도** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness 일람](../en/harness/index.md) |
| ![요약과 컨텍스트 편집](../assets/features/12_context.svg) | **요약과 컨텍스트 편집** | [`12_context.py`](../../examples/features/12_context.py) | [harness 일람](../en/harness/index.md) |
| ![HITL 승인](../assets/features/13_hitl.svg) | **HITL 승인** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII 마스킹](../assets/features/14_pii.svg) | **PII 마스킹** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo 계획](../assets/features/15_todo.svg) | **Todo 계획** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![도구 검색과 선택](../assets/features/16_tool_search.svg) | **도구 검색과 선택** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![서브 에이전트](../assets/features/17_subagent.svg) | **서브 에이전트** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills 스킬](../assets/features/18_skills.svg) | **Skills 스킬** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![파일시스템과 검색](../assets/features/19_filesystem.svg) | **파일시스템과 검색** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![장기 기억](../assets/features/20_memory.svg) | **장기 기억** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell 명령](../assets/features/21_shell.svg) | **Shell 명령** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP 어댑터](../assets/features/22_mcp.svg) | **MCP 어댑터** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI 호환 프로바이더](../assets/features/23_providers.svg) | **OpenAI 호환 프로바이더** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness 팩토리](../assets/features/24_harness_factory.svg) | **Harness 팩토리** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct 루프와 middleware 듀얼 트랙: 훅의 위치

```mermaid
flowchart TB
    BA["before_agent(노드 트랙)"] --> BM["before_model(노드 트랙)"]
    BM --> WM["wrap_model_call(래퍼 트랙, 등록 순서 밖→안)"]
    WM --> MO["모델 호출"]
    MO --> AM["after_model(노드 트랙, 역순)"]
    AM -->|"tool_calls 있음"| WT["wrap_tool_call → Tool Node 디스패치"]
    WT --> BM
    AM -->|"tool_calls 없음"| GO["Goal 검토"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent(노드 트랙)"]
```

- **노드 트랙**(before/after agent·model): 그래프 실행 순서에 참여하고 스트림 관측과
  영속화가 가능; 상태 / 히스토리 재작성에 적합(`Summarization`, 백그라운드 shell 결과
  보완 등).
- **래퍼 트랙**(wrap model/tool): 그래프 노드를 늘리지 않고 단일 호출을 중첩; 재시도 /
  폴백 / 마스킹 / 승인 인터셉트에 적합.
- 래퍼만 사용하는 미들웨어는 **그래프 노드 제로**; 노드 트랙 노드는 필요할 때만
  컴파일(오버라이드된 훅만).

## 빠른 시작

오프라인·키 없음(CI / 로컬 검증, `FakeChatModel` 리플레이):

```bash
uv sync && uv run python examples/quickstart.py
```

실제 모델(자격 증명은 명시적으로 전달; 환경 변수는 절대 읽지 않음):

```python
from freechain.agents import create_agent
from freechain.chat_models import init_chat_model
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
agent = create_agent(model, [get_weather])
print(agent.invoke({"messages": [{"role": "user", "content": "베이징 날씨는？"}]}))
```

기타 실행 가능한 예: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(PII / todo / 도구 검색 / HITL / 요약 / 한도 오프라인 투어)와
[`examples/features/`](../../examples/features) 아래 24 개의 기능 demo.

## 도입 비용은 얼마나 낮은가

- **설치**: Python ≥ 3.11; 기본 의존성은 `freegraph` / `pydantic` / `httpx` / `anyio`
  뿐(벤더 SDK 제로, LangChain 의존성 제로). PyPI 현정은 `0.0.1` 자리표시자; 기능
  버전은 `0.1.1` 으로 릴리스 완료 (0.1.0 은 yank 됨).
- **학습 경로**: 예제 하나(10 줄) 읽기 → 실제 모델로 교체 → 필요 시 미들웨어 장착;
  소스를 읽지 않고도 완료 가능(본 README + `COMPAT.md` + 예제가 전체 표면).
- **AI 보조 코딩에 친화적**: LangChain v1 과 맞춘 명명, 단일入口 `create_agent`,
  자체 설명적 에러;차분 테스트가 상류와의 중복 동작을 고정하므로 AI 생성 LangChain
  스타일 코드는 대부분 그대로 동작합니다.

## 레드라인(CI 게이트화)

- 의존성 클로저에 `langchain*` / `langgraph*` / `langsmith*` / `deepagents` 없음
  (클로저 스캔 + 격리 venv 임포트 체크);
- 환경 변수를 읽지 않음, 능동적 외부 통신 없음, telemetry 내장 없음; 위험한 기능은
  명시적 승인 필요(제로 아웃바운드 소켓 게이트 + 소스 정적 스캔);
- 외부(LangChain 계열) 메시지 / 도구 객체를 그대로 운반하지 않음; 먼저 freechain
  형으로 변환;
- 독립 구현이며 LangChain 계열 상표 / 로고 / 공식 문안을 사용하지 않음.

## 사용자 문서(docs/)

전체入口: **[`docs/index.md`](../en/index.md)**(Overview + 전체 목차). 당신의 위치에서
경로를 고르세요:

| 당신은… | 경로 |
|---|---|
| freechain 을 처음 들어봄 | [Quickstart](../en/quickstart.md)(5 분 오프라인 + 실제 모델 실행) |
| 도입을 평가 중 | [설계 사상](../en/philosophy.md) → 본 README 기능 지도 → [COMPAT.md](../../COMPAT.md) |
| 코드를 작성하며 기능 검색 | 개념편 / Harness 편 / Provider 편(위 표 직접 링크); 각 기능에 오프라인 demo: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| LangChain 에서 마이그레이션 중 | [마이그레이션 가이드](../en/migration.md) |
| 테스트 작성 / 트러블슈팅 | [테스트와 오프라인 검수](../en/testing.md) |

### 저장소의 기타 문서

| 파일 | 내용 |
|---|---|
| [`docs/readme/`](.) | 다국어 README(본 파일 포함) |
| [`AGENTS.md`](../../AGENTS.md) | 헌법급 개발 가이드(100 개의 확인된 결정) |
| [`COMPAT.md`](../../COMPAT.md) | LangChain 개념 대조(SAME / STRICTER / DIFF / DEFERRED) +差分 베이스라인 |
| [`CHANGELOG.md`](../../CHANGELOG.md) | 버전 변경 기록 |
| [`RELEASING.md`](../../RELEASING.md) | 릴리스 매뉴얼(Releases → PyPI 자동 공개) |
| [`harness/weekly/`](../../harness/weekly) | 주간 진행 보고서 |
| [`examples/`](../../examples) | 실행 가능한 예(오프라인) |

## 로드맵

- **M1 ✅**: 최소 ReAct 트렁크 수직 슬라이스;
- **M2 ✅**: 프로바이더 계층과 구조화 출력(live 스모크 포함);
- **M3 ✅**: 미들웨어와 Harness 풀세트 + 실환경 E2E;
- **M4(진행 중)**: 호환·문서·릴리스 준비——공개 계약 동결(승인됨), CHANGELOG,
  0.1.1 릴리스 완료(0.1.0 yank)와 게이트 재확인.

**역사 설명(Q94)**: PyPI 의 `0.0.1` 은 **이름 예약 자리표시자**입니다
(`import freechain` 은 버전 번호만 반환). 기능은 이미 존재합니다; 자리표시자 기록은
보존되며, 현재 main 브랜치의 기능이 위와 같습니다.

License: MIT

![freechain star history](../assets/star-history.svg)
