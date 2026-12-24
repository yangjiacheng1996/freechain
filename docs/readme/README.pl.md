# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Zero kont · zero license keys · zero aktywnego ruchu na zewnątrz · zero zależności
> od LangChain** — framework agentów nad grafowym runtime freegraph: pisz agentów,
> którzy używają narzędzi, mogą być wstrzymywani do akceptacji oraz utrwalani i
> odtwarzani, w kilka dziesiątek linii Pythona.

![freechain badges](../assets/badges.svg)

**Polski** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Status**: M1–M4 i runda dokumentacji angielskiej zakończone; pierwsza wersja możliwości **0.1.1** wydana (zastępuje wycofaną 0.1.0).

> **Załącznik o niezależnej implementacji**: freechain to **w pełni niezależna
> implementacja**, nie produkt LangChain Inc. i bez powiązań z nią. Nazwy LangChain /
> LangSmith / LangGraph występują wyłącznie jako porównanie opisowe (te same nazwy
> API ułatwiają migrację); macierz symbol-po-symbolie znajduje się w
> [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Twój kod / agent AI"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["warstwa frameworka freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["węzeł modelu"] -->|"tool_calls"| T["Tool Node wykonuje narzędzia"]
            T -->|"ToolMessage zwrotny"| M
            M -->|"bez tool_calls"| G["przegląd Goal (granica idle)"]
            G -->|"continue"| M
        end
        MW["Middleware podwójnego toru<br/>before/after agent·model (tor węzłów)<br/>wrap model/tool (tor obwieszek)"] -.poprzeczny.-> LOOP
    end
    LOOP --> FG["runtime freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>zgodny z OpenAI · zero SDK dostawcy"]
```

## Co możesz zbudować

| Chcesz zbudować… | freechain daje… |
|---|---|
| agent kodowania / operacyjny (narzędzia, shell, odczyt/zapis plików) | `create_agent` + otwarta umowa `Tool` + middleware Shell / Filesystem / Skills |
| agent wsparcia / asystent wewnętrzny (akceptacja wrażliwych operacji, maskowanie PII, podsumowania, pamięć między sesjami) | middleware `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| automatyzacja wielokrokowa / RPA (ponowienia, fallback, limity wywołań, przerwanie i wznowienie) | middleware `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint freegraph |
| agent z ogromnym katalogiem narzędzi | `ToolSearch` (BM25, leniwe ładowanie) / `LLMToolSelector` (wybór LLM) |
| współpraca multi-agent (delegowanie do subagentów) | `SubAgentMiddleware` (izolowane subagenty + natywna ścieżka async) |
| migracja z LangChain | rdzeń API o tych samych nazwach + [`COMPAT.md`](../../COMPAT.md) + 39 scenariuszy rozbieżności |

## W 30 sekund: jeden schemat

Schemat powyżej to cała architektura: **widzysz wyłącznie `create_agent`**; model i
narzędzia naprzemiennie w pętli ReAct; wtyczka Goal na granicy idle sprawdza, czy cel
naprawdę został osiągnięty; middleware przecina system sześcioma typami hooks; niżej
freegraph dostarcza stan / routing / trwałość / przerywanie / streaming; po prawej
provider zgodny z OpenAI bez SDK dostawcy.

## Przegląd funkcji (funkcja – demo – dokumentacja, jeden do jednego)

> Każda funkcja ma trzy drzwi: **ilustrację** (zobaczyć), **offline skrypt demo**
> (uruchomić), **rozdział dokumentacji** (zrozumieć). Uruchom wszystko:
> `uv run python examples/features/run_all.py` (24/24 offline, bez kluczy, bez sieci).
> Ilustracje generuje generator bez zależności
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Rozdziały
> dokumentacji są obecnie po chińsku; wersja angielska jest planowana.

| Ilustracja | Funkcja | Demo | Dokumentacja |
|---|---|---|---|
| ![Wiadomości i reduktory](../assets/features/01_messages.svg) | **Wiadomości i reduktory** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![System narzędzi](../assets/features/02_tools.svg) | **System narzędzi** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Umowa modelu](../assets/features/03_models.svg) | **Umowa modelu** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Ustrukturyzowane wyjście](../assets/features/04_structured_output.svg) | **Ustrukturyzowane wyjście** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent i pętla ReAct](../assets/features/06_agents.svg) | **Agent i pętla ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Obowiązkowy przegląd Goal](../assets/features/07_goal.svg) | **Obowiązkowy przegląd Goal** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Podwójny tor middleware](../assets/features/08_middleware.svg) | **Podwójny tor middleware** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Trwałość / interrupt / Store](../assets/features/09_persistence.svg) | **Trwałość / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Ponowienia i fallback](../assets/features/10_retry_fallback.svg) | **Ponowienia i fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [index harness](../en/harness/index.md) |
| ![Limity wywołań](../assets/features/11_call_limits.svg) | **Limity wywołań** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [index harness](../en/harness/index.md) |
| ![Podsumowania i edycja kontekstu](../assets/features/12_context.svg) | **Podsumowania i edycja kontekstu** | [`12_context.py`](../../examples/features/12_context.py) | [index harness](../en/harness/index.md) |
| ![Akceptacja HITL](../assets/features/13_hitl.svg) | **Akceptacja HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![Maskowanie PII](../assets/features/14_pii.svg) | **Maskowanie PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Planowanie Todo](../assets/features/15_todo.svg) | **Planowanie Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Wyszukiwanie i wybór narzędzi](../assets/features/16_tool_search.svg) | **Wyszukiwanie i wybór narzędzi** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Subagenci](../assets/features/17_subagent.svg) | **Subagenci** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![System plików i wyszukiwanie](../assets/features/19_filesystem.svg) | **System plików i wyszukiwanie** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Pamięć długoterminowa](../assets/features/20_memory.svg) | **Pamięć długoterminowa** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Polecenia Shell](../assets/features/21_shell.svg) | **Polecenia Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![Adapter MCP](../assets/features/22_mcp.svg) | **Adapter MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![Provider zgodny z OpenAI](../assets/features/23_providers.svg) | **Provider zgodny z OpenAI** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Fabryka harness](../assets/features/24_harness_factory.svg) | **Fabryka harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## Pętla ReAct i podwójny tor middleware: gdzie żyją hooki

```mermaid
flowchart TB
    BA["before_agent (tor węzłów)"] --> BM["before_model (tor węzłów)"]
    BM --> WM["wrap_model_call (tor obwieszek, zewnątrz→wnętrze)"]
    WM --> MO["wywołanie modelu"]
    MO --> AM["after_model (tor węzłów, odwrotnie)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → dyspozyt Tool Node"]
    WT --> BM
    AM -->|"bez tool_calls"| GO["przegląd Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (tor węzłów)"]
```

- **Tor węzłów** (before/after agent·model): jawne kroki grafu, widoczne w streamie i
  utrwalone; odpowiedni do przepisywania stanu / historii (np. `Summarization`,
  wstawianie wyników tłowych poleceń shell).
- **Tor obwieszek** (wrap model/tool): bez dodatkowych węzłów grafu; zawija pojedyncze
  wywołania; odpowiedni do ponowień / fallback / maskowania / przechwytywania
  akceptacji.
- Middleware wyłącznie obwieszkowy kosztuje **zero** węzłów grafu; węzły toru węzłów
  kompilują się na żądanie (tylko przesłonięte hooki).

## Szybki start

Offline, bez kluczy (CI / lokalna weryfikacja z replayem `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

Prawdziwy model (dane dostępowe przekazywane jawnie; zmienne środowiskowe
nie są nigdy odczytywane):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Pogoda w Pekinie?"}]}))
```

Więcej uruchamialnych przykładów: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(offline tour po PII / todo / wyszukiwaniu narzędzi / HITL / podsumowaniach / limitach)
oraz 24 demo funkcji w [`examples/features/`](../../examples/features).

## Jak niski jest koszt wejścia

- **Instalacja**: Python ≥ 3.11; zależności bazowe wyłącznie `freegraph` / `pydantic`
  / `httpx` / `anyio` (zero SDK dostawcy, zero zależności od LangChain). PyPI
  przechowuje obecnie placeholder `0.0.1`; wersja możliwości wyszła jako `0.1.1` (0.1.0 wycofana).
- **Ścieżka**: przeczytać jeden przykład (10 linii) → podmienić na prawdziwy model →
  dołączyć middleware w razie potrzeby; możliwe bez czytania kodu źródłowego (README +
  `COMPAT.md` + przykłady to cała powierzchnia).
- **Przyjazne dla programowania z AI**: nazewnictwo zgodne z LangChain v1, pojedynczy
  punkt wejścia `create_agent`, samoopisowe błędy; testy rozbieżności kotwiczają
  pokrywające się zachowanie, więc kod generowany przez AI w stylu LangChain zwykle
  działa od razu.

## Czerwone linie (strzeżone przez CI)

- Domknięcie zależności nie zawiera `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (skan domknięcia + gate importu w izolowanym venv);
- bez odczytu zmiennych środowiskowych, bez aktywnego ruchu na zewnątrz, bez wbudowanej
  telemetrii; niebezpieczne możliwości wymagają jawnej autoryzacji (socket-gate
  zerowego egress + skan polityki źródła);
- nie przenoszone są zewnętrzne obiekty wiadomości / narzędzi (rodzina LangChain);
  najpierw konwertować;
- niezależna implementacja: bez znaków towarowych / logo / oficjalnych tekstów
  LangChain.

## Dokumentacja użytkownika (docs/)

Pełne wejście: **[`docs/index.md`](../en/index.md)** (Overview + pełny spis treści).
Wybierz ścieżkę:

| Jesteś… | Ścieżka |
|---|---|
| słyszysz o freechain pierwszy raz | [Quickstart](../en/quickstart.md) (5 minut offline + prawdziwy model) |
| oceniasz adopcję | [Filozofia](../en/philosophy.md) → tabela funkcji powyżej → [COMPAT.md](../../COMPAT.md) |
| piszesz kod i szukasz możliwości | rozdziały concepts / harness / provider (linki w tabeli); offline demo każdej funkcji: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migrujesz z LangChain | [przewodnik migracji](../en/migration.md) |
| piszesz testy / debugujesz | [testy i offline odbiór](../en/testing.md) |

## Inne dokumenty repozytorium

| Plik | Zawartość |
|---|---|
| [`docs/readme/`](.) | przetłumaczone README (w tym ten plik) |
| [`AGENTS.md`](../../AGENTS.md) | konstytucyjny przewodnik tworzenia oprogramowania (100 potwierdzonych decyzji) |
| [`COMPAT.md`](../../COMPAT.md) | macierz konceptów LangChain (SAME / STRICTER / DIFF / DEFERRED) + linia bazowa rozbieżności |
| [`CHANGELOG.md`](../../CHANGELOG.md) | historia wersji |
| [`RELEASING.md`](../../RELEASING.md) | runbook publikacji (Release → auto-publication do PyPI) |
| [`harness/weekly/`](../../harness/weekly) | cotygodniowe raporty |
| [`examples/`](../../examples) | uruchamialne przykłady (offline) |

## Mapa drogowa

- **M1 ✅**: minimalny trzeń ReAct jako pionowy wycinek;
- **M2 ✅**: warstwa providerów i ustrukturyzowane wyjście (w tym live smoke);
- **M3 ✅**: zestaw middleware i harness + E2E w realnym środowisku;
- **M4 (w toku)**: kompatybilność, dokumentacja i przygotowanie publikacji — zamrożenie
  publicznego kontraktu (zatwierdzone), CHANGELOG, wydanie 0.1.1 (0.1.0 wycofana) i przegląd gate'ów.

**Nota historyczna (Q94)**: PyPI `0.0.1` to **placeholder rezerwacji nazwy**
(`import freechain` zwraca tylko numer wersji). Możliwość już istnieje; placeholder
zachowany jako zapis, a prawdą jest gałąź główna powyżej.

License: MIT

![freechain star history](../assets/star-history.svg)
