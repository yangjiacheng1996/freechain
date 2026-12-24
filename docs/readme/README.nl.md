# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Nul accounts · nul license keys · nul actieve egress · nul LangChain-afhankelijkheid**
> — Een agent-framework bovenop de freegraph graph-runtime: schrijf agents die
> gereedschap gebruiken, voor goedkeuring kunnen pauzeren, persistent en replaybaar
> zijn, in een paar dozijn regels Python.

![freechain badges](../assets/badges.svg)

**Nederlands** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Status**: M1–M4 en de Engelse docs-ronde afgerond; eerste capability-versie **0.1.1** uitgebracht (vervangt de ge-yankte 0.1.0).

> **Verklaring van onafhankelijke implementatie**: freechain is een **volledig
> onafhankelijke implementatie**, geen product van LangChain Inc. en zonder enige
> band ermee. Namen als LangChain / LangSmith / LangGraph verschijnen alleen als
> beschrijvende vergelijking (dezelfde API-namen vergemakkelijken migratie); de
> symbool-voor-symbool-matrix staat in [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Jouw code / AI-agent"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain framework-laag"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["modelknooppunt"] -->|"tool_calls"| T["Tool Node voert gereedschap uit"]
            T -->|"ToolMessage terugvulling"| M
            M -->|"geen tool_calls"| G["Goal-review (idle-grens)"]
            G -->|"continue"| M
        end
        MW["Middleware dubbel spoor<br/>before/after agent·model (knooppunt-spoor)<br/>wrap model/tool (wrapper-spoor)"] -.dwars.-> LOOP
    end
    LOOP --> FG["freegraph runtime<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-compatibel · nul vendor-SDK"]
```

## Wat kun je ermee bouwen

| Je wilt bouwen… | freechain geeft je… |
|---|---|
| coding / ops-agent (gereedschap, shell, bestanden lezen/schrijven) | `create_agent` + open `Tool`-contract + Shell / Filesystem / Skills middleware |
| support / interne assistent (goedkeuring voor gevoelige acties, PII-redactie, samenvattingen, geheugen tussen sessies) | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` middleware |
| multi-stap automatisering / RPA (nieuwe pogingen, fallback, oproep-limieten, onderbreken & hervatten) | `Retry` / `Fallback` / `CallLimit` middleware + freegraph interrupt / checkpoint |
| agent met enorm gereedschapskatalogus | `ToolSearch` (BM25 lazy loading) / `LLMToolSelector` (LLM kiest) |
| multi-agent samenwerking (delegeren aan sub-agents) | `SubAgentMiddleware` (geïsoleerde sub-agents + native async-pad) |
| migreren van LangChain | kern-API met dezelfde namen + [`COMPAT.md`](../../COMPAT.md) + 39 differentiescenario's |

## Over 30 seconden: één diagram

Het diagram hierboven is de hele architectuur: **je ziet alleen `create_agent`**;
model en gereedschap wisselen af in de ReAct-lus; de Goal-plugin beoordeelt op de
idle-grens of het doel werkelijk is behaald; middleware snijdt dwars door via zes
hook-typen; daaronder levert freegraph staat / routing / persistentie / interrupt /
streaming; rechts de OpenAI-compatibele provider zonder vendor-SDK.

## Functieoverzicht (functie – demo – doc, één op één)

> Elke functie heeft drie deuren: een **illustratie** (zien), een **offline demo-
> script** (uitvoeren) en een **doc-hoofdstuk** (begrijpen). Alles draaien:
> `uv run python examples/features/run_all.py` (24/24 offline, zonder keys, zonder
> netwerk). Illustraties worden gegenereerd door de afhankelijkheidsvrije generator
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). De doc-
> hoofdstukken zijn nu in het Chinees; een Engelse ronde is gepland.

