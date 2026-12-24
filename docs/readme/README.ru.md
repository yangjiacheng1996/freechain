# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Ноль аккаунтов · ноль license-ключей · ноль активного исходящего трафика · ноль
> зависимости от LangChain** — фреймворк агентов поверх графового рантайма
> freegraph: пишите агентов, которые используют инструменты, могут приостанавливаться
> для одобрения и сохраняться/повторяться, в нескольких десятках строк Python.

![freechain badges](../assets/badges.svg)

**Русский** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Статус**: M1–M4 и раунд английской документации завершены; первая версия возможностей **0.1.1** опубликована (заменяет отозванную 0.1.0).

> **Уведомление о независимой реализации**: freechain — **полностью независимая
> реализация**, не продукт LangChain Inc. и без какой-либо связи с ней. Имена
> LangChain / LangSmith / LangGraph используются только для описательного
> сопоставления (одноимённые API упрощают миграцию); матрица «символ-в-символ» — в
> [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Ваш код / ИИ-агент"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["слой фреймворка freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["узел модели"] -->|"tool_calls"| T["Tool Node выполняет инструменты"]
            T -->|"ToolMessage обратно"| M
            M -->|"без tool_calls"| G["ревью Goal (граница idle)"]
            G -->|"continue"| M
        end
        MW["Middleware двух треков<br/>before/after agent·model (трек узлов)<br/>wrap model/tool (трек обёрток)"] -.сквозной.-> LOOP
    end
    LOOP --> FG["рантайм freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-совместимый · ноль SDK вендора"]
```

## Что можно построить

| Хотите построить… | freechain даёт… |
|---|---|
| кодинг/операционный агент (инструменты, shell, чтение/запись файлов) | `create_agent` + открытый контракт `Tool` + middleware Shell / Filesystem / Skills |
| агент поддержки / внутренний ассистент (одобрение чувствительных операций, маскировка PII, саммари, память между сессиями) | middleware `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| многошаговая автоматизация / RPA (повторы, fallback, лимиты вызовов, прерывание и продолжение) | middleware `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint freegraph |
| агент с огромным каталогом инструментов | `ToolSearch` (BM25, ленивая загрузка) / `LLMToolSelector` (выбор LLM) |
| мультиагентное сотрудничество (делегирование субагентам) | `SubAgentMiddleware` (изолированные субагенты + нативный async-путь) |
| миграция с LangChain | ядро API с теми же именами + [`COMPAT.md`](../../COMPAT.md) + 39 сценариев расхождений |

## За 30 секунд: одна схема

Схема выше — вся архитектура: **вы видите только `create_agent`**; модель и
инструменты чередуются в ReAct-петле; плагин Goal на границе idle проверяет, достигнута
ли цель на самом деле; middleware пересекает систему шестью типами хуков; внизу
freegraph даёт состояние / маршрутизацию / персистентность / прерывание / стриминг;
справа — OpenAI-совместимый провайдер без SDK вендора.

## Обзор функций (функция – demo – docs, один в один)

> У каждой функции три двери: **иллюстрация** (посмотреть), **офлайн demo-скрипт**
> (запустить), **глава документации** (понять). Запустить всё:
> `uv run python examples/features/run_all.py` (24/24 офлайн, без ключей, без сети).
> Иллюстрации генерирует зависимостью-свободный генератор
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Главы документации
> пока на китайском; английский вариант запланирован.

| Иллюстрация | Функция | Demo | Docs |
|---|---|---|---|
| ![Сообщения и редьюсеры](../assets/features/01_messages.svg) | **Сообщения и редьюсеры** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Система инструментов](../assets/features/02_tools.svg) | **Система инструментов** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Контракт модели](../assets/features/03_models.svg) | **Контракт модели** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Структурированный вывод](../assets/features/04_structured_output.svg) | **Структурированный вывод** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Стриминг](../assets/features/05_streaming.svg) | **Стриминг** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Агент и ReAct-петля](../assets/features/06_agents.svg) | **Агент и ReAct-петля** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Обязательное ревью Goal](../assets/features/07_goal.svg) | **Обязательное ревью Goal** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Два трека middleware](../assets/features/08_middleware.svg) | **Два трека middleware** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Персистентность / interrupt / Store](../assets/features/09_persistence.svg) | **Персистентность / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Повторы и fallback](../assets/features/10_retry_fallback.svg) | **Повторы и fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [index harness](../en/harness/index.md) |
| ![Лимиты вызовов](../assets/features/11_call_limits.svg) | **Лимиты вызовов** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [index harness](../en/harness/index.md) |
| ![Саммари и правка контекста](../assets/features/12_context.svg) | **Саммари и правка контекста** | [`12_context.py`](../../examples/features/12_context.py) | [index harness](../en/harness/index.md) |
| ![Одобрение HITL](../assets/features/13_hitl.svg) | **Одобрение HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![Маскировка PII](../assets/features/14_pii.svg) | **Маскировка PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Планирование Todo](../assets/features/15_todo.svg) | **Планирование Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Поиск и выбор инструментов](../assets/features/16_tool_search.svg) | **Поиск и выбор инструментов** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Субагенты](../assets/features/17_subagent.svg) | **Субагенты** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Файловая система и поиск](../assets/features/19_filesystem.svg) | **Файловая система и поиск** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Долговременная память](../assets/features/20_memory.svg) | **Долговременная память** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell-команды](../assets/features/21_shell.svg) | **Shell-команды** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![Адаптер MCP](../assets/features/22_mcp.svg) | **Адаптер MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI-совместимый провайдер](../assets/features/23_providers.svg) | **OpenAI-совместимый провайдер** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Фабрика harness](../assets/features/24_harness_factory.svg) | **Фабрика harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct-петля и два трека middleware: где живут хуки

```mermaid
flowchart TB
    BA["before_agent (трек узлов)"] --> BM["before_model (трек узлов)"]
    BM --> WM["wrap_model_call (трек обёрток, снаружи→внутрь)"]
    WM --> MO["вызов модели"]
    MO --> AM["after_model (трек узлов, обратно)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → диспетч Tool Node"]
    WT --> BM
    AM -->|"без tool_calls"| GO["ревью Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (трек узлов)"]
```

- **Трек узлов** (before/after agent·model): явные шаги графа, видимы в стриме и
  персистентны; подходит для перезаписи состояния / истории (например `Summarization`,
  подстановка результатов фоновых shell-команд).
- **Трек обёрток** (wrap model/tool): без дополнительных узлов графа; вкладывается в
  одиночные вызовы; подходит для повторов / fallback / маскировки / перехвата одобрения.
- Чисто обёрточный middleware стоит **ноль** узлов графа; узлы трека узлов
  компилируются по требованию (только переопределённые хуки).

## Быстрый старт

Офлайн, без ключей (CI / локальная проверка с реплеем `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

Реальная модель (учётные данные передаются явно; переменные окружения не читаются):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Погода в Пекине?"}]}))
```

Другие запускаемые примеры: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(офлайн-тур по PII / todo / поиску инструментов / HITL / саммари / лимитам) и 24 demo
функций в [`examples/features/`](../../examples/features).

## Насколько низкая цена входа

- **Установка**: Python ≥ 3.11; базовые зависимости только `freegraph` / `pydantic` /
  `httpx` / `anyio` (ноль SDK вендора, ноль зависимости от LangChain). PyPI сейчас
  держит заглушку `0.0.1`; версия возможностей вышла как `0.1.1` (0.1.0 отозвана).
- **Путь**: прочитать один пример (10 строк) → заменить на реальную модель →
  прикрепить middleware по мере необходимости; возможно без чтения исходного кода
  (README + `COMPAT.md` + примеры — вся поверхность).
- **Дружелюбно к ИИ-ассистированному программированию**: именование по LangChain v1,
  единственная точка входа `create_agent`, самодокументирующиеся ошибки; тесты
  расхождений якорят пересекающееся поведение, поэтому ИИ-сгенерированный код в стиле
  LangChain обычно работает как есть.

## Красные линии (под страховкой CI)

- Замыкание зависимостей не содержит `langchain*` / `langgraph*` / `langsmith*` /
  `deepagents` (скан замыкания + gate импорта в изолированном venv);
- без чтения переменных окружения, без активного исходящего трафика, без встроенной
  телеметрии; опасные возможности требуют явного разрешения (socket-gate нулевого
  egress + скан политики исходного кода);
- внешние объекты сообщений / инструментов (семейство LangChain) не переносятся;
  сначала конвертировать;
- независимая реализация: без торговых марок / логотипов / официальных текстов
  LangChain.

## Документация пользователя (docs/)

Полный вход: **[`docs/index.md`](../en/index.md)** (Overview + полное оглавление).
Выберите путь:

| Вы… | Путь |
|---|---|
| впервые слышите о freechain | [Quickstart](../en/quickstart.md) (5 минут офлайн + реальная модель) |
| оцениваете внедрение | [Философия](../en/philosophy.md) → таблица функций выше → [COMPAT.md](../../COMPAT.md) |
| пишете код и ищете возможности | главы concepts / harness / provider (ссылки в таблице); офлайн demo каждой функции: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| мигрируете с LangChain | [руководство по миграции](../en/migration.md) |
| пишете тесты / отлаживаете | [тесты и офлайн-приёмка](../en/testing.md) |

### Прочие документы репозитория

| Файл | Содержимое |
|---|---|
| [`docs/readme/`](.) | переведённые README (включая этот файл) |
| [`AGENTS.md`](../../AGENTS.md) | конституционный гайд разработки (100 подтверждённых решений) |
| [`COMPAT.md`](../../COMPAT.md) | матрица концептов LangChain (SAME / STRICTER / DIFF / DEFERRED) + базовая линия расхождений |
| [`CHANGELOG.md`](../../CHANGELOG.md) | история версий |
| [`RELEASING.md`](../../RELEASING.md) | runbook релиза (Release → автопубликация в PyPI) |
| [`harness/weekly/`](../../harness/weekly) | еженедельные отчёты |
| [`examples/`](../../examples) | запускаемые примеры (офлайн) |

## Дорожная карта

- **M1 ✅**: минимальный ReAct-стержень вертикальным срезом;
- **M2 ✅**: слой провайдеров и структурированный вывод (включая live-смоук);
- **M3 ✅**: набор middleware и harness + E2E в реальной среде;
- **M4 (в процессе)**: совместимость, документация и подготовка релиза — заморозка
  публичного контракта (одобрено), CHANGELOG, выпуск 0.1.1 (0.1.0 отозвана) и проверка гейтов.

**Историческое примечание (Q94)**: PyPI `0.0.1` — **заглушка резервирования имени**
(`import freechain` возвращает только номер версии). Возможность уже существует;
заглушка сохраняется как запись, а истина — главная ветка выше.

License: MIT

![freechain star history](../assets/star-history.svg)
