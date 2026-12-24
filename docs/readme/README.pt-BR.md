# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Zero contas · zero license keys · zero egress ativo · zero dependência LangChain**
> — Um framework de agentes sobre o runtime de grafos freegraph: escreva agentes que
> usam ferramentas, podem ser pausados para aprovação e persistidos & reproduzidos,
> em poucas dezenas de linhas de Python.

![freechain badges](../assets/badges.svg)

**Português (Brasil)** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Status**: M1–M4 e a rodada de docs em inglês concluídos; primeira versão de capacidade **0.1.1** publicada (substitui a 0.1.0 yankada).

> **Aviso de implementação independente**: freechain é uma **implementação
> totalmente independente**, sem afiliação ou endosso da LangChain Inc. Os nomes
> LangChain / LangSmith / LangGraph aparecem apenas como comparação descritiva (APIs
> com os mesmos nomes facilitam a migração); a matriz símbolo a símbolo está em
> [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Seu código / agente IA"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["camada de framework freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["nó de modelo"] -->|"tool_calls"| T["Tool Node executa ferramentas"]
            T -->|"ToolMessage de preenchimento"| M
            M -->|"sem tool_calls"| G["revisão Goal (limite idle)"]
            G -->|"continue"| M
        end
        MW["Middleware de dupla pista<br/>before/after agent·model (pista nó)<br/>wrap model/tool (pista wrapper)"] -.transversal.-> LOOP
    end
    LOOP --> FG["runtime freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>compatível com OpenAI · zero SDK de vendor"]
```

## O que você pode construir com isso

| Você quer construir… | freechain lhe dá… |
|---|---|
| agente de código / ops (ferramentas, shell, leitura/escrita de arquivos) | `create_agent` + contrato `Tool` aberto + middleware Shell / Filesystem / Skills |
| agente de suporte / assistente interno (aprovação de operações sensíveis, redação PII, resumos, memória entre sessões) | middleware `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| automação multi-etapa / RPA (retries, fallback, limites de chamadas, interrupção & retomada) | middleware `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint freegraph |
| agente com catálogo enorme de ferramentas | `ToolSearch` (BM25 lazy loading) / `LLMToolSelector` (seleção por LLM) |
| colaboração multi-agente (delegação a subagentes) | `SubAgentMiddleware` (subagentes isolados + caminho async nativo) |
| migrar do LangChain | API núcleo com os mesmos nomes + [`COMPAT.md`](../../COMPAT.md) + 39 cenários de diferença |

## Em 30 segundos: um diagrama

O diagrama acima é toda a arquitetura: **você só enfrenta `create_agent`**; modelo e
ferramentas alternam no loop ReAct; o plugin Goal revisa no limite idle se o objetivo
realmente foi cumprido; o middleware atravessa via seis tipos de hooks; abaixo, o
freegraph fornece estado / roteamento / persistência / interrupção / streaming; à
direita, o provider OpenAI-compatible sem SDK de vendor.

## Visão das funções (função – demo – doc, um a um)

> Cada função tem três portas: uma **ilustração** (ver), um **script de demo offline**
> (executar) e um **capítulo de doc** (entender). Execute tudo com
> `uv run python examples/features/run_all.py` (24/24 offline, sem chaves, sem rede).
> As ilustrações são geradas pelo gerador sem dependências
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Os capítulos de
> doc estão atualmente em chinês; uma passada em inglês está planejada.

| Ilustração | Função | Demo | Doc |
|---|---|---|---|
| ![Mensagens & reducers](../assets/features/01_messages.svg) | **Mensagens & reducers** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Sistema de ferramentas](../assets/features/02_tools.svg) | **Sistema de ferramentas** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Contrato de modelo](../assets/features/03_models.svg) | **Contrato de modelo** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Saída estruturada](../assets/features/04_structured_output.svg) | **Saída estruturada** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agente & loop ReAct](../assets/features/06_agents.svg) | **Agente & loop ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Revisão Goal obrigatória](../assets/features/07_goal.svg) | **Revisão Goal obrigatória** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware dupla pista](../assets/features/08_middleware.svg) | **Middleware dupla pista** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistência / interrupt / Store](../assets/features/09_persistence.svg) | **Persistência / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & fallback](../assets/features/10_retry_fallback.svg) | **Retry & fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [índice harness](../en/harness/index.md) |
| ![Limites de chamadas](../assets/features/11_call_limits.svg) | **Limites de chamadas** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [índice harness](../en/harness/index.md) |
| ![Resumo & edição de contexto](../assets/features/12_context.svg) | **Resumo & edição de contexto** | [`12_context.py`](../../examples/features/12_context.py) | [índice harness](../en/harness/index.md) |
| ![Aprovação HITL](../assets/features/13_hitl.svg) | **Aprovação HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![Redação PII](../assets/features/14_pii.svg) | **Redação PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Planejamento Todo](../assets/features/15_todo.svg) | **Planejamento Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Busca & seleção de ferramentas](../assets/features/16_tool_search.svg) | **Busca & seleção de ferramentas** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Subagentes](../assets/features/17_subagent.svg) | **Subagentes** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Sistema de arquivos & busca](../assets/features/19_filesystem.svg) | **Sistema de arquivos & busca** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Memória de longo prazo](../assets/features/20_memory.svg) | **Memória de longo prazo** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Comandos Shell](../assets/features/21_shell.svg) | **Comandos Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![Adaptador MCP](../assets/features/22_mcp.svg) | **Adaptador MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![Provider OpenAI-compatible](../assets/features/23_providers.svg) | **Provider OpenAI-compatible** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Fábrica de harness](../assets/features/24_harness_factory.svg) | **Fábrica de harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## Loop ReAct & dupla pista de middleware: onde vivem os hooks

```mermaid
flowchart TB
    BA["before_agent (pista nó)"] --> BM["before_model (pista nó)"]
    BM --> WM["wrap_model_call (pista wrapper, externo→interno)"]
    WM --> MO["chamada ao modelo"]
    MO --> AM["after_model (pista nó, ordem inversa)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → dispatch Tool Node"]
    WT --> BM
    AM -->|"sem tool_calls"| GO["revisão Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (pista nó)"]
```

- **Pista nó** (before/after agent·model): passos explícitos do grafo, observáveis no
  stream e persistidos; adequada para reescritas de estado / histórico (ex.
  `Summarization`, preenchimento de resultados de shell em segundo plano).
- **Pista wrapper** (wrap model/tool): sem nós adicionais; envolve chamadas unitárias;
  adequada para retry / fallback / redação / intercepção de aprovação.
- Middleware puramente wrapper custa **zero** nós de grafo; nós de pista nó são
  compilados sob demanda (apenas hooks sobrescritos).

## Início rápido

Offline, sem chaves (CI / verificação local com replay `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

Modelo real (credenciais passadas explicitamente; variáveis de ambiente nunca são
lidas):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Clima em Pequim?"}]}))
```

Mais exemplos executáveis: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(tour offline de PII / todo / busca de ferramentas / HITL / resumo / limites) e 24
demos de funções em [`examples/features/`](../../examples/features).

## Quão baixo é o custo de entrada

- **Instalação**: Python ≥ 3.11; dependências base apenas `freegraph` / `pydantic` /
  `httpx` / `anyio` (zero SDK de vendor, zero dependência LangChain). O PyPI hospeda
  atualmente o placeholder `0.0.1`; a versão de capacidade saiu como `0.1.1` (a 0.1.0 foi yankada).
- **Caminho**: ler um exemplo (10 linhas) → trocar por um modelo real → acoplar
  middleware conforme necessário; possível sem ler o código-fonte (README +
  `COMPAT.md` + exemplos são toda a superfície).
- **Amigável à codificação assistida por IA**: nomenclatura alinhada ao LangChain v1,
  ponto de entrada único `create_agent`, erros autoexplicativos; testes de diferença
  ancoram o comportamento compartilhado, então código gerado por IA ao estilo
  LangChain costuma funcionar como está.

## Linhas vermelhas (garantidas por CI)

- O fechamento de dependências não contém `langchain*` / `langgraph*` / `langsmith*`
  / `deepagents` (scan de fechamento + gate de import em venv isolado);
- sem leitura de variáveis de ambiente, sem egress ativo, sem telemetria integrada;
  capacidades perigosas exigem autorização explícita (gate de socket zero-egress +
  scan de policy de fonte);
- nenhum objeto mensagem / ferramenta externo (família LangChain) transportado;
  converter primeiro;
- implementação independente: sem marca / logo / copy oficial da LangChain.

## Documentação de usuário (docs/)

Entrada completa: **[`docs/index.md`](../en/index.md)** (Overview + índice completo).
Escolha seu caminho:

| Você é… | Caminho |
|---|---|
| ouvindo falar de freechain pela primeira vez | [Quickstart](../en/quickstart.md) (5 minutos offline + modelo real) |
| avalia a adoção | [Filosofia](../en/philosophy.md) → tabela de funções acima → [COMPAT.md](../../COMPAT.md) |
| escreve código e procura capacidades | capítulos concepts / harness / provider (links na tabela); demo offline por função: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migra do LangChain | [guia de migração](../en/migration.md) |
| escreve testes / depura | [testes & aceitação offline](../en/testing.md) |

### Outros documentos do repositório

| Arquivo | Conteúdo |
|---|---|
| [`docs/readme/`](.) | READMEs traduzidos (inclui este arquivo) |
| [`AGENTS.md`](../../AGENTS.md) | guia de desenvolvimento constitucional (100 decisões confirmadas) |
| [`COMPAT.md`](../../COMPAT.md) | matriz de conceitos LangChain (SAME / STRICTER / DIFF / DEFERRED) + baseline de diferença |
| [`CHANGELOG.md`](../../CHANGELOG.md) | histórico de versões |
| [`RELEASING.md`](../../RELEASING.md) | runbook de publicação (Release → PyPI auto-publish) |
| [`harness/weekly/`](../../harness/weekly) | relatórios semanais |
| [`examples/`](../../examples) | exemplos executáveis (offline) |

## Roadmap

- **M1 ✅**: tronco ReAct mínimo como corte vertical;
- **M2 ✅**: camada de provider & saída estruturada (incl. smoke live);
- **M3 ✅**: suite de middleware & harness + E2E em ambiente real;
- **M4 (em curso)**: compatibilidade, docs e preparação de lançamento — freeze do
  contrato público (aprovado), CHANGELOG, lançamento 0.1.1 (0.1.0 yankada) e revisão de gates.

**Nota histórica (Q94)**: o PyPI `0.0.1` é um **placeholder de reserva de nome**
(`import freechain` retorna apenas o número da versão). A capacidade já existe; o
placeholder é preservado como registro e o branch principal acima é a fonte da
verdade.

License: MIT

![freechain star history](../assets/star-history.svg)
