# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Inga konton · inga license keys · ingen aktiv utgående trafik · ingen
> LangChain-beroende** — ett agentframework ovanpå freegraphs graf-runtime: skriv
> agenter som använder verktyg, kan pausas för godkännande samt persisteras &
> uppspelaras, i några dussin rader Python.

![freechain badges](../assets/badges.svg)

**Svenska** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Status**: M1–M4 och den engelska dok-rundan klara; första capability-version **0.1.1** släppt (ersätter den yankade 0.1.0).

> **Förklaring om oberoende implementering**: freechain är en **helt oberoende
> implementering**, ingen produkt från LangChain Inc. och utan något samband med
> den. Namnen LangChain / LangSmith / LangGraph förekommer endast som
> beskrivande jämförelser (samma API-namn underlättar migrering); symbol-för-symbol-
> matrisen finns i [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Din kod / AI-agent"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain framework-lager"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["modellnod"] -->|"tool_calls"| T["Tool Node kör verktyg"]
            T -->|"ToolMessage ifyllnad"| M
            M -->|"inga tool_calls"| G["Goal-granskning (idle-gräns)"]
            G -->|"continue"| M
        end
        MW["Middleware dubbla spår<br/>before/after agent·model (nodspår)<br/>wrap model/tool (wrapper-spår)"] -.tvärgående.-> LOOP
    end
    LOOP --> FG["freegraph runtime<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-kompatibel · noll leverantörs-SDK"]
```

## Vad kan du bygga med det

| Vill du bygga… | freechain ger dig… |
|---|---|
| kodnings-/ops-agent (verktyg, shell, fil läs/skriv) | `create_agent` + öppet `Tool`-kontrakt + Shell / Filesystem / Skills middleware |
| support-/intern assistent (godkännande för känsliga operationer, PII-redigering, sammanfattningar, minne mellan sessioner) | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` middleware |
| flerstegsautomatisering / RPA (omförsök, fallback, anropsgränser, avbryta & återuppta) | `Retry` / `Fallback` / `CallLimit` middleware + freegraph interrupt / checkpoint |
| agent med enorm verktygskatalog | `ToolSearch` (BM25 lazy loading) / `LLMToolSelector` (LLM väljer) |
| multiagent-samarbete (delegera till subagenter) | `SubAgentMiddleware` (isolerade subagenter + native async-väg) |
| migrera från LangChain | kärn-API med samma namn + [`COMPAT.md`](../../COMPAT.md) + 39 differensscenarier |

## På 30 sekunder: ett diagram

Diagrammet ovan är hela arkitekturen: **du möter bara `create_agent`**; modell och
verktyg alternerar i ReAct-loopen; Goal-plugin-granskar vid idle-gränsen om målet
verkligen uppnåddes; middleware skär igenom via sex hook-typer; nedan levererar
freegraph tillstånd / routing / persistens / avbrott / streaming; till höger den
OpenAI-kompatibla leverantören utan leverantörs-SDK.

## Funktionöversikt (funktion – demo – doc, en mot en)

> Varje funktion har tre dörrar: en **illustration** (se), ett **offline demo-skript**
> (köra), ett **dokumentationskapitel** (förstå). Kör allt med
> `uv run python examples/features/run_all.py` (24/24 offline, utan nycklar, utan
> nätverk). Illustrationerna genereras av beroendefri generatorn
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py).
> Dokumentationskapitlen är för närvarande på kinesiska; en engelsk omgång är planerad.

| Illustration | Funktion | Demo | Doc |
|---|---|---|---|
| ![Meddelanden & reducerare](../assets/features/01_messages.svg) | **Meddelanden & reducerare** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Verktygssystem](../assets/features/02_tools.svg) | **Verktygssystem** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Modellkontrakt](../assets/features/03_models.svg) | **Modellkontrakt** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Strukturerat utdata](../assets/features/04_structured_output.svg) | **Strukturerat utdata** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent & ReAct-loop](../assets/features/06_agents.svg) | **Agent & ReAct-loop** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Obligatorisk Goal-granskning](../assets/features/07_goal.svg) | **Obligatorisk Goal-granskning** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware dubbla spår](../assets/features/08_middleware.svg) | **Middleware dubbla spår** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistens / interrupt / Store](../assets/features/09_persistence.svg) | **Persistens / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & fallback](../assets/features/10_retry_fallback.svg) | **Retry & fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness-index](../en/harness/index.md) |
| ![Anropsgränser](../assets/features/11_call_limits.svg) | **Anropsgränser** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness-index](../en/harness/index.md) |
| ![Sammanfattning & context-redigering](../assets/features/12_context.svg) | **Sammanfattning & context-redigering** | [`12_context.py`](../../examples/features/12_context.py) | [harness-index](../en/harness/index.md) |
| ![HITL-godkännande](../assets/features/13_hitl.svg) | **HITL-godkännande** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII-redigering](../assets/features/14_pii.svg) | **PII-redigering** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo-planering](../assets/features/15_todo.svg) | **Todo-planering** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Verktygssök & -val](../assets/features/16_tool_search.svg) | **Verktygssök & -val** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Subagenter](../assets/features/17_subagent.svg) | **Subagenter** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Filsystem & sök](../assets/features/19_filesystem.svg) | **Filsystem & sök** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Långtidsminne](../assets/features/20_memory.svg) | **Långtidsminne** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell-kommandon](../assets/features/21_shell.svg) | **Shell-kommandon** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP-adapter](../assets/features/22_mcp.svg) | **MCP-adapter** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI-kompatibel leverantör](../assets/features/23_providers.svg) | **OpenAI-kompatibel leverantör** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness-fabrik](../assets/features/24_harness_factory.svg) | **Harness-fabrik** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct-loop & middleware dubbla spår: där hooks bor

