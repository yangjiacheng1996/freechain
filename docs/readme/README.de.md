# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Keine Konten · keine License-Keys · keine aktive Egress · keine LangChain-Abhängigkeit**
> — Ein Agenten-Framework auf dem freegraph-Graph-Runtime: Agenten, die Werkzeuge
> nutzen, für Freigaben pausierbar und persistent & replaybar, in wenigen Dutzend
> Zeilen Python.

![freechain badges](../assets/badges.svg)

**Deutsch** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Status**: M1–M4 und die englische Doku-Runde abgeschlossen; erste Capability-Version **0.1.1** veröffentlicht (ersetzt die yankte 0.1.0).

> **Hinweis zur unabhängigen Implementierung**: freechain ist eine **vollständig
> unabhängige Implementierung**, kein Produkt von LangChain Inc., und steht in keiner
> Verbindung mit LangChain Inc. Namen wie LangChain / LangSmith / LangGraph erscheinen
> nur als beschreibende Vergleiche (APIs mit gleichen Namen erleichtern die Migration);
> die Symbol-für-Symbol-Matrix liegt in [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Dein Code / AI-Agent"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain Framework-Schicht"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["Modell-Knoten"] -->|"tool_calls"| T["Tool Node führt Werkzeuge aus"]
            T -->|"ToolMessage-Rückfillung"| M
            M -->|"keine tool_calls"| G["Goal-Review (Idle-Grenze)"]
            G -->|"continue"| M
        end
        MW["Middleware-Dual-Track<br/>before/after agent·model (Node-Track)<br/>wrap model/tool (Wrapper-Track)"] -.cross-cutting.-> LOOP
    end
    LOOP --> FG["freegraph Runtime<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-kompatibel · kein Vendor-SDK"]
```

## Was kannst du damit bauen

| Du willst bauen… | freechain gibt dir… |
|---|---|
| Coding-/Ops-Agent (Werkzeuge, Shell, Datei-Lesen/-Schreiben) | `create_agent` + offenes `Tool`-Vertrag + Shell-/Filesystem-/Skills-Middleware |
| Support-/Assistent-Agent (Freigaben für heikle Aktionen, PII-Redaktion, Zusammenfassung, satzübergreifender Speicher) | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` Middleware |
| Multi-Schritt-Automatisierung / RPA (Retries, Fallback, Aufruf-Limits, Interrupt & Resume) | `Retry` / `Fallback` / `CallLimit` Middleware + freegraph interrupt / checkpoint |
| Agent mit riesigem Werkzeuge-Katalog (zu viele für den Kontext) | `ToolSearch` (BM25 Lazy Loading) / `LLMToolSelector` (LLM wählt) |
| Multi-Agenten-Kollaboration (Hauptagent delegiert an Subagenten) | `SubAgentMiddleware` (isolierte Subagenten + native async-Pfade) |
| Migration von LangChain | kernkompatible API mit gleichen Namen + [`COMPAT.md`](../../COMPAT.md) + 39 Differenz-Szenarien |

## In 30 Sekunden verstehen: ein Diagramm

Das Diagramm oben ist die gesamte Architektur: **du siehst nur `create_agent`**;
Modell und Werkzeuge alternieren im ReAct-Loop; das Goal-Plugin reviewed an der
Idle-Grenze, ob das Ziel wirklich erreicht ist; Middleware schneidet über sechs
Hook-Typen quer; darunter liefert freegraph Zustand / Routing / Persistenz /
Interrupt / Streaming; rechts der Vendor-SDK-freie OpenAI-kompatible Provider.

## Funktionen auf einen Blick (Funktion – Demo – Doku, eins zu eins)

> Jede Funktion hat drei Türen: eine **Illustration** (sehen), ein **Offline-Demo-
> Skript** (ausführen), ein **Doku-Kapitel** (verstehen). Alles auf einmal:
> `uv run python examples/features/run_all.py` (24/24 offline, ohne Keys, ohne
> Netzwerk). Illustrationen erzeugt der Abhängigkeits-freie Generator
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Die Doku-
> Kapitel sind derzeit auf Chinesisch; eine englische Doku ist geplant.

| Illustration | Funktion | Demo | Doku |
|---|---|---|---|
| ![Nachrichten & Reducer](../assets/features/01_messages.svg) | **Nachrichten & Reducer** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Werkzeug-System](../assets/features/02_tools.svg) | **Werkzeug-System** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Modell-Vertrag](../assets/features/03_models.svg) | **Modell-Vertrag** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Strukturierte Ausgabe](../assets/features/04_structured_output.svg) | **Strukturierte Ausgabe** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent & ReAct-Loop](../assets/features/06_agents.svg) | **Agent & ReAct-Loop** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Goal-Review](../assets/features/07_goal.svg) | **Pflicht-Goal-Review** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware-Dual-Track](../assets/features/08_middleware.svg) | **Middleware-Dual-Track** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistenz / Interrupt / Store](../assets/features/09_persistence.svg) | **Persistenz / Interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & Fallback](../assets/features/10_retry_fallback.svg) | **Retry & Fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [Harness-Index](../en/harness/index.md) |
| ![Aufruf-Limits](../assets/features/11_call_limits.svg) | **Aufruf-Limits** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [Harness-Index](../en/harness/index.md) |
| ![Zusammenfassung & Kontext-Editing](../assets/features/12_context.svg) | **Zusammenfassung & Kontext-Editing** | [`12_context.py`](../../examples/features/12_context.py) | [Harness-Index](../en/harness/index.md) |
| ![HITL-Freigabe](../assets/features/13_hitl.svg) | **HITL-Freigabe** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII-Redaktion](../assets/features/14_pii.svg) | **PII-Redaktion** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo-Planung](../assets/features/15_todo.svg) | **Todo-Planung** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Werkzeugsuche & -auswahl](../assets/features/16_tool_search.svg) | **Werkzeugsuche & -auswahl** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Subagenten](../assets/features/17_subagent.svg) | **Subagenten** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Dateisystem & Suche](../assets/features/19_filesystem.svg) | **Dateisystem & Suche** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Langzeit-Gedächtnis](../assets/features/20_memory.svg) | **Langzeit-Gedächtnis** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell-Befehle](../assets/features/21_shell.svg) | **Shell-Befehle** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP-Adapter](../assets/features/22_mcp.svg) | **MCP-Adapter** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI-kompatibler Provider](../assets/features/23_providers.svg) | **OpenAI-kompatibler Provider** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness-Factory](../assets/features/24_harness_factory.svg) | **Harness-Factory** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct-Loop & Middleware-Dual-Track: wo die Hooks liegen