| Illustratie | Functie | Demo | Doc |
|---|---|---|---|
| ![Berichten & reducers](../assets/features/01_messages.svg) | **Berichten & reducers** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Gereedschapssysteem](../assets/features/02_tools.svg) | **Gereedschapssysteem** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Modelcontract](../assets/features/03_models.svg) | **Modelcontract** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Gestructureerde output](../assets/features/04_structured_output.svg) | **Gestructureerde output** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent & ReAct-lus](../assets/features/06_agents.svg) | **Agent & ReAct-lus** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Verplichte Goal-review](../assets/features/07_goal.svg) | **Verplichte Goal-review** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware dubbel spoor](../assets/features/08_middleware.svg) | **Middleware dubbel spoor** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistentie / interrupt / Store](../assets/features/09_persistence.svg) | **Persistentie / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & fallback](../assets/features/10_retry_fallback.svg) | **Retry & fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness-index](../en/harness/index.md) |
| ![Oproep-limieten](../assets/features/11_call_limits.svg) | **Oproep-limieten** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness-index](../en/harness/index.md) |
| ![Samenvatting & context-editing](../assets/features/12_context.svg) | **Samenvatting & context-editing** | [`12_context.py`](../../examples/features/12_context.py) | [harness-index](../en/harness/index.md) |
| ![HITL-goedkeuring](../assets/features/13_hitl.svg) | **HITL-goedkeuring** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII-redactie](../assets/features/14_pii.svg) | **PII-redactie** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo-planning](../assets/features/15_todo.svg) | **Todo-planning** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Gereedschap zoeken & kiezen](../assets/features/16_tool_search.svg) | **Gereedschap zoeken & kiezen** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Sub-agents](../assets/features/17_subagent.svg) | **Sub-agents** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Bestandssysteem & zoeken](../assets/features/19_filesystem.svg) | **Bestandssysteem & zoeken** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Langdurig geheugen](../assets/features/20_memory.svg) | **Langdurig geheugen** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell-opdrachten](../assets/features/21_shell.svg) | **Shell-opdrachten** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP-adapter](../assets/features/22_mcp.svg) | **MCP-adapter** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI-compatibele provider](../assets/features/23_providers.svg) | **OpenAI-compatibele provider** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness-fabriek](../assets/features/24_harness_factory.svg) | **Harness-fabriek** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct-lus & middleware dubbel spoor: waar de hooks wonen

```mermaid
flowchart TB
    BA["before_agent (knooppunt-spoor)"] --> BM["before_model (knooppunt-spoor)"]
    BM --> WM["wrap_model_call (wrapper-spoor, buiten→naar binnen)"]
    WM --> MO["model-aanroep"]
    MO --> AM["after_model (knooppunt-spoor, omgekeerd)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → Tool Node dispatch"]
    WT --> BM
    AM -->|"geen tool_calls"| GO["Goal-review"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (knooppunt-spoor)"]
```

- **Knooppunt-spoor** (before/after agent·model): expliciete graf-stappen, zichtbaar
  in de stream en persistent; geschikt voor status-/historie-herschrijvingen (zoals
  `Summarization`, terugvullen van achtergrond-shell-resultaten).
- **Wrapper-spoor** (wrap model/tool): geen extra graf-knooppunten; wikkel losse
  aanroepen; geschikt voor retry / fallback / redactie / goedkeurings-interceptie.
- Pure wrapper-middleware kost **nul** graf-knooppunten; knooppunt-spoor-knooppunten
  compileren op verzoek (alleen overschreven hooks).

## Snelstart

Offline, zonder keys (CI / lokale verificatie met `FakeChatModel`-replay):

```bash
uv sync && uv run python examples/quickstart.py
```