```mermaid
flowchart TB
    BA["before_agent (nodspår)"] --> BM["before_model (nodspår)"]
    BM --> WM["wrap_model_call (wrapper-spår, utsida→insida)"]
    WM --> MO["modell-anrop"]
    MO --> AM["after_model (nodspår, omvänd)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → Tool Node dispatch"]
    WT --> BM
    AM -->|"inga tool_calls"| GO["Goal-granskning"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (nodspår)"]
```

- **Nodspår** (before/after agent·model): explicita graf-steg, synliga i strömmen och
  persisterade; lämpliga för omskrivningar av tillstånd / historik (t.ex.
  `Summarization`, ifyllnad av bakgrunds-shell-resultat).
- **Wrapper-spår** (wrap model/tool): inga extra graf-noder; lindar in enskilda
  anrop; lämpliga för retry / fallback / redigering / interception av godkännande.
- Ren wrapper-middleware kostar **noll** graf-knutar; nodspårsnoder kompileras vid
  behov (endast åsidosatta hooks).

## Snabbstart

Offline, utan nycklar (CI / lokal verifiering med `FakeChatModel`-replay):

```bash
uv sync && uv run python examples/quickstart.py
```

Riktiga modeller (referenser ges explicit; miljövariabler läses aldrig):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Väder i Peking?"}]}))
```

Fler körbara exempel: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(offline-tur genom PII / todo / verktygssök / HITL / sammanfattning / gränser) och 24
funktionsdemor under [`examples/features/`](../../examples/features).

## Hur låg är instegskostnaden

- **Installation**: Python ≥ 3.11; basberoenden endast `freegraph` / `pydantic` /
  `httpx` / `anyio` (noll leverantörs-SDK, noll LangChain-beroende). PyPI har för
  närvarande platshållaren `0.0.1`; capability-versionen kom som `0.1.1` (0.1.0 yankad).
- **Väg**: läs ett exempel (10 rader) → byt till riktig modell → koppla middleware
  vid behov; möjligt utan att läsa källkoden (README + `COMPAT.md` + exempel är hela
  ytan).
- **Vänligt mot AI-assisterad programmering**: namngivning i linje med LangChain v1,
  en enda ingångspunkt `create_agent`, självförklarande fel; differensteater ankar
  överlappande beteende, så AI-genererad LangChain-stilkod fungerar oftast direkt.

## Röda linjer (CI-garanterade)

- Beroendestängningen innehåller inget `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (stängnings-scan + isolerad venv-import-gate);
- ingen miljövariabel-läsning, ingen aktiv egress, ingen inbyggd telemetri; farliga
  capabilities kräver explicit auktorisation (noll-egress socket-gate + källkodspolicy-
  scan);
- inga externa (LangChain-familj) meddelande-/verktygsobjekt förs; konvertera först;
- oberoende implementering: inga LangChain-familj-varumärken / logotyper / officiell
  text.

## Användardokumentation (docs/)

Full ingång: **[`docs/index.md`](../en/index.md)** (Overview + full innehållsförteckning).
Välj din väg:

| Du är… | Väg |
|---|---|
| hör talas om freechain för första gången | [Quickstart](../en/quickstart.md) (5 minuter offline + riktig modell) |
| utvärderar adoptionsvärdet | [Filosofi](../en/philosophy.md) → funktionstabellen ovan → [COMPAT.md](../../COMPAT.md) |
| skriver kod och söker capabilities | kapitel concepts / harness / provider (länkar i tabellen); offline-demo per funktion: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migrerar från LangChain | [migreringsguide](../en/migration.md) |
| skriver tester / felsöker | [tester & offline-acceptans](../en/testing.md) |

### Övriga repository-dokument

| Fil | Innehåll |
|---|---|
| [`docs/readme/`](.) | översatta READMEs (inklusive denna fil) |
| [`AGENTS.md`](../../AGENTS.md) | konstitutionell utvecklingsguide (100 bekräftade beslut) |
| [`COMPAT.md`](../../COMPAT.md) | LangChain-konceptmatrix (SAME / STRICTER / DIFF / DEFERRED) + differens-baseline |
| [`CHANGELOG.md`](../../CHANGELOG.md) | versionhistorik |
| [`RELEASING.md`](../../RELEASING.md) | release-runbook (Release → PyPI auto-publicering) |
| [`harness/weekly/`](../../harness/weekly) | veckovisa rapportsammanfattningar |
| [`examples/`](../../examples) | körbara exempel (offline) |

## Roadmap

- **M1 ✅**: minimal ReAct-stam som vertikal skiva;
- **M2 ✅**: provider-lager & strukturerat utdata (inkl. live smoke);
- **M3 ✅**: middleware- & harness-svit + verklig miljö-E2E;
- **M4 (pågående)**: kompatibilitet, dokumentation & release-förberedelse — frysning
  av det offentliga kontraktet (godkänt), CHANGELOG, release 0.1.1 (0.1.0 yankad) & gate-granskning.

**Historisk not (Q94)**: PyPI `0.0.1` är en **namnreserverings-placeholder**
(`import freechain` returnerar endast versionsnumret). Capability finns redan;
placeholder bevaras som post och main branch ovan är sanningskällan.

License: MIT

![freechain star history](../assets/star-history.svg)