```mermaid
flowchart TB
    BA["before_agent (Node-Track)"] --> BM["before_model (Node-Track)"]
    BM --> WM["wrap_model_call (Wrapper-Track, außen→innen)"]
    WM --> MO["Modell-Aufruf"]
    MO --> AM["after_model (Node-Track, rückwärts)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → Tool Node Dispatch"]
    WT --> BM
    AM -->|"keine tool_calls"| GO["Goal-Review"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (Node-Track)"]
```

- **Node-Track** (before/after agent·model): explizite Graph-Schritte, im Stream
  sichtbar und persistiert; gut für Zustands-/Historien-Rewrites (z. B.
  `Summarization`, Backfill von Hintergrund-Shell-Ergebnissen).
- **Wrapper-Track** (wrap model/tool): keine zusätzlichen Graph-Knoten; verschachtelt
  einzelne Aufrufe; gut für Retry / Fallback / Redaktion / Freigabe-Interception.
- Reine Wrapper-Middleware kosten **keine** Graph-Knoten; Node-Track-Knoten werden
  bei Bedarf kompiliert (nur überschriebene Hooks).

## Schnellstart

Offline, ohne Keys (CI / lokale Verifikation mit `FakeChatModel`-Replay):

```bash
uv sync && uv run python examples/quickstart.py
```