Echt model (referenties expliciet doorgegeven; omgevingsvariabelen worden nooit
gelezen):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Weer in Peking?"}]}))
```

Meer uitvoerbare voorbeelden: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(offlinetour door PII / todo / gereedschap zoeken / HITL / samenvatting / limieten) en
24 functiedemo's onder [`examples/features/`](../../examples/features).

## Hoe laag is de instapkosten

- **Installatie**: Python ≥ 3.11; basisafhankelijkheden alleen `freegraph` /
  `pydantic` / `httpx` / `anyio` (nul vendor-SDK, nul LangChain-afhankelijkheid).
  PyPI herbergt momenteel de placeholder `0.0.1`; de capability-versie volgt als
  `0.1.1` (de 0.1.0 is ge-yankt).
- **Pad**: één voorbeeld lezen (10 regels) → overschakelen naar een echt model → bij
  behoefte middleware koppelen; mogelijk zonder broncode te lezen (README +
  `COMPAT.md` + voorbeelden zijn het hele oppervlak).
- **Vriendelijk voor AI-ondersteund programmeren**: naamgeving afgestemd op LangChain
  v1, één toegangspunt `create_agent`, zelfverklarende fouten; differentie-tests
  ankeren overlappend gedrag, dus AI-gegenereerde LangChain-stijlcode werkt meestal
  direct.

## Rode lijnen (CI-gegarandeerd)

- Dependencies-sluiting bevat geen `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (sluitings-scan + geïsoleerde venv-import-gate);
- geen omgevingsvariabelen-lezing, geen actieve egress, geen ingebouwde telemetrie;
  gevaarlijke capaciteiten vereisen expliciete autorisatie (nul-egress socket-gate +
  broncode-policy-scan);
- geen externe (LangChain-familie) bericht-/gereedschapsobjecten; eerst converteren;
- onafhankelijke implementatie: geen LangChain-familie-handelsmerk / logo / copy.

## Gebruikersdocumentatie (docs/)

Volledige ingang: **[`docs/index.md`](../en/index.md)** (Overview + volledige
inhoudsopgave). Kies je pad:

| Je bent… | Pad |
|---|---|
| hoort voor het eerst van freechain | [Quickstart](../en/quickstart.md) (5 minuten offline + echt model) |
| evalueert adoptie | [Filosofie](../en/philosophy.md) → functietabel hierboven → [COMPAT.md](../../COMPAT.md) |
| schrijft code en zoekt capaciteiten | concepts / harness / provider-hoofdstukken (links in de tabel); offline demo per functie: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migreert van LangChain | [migratiegids](../en/migration.md) |
| schrijft tests / debugt | [tests & offline-acceptatie](../en/testing.md) |

### Andere repository-documenten

| Bestand | Inhoud |
|---|---|
| [`docs/readme/`](.) | vertaalde README's (inclusief dit bestand) |
| [`AGENTS.md`](../../AGENTS.md) | constitutionele ontwikkelgids (100 bevestigde beslissingen) |
| [`COMPAT.md`](../../COMPAT.md) | LangChain-conceptmatrix (SAME / STRICTER / DIFF / DEFERRED) + differentie-baseline |
| [`CHANGELOG.md`](../../CHANGELOG.md) | versiegeschiedenis |
| [`RELEASING.md`](../../RELEASING.md) | release-runbook (Release → PyPI auto-publicatie) |
| [`harness/weekly/`](../../harness/weekly) | wekelijkse voortgangsrapporten |
| [`examples/`](../../examples) | uitvoerbare voorbeelden (offline) |

## Roadmap

- **M1 ✅**: minimale ReAct-kerstam als verticale snee;
- **M2 ✅**: provider-laag & gestructureerde output (incl. live smoke);
- **M3 ✅**: middleware- & harness-suite + real-world E2E;
- **M4 (lopend)**: compatibiliteit, docs & release-voorbereiding — bevriezing van het
  openbare contract (goedgekeurd), CHANGELOG, release 0.1.1 (0.1.0 ge-yankt) & gate-review.

**Historische noot (Q94)**: PyPI `0.0.1` is een **naamreserverings-placeholder**
(`import freechain` geeft alleen het versienummer terug). De capaciteit bestaat
intussen; de placeholder blijft als record staan en de main branch hierboven is de
bron van waarheid.

License: MIT

![freechain star history](../assets/star-history.svg)
