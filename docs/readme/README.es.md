# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Cero cuentas · cero license keys · cero egress activo · cero dependencia de LangChain**
> — Un framework de agentes sobre el runtime de grafos freegraph: escribe agentes que
> usan herramientas, pueden pausarse para aprobación y persistirse & reproducirse, en
> unas pocas docenas de líneas de Python.

![freechain badges](../assets/badges.svg)

**Español** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Estado**: M1–M4 y la ronda de docs en inglés completados; primera versión de capacidad **0.1.1** publicada (sustituye a la 0.1.0 yankeda).

> **Aviso de implementación independiente**: freechain es una **implementación
> completamente independiente**, sin afiliación ni respaldo de LangChain Inc. Los
> nombres LangChain / LangSmith / LangGraph aparecen solo como comparación
> descriptiva (APIs con los mismos nombres facilitan la migración); la matriz
> símbolo por símbolo está en [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Tu código / agente IA"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["capa de framework freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["nodo de modelo"] -->|"tool_calls"| T["Tool Node ejecuta herramientas"]
            T -->|"ToolMessage de relleno"| M
            M -->|"sin tool_calls"| G["revisión Goal (límite idle)"]
            G -->|"continue"| M
        end
        MW["Middleware de doble pista<br/>before/after agent·model (pista nodo)<br/>wrap model/tool (pista wrapper)"] -.transversal.-> LOOP
    end
    LOOP --> FG["runtime freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>compatible con OpenAI · cero SDK de vendor"]
```

## Qué puedes construir con esto

| Quieres construir… | freechain te da… |
|---|---|
| agente de código / ops (herramientas, shell, lectura/escritura de archivos) | `create_agent` + contrato `Tool` abierto + middleware Shell / Filesystem / Skills |
| agente de soporte / asistente interno (aprobación de operaciones sensibles, redacción PII, resúmenes, memoria entre sesiones) | middleware `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| automatización multi-paso / RPA (reintentos, fallback, límites de llamadas, interrupción y reanudación) | middleware `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint de freegraph |
| agente con un catálogo enorme de herramientas | `ToolSearch` (BM25 lazy loading) / `LLMToolSelector` (selección por LLM) |
| colaboración multi-agente (delegación a subagentes) | `SubAgentMiddleware` (subagentes aislados + ruta async nativa) |
| migrar desde LangChain | API núcleo con los mismos nombres + [`COMPAT.md`](../../COMPAT.md) + 39 escenarios de diferencia |

## En 30 segundos: un diagrama

El diagrama superior es toda la arquitectura: **solo enfrentas `create_agent`**;
modelo y herramientas alternan en el bucle ReAct; el plugin Goal revisa en el límite
idle si el objetivo realmente se cumplió; el middleware corta a través de seis tipos
de hooks; debajo, freegraph aporta estado / ruteo / persistencia / interrupción /
streaming; a la derecha, el provider OpenAI-compatible sin SDK de vendor.

## Vista de funciones (función – demo – doc, uno a uno)

> Cada función tiene tres puertas: una **ilustración** (ver), un **script de demo
> offline** (ejecutar) y un **capítulo de doc** (entender). Ejecuta todo con
> `uv run python examples/features/run_all.py` (24/24 offline, sin claves, sin red).
> Las ilustraciones las genera el generador sin dependencias
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Los capítulos
> de doc están actualmente en chino; se planea una pasada en inglés.

| Ilustración | Función | Demo | Doc |
|---|---|---|---|
| ![Mensajes & reducers](../assets/features/01_messages.svg) | **Mensajes & reducers** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Sistema de herramientas](../assets/features/02_tools.svg) | **Sistema de herramientas** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Contrato de modelo](../assets/features/03_models.svg) | **Contrato de modelo** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Salida estructurada](../assets/features/04_structured_output.svg) | **Salida estructurada** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agente & bucle ReAct](../assets/features/06_agents.svg) | **Agente & bucle ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Revisión Goal obligatoria](../assets/features/07_goal.svg) | **Revisión Goal obligatoria** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware doble pista](../assets/features/08_middleware.svg) | **Middleware doble pista** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistencia / interrupt / Store](../assets/features/09_persistence.svg) | **Persistencia / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & fallback](../assets/features/10_retry_fallback.svg) | **Retry & fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [índice harness](../en/harness/index.md) |
| ![Límites de llamadas](../assets/features/11_call_limits.svg) | **Límites de llamadas** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [índice harness](../en/harness/index.md) |
| ![Resumen & edición de contexto](../assets/features/12_context.svg) | **Resumen & edición de contexto** | [`12_context.py`](../../examples/features/12_context.py) | [índice harness](../en/harness/index.md) |
| ![Aprobación HITL](../assets/features/13_hitl.svg) | **Aprobación HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![Redacción PII](../assets/features/14_pii.svg) | **Redacción PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Planificación Todo](../assets/features/15_todo.svg) | **Planificación Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Búsqueda & selección de herramientas](../assets/features/16_tool_search.svg) | **Búsqueda & selección de herramientas** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Subagentes](../assets/features/17_subagent.svg) | **Subagentes** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Sistema de archivos & búsqueda](../assets/features/19_filesystem.svg) | **Sistema de archivos & búsqueda** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Memoria de largo plazo](../assets/features/20_memory.svg) | **Memoria de largo plazo** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Comandos Shell](../assets/features/21_shell.svg) | **Comandos Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![Adaptador MCP](../assets/features/22_mcp.svg) | **Adaptador MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![Provider OpenAI-compatible](../assets/features/23_providers.svg) | **Provider OpenAI-compatible** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Fábrica de harness](../assets/features/24_harness_factory.svg) | **Fábrica de harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## Bucle ReAct & doble pista de middleware: dónde viven los hooks

```mermaid
flowchart TB
    BA["before_agent (pista nodo)"] --> BM["before_model (pista nodo)"]
    BM --> WM["wrap_model_call (pista wrapper, exterior→interior)"]
    WM --> MO["llamada al modelo"]
    MO --> AM["after_model (pista nodo, orden inverso)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → dispatch Tool Node"]
    WT --> BM
    AM -->|"sin tool_calls"| GO["revisión Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (pista nodo)"]
```

- **Pista nodo** (before/after agent·model): pasos explícitos del grafo, observables
  en el stream y persistidos; adecuada para reescrituras de estado / historial (p.
  ej. `Summarization`, relleno de resultados de shell en segundo plano).
- **Pista wrapper** (wrap model/tool): sin nodos adicionales; envuelve llamadas
  unitarias; adecuada para retry / fallback / redacción / intercepción de aprobación.
- El middleware puramente wrapper cuesta **cero** nodos de grafo; los nodos de pista
  nodo se compilan bajo demanda (solo hooks sobrescritos).

## Inicio rápido

Offline, sin claves (CI / verificación local con replay `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

Modelo real (credenciales pasadas explícitamente; las variables de entorno nunca se
leen):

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
print(agent.invoke({"messages": [{"role": "user", "content": "¿Clima en Pekín?"}]}))
```

Más ejemplos ejecutables: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(tour offline de PII / todo / búsqueda de herramientas / HITL / resumen / límites) y
24 demos de funciones en [`examples/features/`](../../examples/features).

## Qué tan bajo es el costo de entrada

- **Instalación**: Python ≥ 3.11; dependencias base solo `freegraph` / `pydantic` /
  `httpx` / `anyio` (cero SDK de vendor, cero dependencia de LangChain). PyPI
  aloja actualmente el placeholder `0.0.1`; la versión de capacidad seguirá como
  `0.1.1` (la 0.1.0 fue yankeda).
- **Ruta**: leer un ejemplo (10 líneas) → cambiar a un modelo real → adjuntar
  middleware según se necesite; posible sin leer el código fuente (README +
  `COMPAT.md` + ejemplos son toda la superficie).
- **Amigable a la codificación asistida por IA**: nombramiento alineado con LangChain
  v1, único punto de entrada `create_agent`, errores autoexplicativos; los tests de
  diferencia anclan el comportamiento compartido, por lo que el código generado por
  IA al estilo LangChain suele funcionar tal cual.

## Líneas rojas (garantizadas por CI)

- El cierre de dependencias no contiene `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (scan de cierre + gate de import en venv aislado);
- sin lectura de variables de entorno, sin egress activo, sin telemetría integrada;
  las capacidades peligrosas exigen autorización explícita (gate de socket cero-
  egress + scan de policy de fuente);
- no se transportan objetos mensaje / herramienta externos (familia LangChain);
  convertir primero;
- implementación independiente: sin marca / logo / copy oficial de LangChain.

## Documentación de usuario (docs/)

Entrada completa: **[`docs/index.md`](../en/index.md)** (Overview + índice completo).
Elige tu ruta:

| Eres… | Ruta |
|---|---|
| escuchas hablar de freechain por primera vez | [Quickstart](../en/quickstart.md) (5 minutos offline + modelo real) |
| evalúas la adopción | [Filosofía](../en/philosophy.md) → tabla de funciones arriba → [COMPAT.md](../../COMPAT.md) |
| escribes código y buscas capacidades | capítulos concepts / harness / provider (enlaces en la tabla); demo offline por función: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migras desde LangChain | [guía de migración](../en/migration.md) |
| escribes tests / depuras | [tests & aceptación offline](../en/testing.md) |

### Otros documentos del repositorio

| Archivo | Contenido |
|---|---|
| [`docs/readme/`](.) | READMEs traducidos (incluye este archivo) |
| [`AGENTS.md`](../../AGENTS.md) | guía de desarrollo constitucional (100 decisiones confirmadas) |
| [`COMPAT.md`](../../COMPAT.md) | matriz de conceptos LangChain (SAME / STRICTER / DIFF / DEFERRED) + baseline de diferencia |
| [`CHANGELOG.md`](../../CHANGELOG.md) | historial de versiones |
| [`RELEASING.md`](../../RELEASING.md) | runbook de publicación (Release → PyPI auto-publish) |
| [`harness/weekly/`](../../harness/weekly) | reportes semanales |
| [`examples/`](../../examples) | ejemplos ejecutables (offline) |

## Roadmap

- **M1 ✅**: tronco ReAct mínimo como corte vertical;
- **M2 ✅**: capa de provider & salida estructurada (incl. smoke live);
- **M3 ✅**: suite de middleware & harness + E2E en entorno real;
- **M4 (en curso)**: compatibilidad, docs y preparación de lanzamiento — freeze del
  contrato público (aprobado), CHANGELOG, lanzamiento 0.1.1 (0.1.0 yankeda) y revisión de gates.

**Nota histórica (Q94)**: PyPI `0.0.1` es un **placeholder de reserva de nombre**
(`import freechain` solo devuelve el número de versión). La capacidad ya existe; el
placeholder se conserva como registro y la rama principal arriba es la fuente de
verdad.

License: MIT

![freechain star history](../assets/star-history.svg)