Echtes Modell (Zugangsdaten explizit übergeben; Umgebungsvariablen werden nie
gelesen):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Wetter in Peking?"}]}))
```

Weitere lauffähige Beispiele: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(Offline-Tour durch PII / Todo / Werkzeugsuche / HITL / Zusammenfassung / Limits) und
24 Funktions-Demos unter [`examples/features/`](../../examples/features).

## Wie gering sind die Einstiegskosten

- **Installation**: Python ≥ 3.11; Basis-Abhängigkeiten nur `freegraph` / `pydantic` /
  `httpx` / `anyio` (kein Vendor-SDK, keine LangChain-Abhängigkeit). PyPI führt
  derzeit den Platzhalter `0.0.1`; die Capability-Version erschien als `0.1.1` (0.1.0 yankt).
- **Pfad**: ein Beispiel (10 Zeilen) lesen → echtes Modell einsetzen → bei Bedarf
  Middleware anhängen; ohne Quellcode-Lesecompletion möglich (README + `COMPAT.md` +
  Beispiele sind die gesamte Oberfläche).
- **KI-assistiertes Programmieren freundlich**: Namensgebung an LangChain v1
  angelehnt, ein einziger Einstiegspunkt `create_agent`, selbsterklärende Fehler;
  Differenztests verankern das überlappende Verhalten, daher funktionieren
  KI-generierter LangChain-Stil-Code meist direkt.

## Red Lines (CI- Gate-gesichert)

- Abhängigkeits-Closure enthält kein `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (Closure-Scan + isoliertes venv-Import-Gate);
- keine Umgebungsvariablen-Lesung, keine aktive Egress, keine eingebaute Telemetrie;
  gefährliche Fähigkeiten erfordern explizite Autorisierung (Zero-Egress-Socket-Gate
  + Quellcode-Policy-Scan);
- keine externen (LangChain-Familien-) Nachrichten-/Werkzeug-Objekte; zuerst in
  freechain-Typen konvertieren;
- unabhängige Implementierung: keine LangChain-Familien-Marke / Logo / Copy.

## Benutzer-Dokumentation (docs/)

Vollständiger Einstieg: **[`docs/index.md`](../en/index.md)** (Overview + komplettes
Inhaltsverzeichnis). Wähle deinen Pfad:

| Du bist… | Pfad |
|---|---|
| Hörst zum ersten Mal von freechain | [Quickstart](../en/quickstart.md) (5-Minuten-Offline- + echtes Modell-Lauf) |
| Bewertest die adoption | [Philosophie](../en/philosophy.md) → Funktionstabelle oben → [COMPAT.md](../../COMPAT.md) |
| Schreibst Code und suchst Fähigkeiten | Konzepte / Harness / Provider-Kapitel (Links in der Tabelle oben); je Funktion ein Offline-Demo: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| Migrirst von LangChain | [Migrations-Leitfaden](../en/migration.md) |
| Schreibst Tests / debuggst | [Tests & Offline-Abnahme](../en/testing.md) |

### Weitere Repository-Dokumente

| Datei | Inhalt |
|---|---|
| [`docs/readme/`](.) | übersetzte READMEs (inkl. dieser Datei) |
| [`AGENTS.md`](../../AGENTS.md) | verfassungsnaher Entwicklungsguide (100 bestätigte Entscheidungen) |
| [`COMPAT.md`](../../COMPAT.md) | LangChain-Konzeptmatrix (SAME / STRICTER / DIFF / DEFERRED) + Differenz-Baseline |
| [`CHANGELOG.md`](../../CHANGELOG.md) | Versionshistorie |
| [`RELEASING.md`](../../RELEASING.md) | Release-Runbook (Release → PyPI Auto-Publish) |
| [`harness/weekly/`](../../harness/weekly) | wöchentliche Fortschrittsberichte |
| [`examples/`](../../examples) | lauffähige Beispiele (offline) |

## Roadmap

- **M1 ✅**: minimaler ReAct-Trunk als Vertikalscheibe;
- **M2 ✅**: Provider-Schicht & strukturierte Ausgabe (inkl. Live-Smoke-Tests);
- **M3 ✅**: Middleware- & Harness-Suite + Realumgebungs-E2E;
- **M4 (laufend)**: Kompatibilität, Doku & Release-Vorbereitung – Freeze des
  öffentlichen Vertrags (genehmigt), CHANGELOG, Release 0.1.1 (0.1.0 yankt) & Gate-Review.

**Historischer Hinweis (Q94)**: PyPI `0.0.1` ist ein **Namensreservierungs-
Platzhalter** (`import freechain` gibt nur die Versionsnummer zurück). Die
Capability existiert inzwischen; der Platzhalter bleibt als Record erhalten, die
wahrheitsgemäße Quelle ist der Main-Branch oben.

License: MIT

![freechain star history](../assets/star-history.svg)
