# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **صفر حساب · صفر کلید لایسنس · صفر خروج شبکه فعال · صفر وابستگی به LangChain**
> — یک فریمورک عامل روی runtime گرافی freegraph: عامل‌هایی بنویسید که از ابزارها
> استفاده می‌کنند، برای تأیید متوقف می‌شوند و ماندگار و پخش‌شدنی هستند، با چند
> ده خط پایتون.

![freechain badges](../assets/badges.svg)

**فارسی** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md)

**وضعیت**: M1–M4 و دور مستندات انگلیسی کامل شد؛ نخستین نسخه توانمندی **0.1.1** منتشر شد (جایگزین 0.1.0 برداشته‌شده).

> **بیانیه استقلال**: freechain یک **پیاده‌سازی کاملاً مستقل** است، نه محصول LangChain
> Inc. و هیچ رابطه‌ای با آن ندارد. نام‌های LangChain / LangSmith / LangGraph فقط به
> عنوان مقایسه توصیفی می‌آیند (نام‌های API یکسان مهاجرت را آسان می‌کند)؛ ماتریس
> نماد‌به‌نماد در [`COMPAT.md`](../../COMPAT.md) است.

```mermaid
flowchart LR
    U["کد شما / عامل IA"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["لایه فریمورک freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["گره مدل"] -->|"tool_calls"| T["Tool Node ابزارها را اجرا می‌کند"]
            T -->|"ToolMessage بازگشتی"| M
            M -->|"بدون tool_calls"| G["بازبینی Goal (مرز بیکاری)"]
            G -->|"continue"| M
        end
        MW["میانی‌افزار دوبخشی<br/>before/after agent·model (مسار گره)<br/>wrap model/tool (مسار پوسته)"] -.متقاطع.-> LOOP
    end
    LOOP --> FG["runtime freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["ارائه‌دهنده سازگار با OpenAI · صفر SDK فروشنده"]
```

## چه می‌توانید بسازید

| می‌خواهید بسازید… | freechain به شما می‌دهد… |
|---|---|
| عامل کدنویسی/عملیات (ابزار، shell، خواندن/نوشتن فایل) | `create_agent` + قرارداد `Tool` باز + میانی‌افزارهای Shell / Filesystem / Skills |
| عامل پشتیبانی/دستیار داخلی (تأیید عملیات حساس، پاک‌سازی PII، خلاصه‌سازی، حافظه بین نشست‌ها) | میانی‌افزارهای `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| خودکارسازی چندمرحله‌ای / RPA (تلاش مجدد، بازگشت، حدود فراخوانی، توقف و ادامه) | میانی‌افزارهای `Retry` / `Fallback` / `CallLimit` + interrupt / checkpointfreegraph |
| عامل با کاتالوگ عظیم ابزار | `ToolSearch` (بارگذاری تنبل BM25) / `LLMToolSelector` (انتخاب با LLM) |
| همکاری چندعاملی (واگذاری به عاملان فرعی) | `SubAgentMiddleware` (عاملان فرعی منزوی + مسیر ناهمگام بومی) |
| مهاجرت از LangChain | API هسته با همان نام‌ها + [`COMPAT.md`](../../COMPAT.md) + 39 سناریوی اختلاف |

## در ۳۰ ثانیه: یک نمودار

نمودار بالا کل معماری است: **فقط با `create_agent` روبه‌رو می‌شوید**؛ مدل و ابزار در
حلقه ReAct یک‌درمیان کار می‌کنند؛ افزونه Goal در مرز بیکاری بررسی می‌کند که آیا هدف
واقعاً محقق شده است؛ میانی‌افزار با شش نوع قلاب به سیستم می‌تابد؛ پایین freegraph
وضعیت/مسیریابی/ماندگاری/قطع/جریان فراهم می‌کند؛ سمت راست ارائه‌دهنده سازگار با OpenAI
بدون SDK فروشنده.

## نمای امکانات (امکان – demo – مستند، یکی‌به‌یکی)

> هر امکان سه در دارد: **تصویر** (ببینید)، **سکریپت demo آفلاین** (اجرا کنید)،
> **فصل مستندات** (بفهمید). همه را اجرا کنید:
> `uv run python examples/features/run_all.py` (24/24 آفلاین، بدون کلید، بدون شبکه).
> تصویرها را تولیدکننده بدون وابستگی
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py) می‌سازد. فصل‌های
> مستندات فعلاً چینی است؛ دور انگلیسی برنامه‌ریزی شده است.

| تصویر | امکان | demo | مستندات |
|---|---|---|---|
| ![پیام‌ها وreduceکننده‌ها](../assets/features/01_messages.svg) | **پیام‌ها وreduceکننده‌ها** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![سامانه ابزار](../assets/features/02_tools.svg) | **سامانه ابزار** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![قرارداد مدل](../assets/features/03_models.svg) | **قرارداد مدل** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![خروجی ساخت‌یافته](../assets/features/04_structured_output.svg) | **خروجی ساخت‌یافته** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| | | | || تصویر | امکان | demo | مستندات |
|---|---|---|---|
| ![پیام‌ها و reduceکننده‌ها](../assets/features/01_messages.svg) | **پیام‌ها و reduceکننده‌ها** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![سامانه ابزار](../assets/features/02_tools.svg) | **سامانه ابزار** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![قرارداد مدل](../assets/features/03_models.svg) | **قرارداد مدل** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![خروجی ساخت‌یافته](../assets/features/04_structured_output.svg) | **خروجی ساخت‌یافته** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![جریان](../assets/features/05_streaming.svg) | **جریان** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![عامل و حلقه ReAct](../assets/features/06_agents.svg) | **عامل و حلقه ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![بازبینی اجباری Goal](../assets/features/07_goal.svg) | **بازبینی اجباری Goal** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![میانی‌افزار دوبخشی](../assets/features/08_middleware.svg) | **میانی‌افزار دوبخشی** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![ماندگاری / قطع / Store](../assets/features/09_persistence.svg) | **ماندگاری / قطع / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![تلاش مجدد و بازگشت](../assets/features/10_retry_fallback.svg) | **تلاش مجدد و بازگشت** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [فهرس harness](../en/harness/index.md) |
| ![حدود فراخوانی](../assets/features/11_call_limits.svg) | **حدود فراخوانی** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [فهرس harness](../en/harness/index.md) |
| ![خلاصه‌سازی و ویرایش بافت](../assets/features/12_context.svg) | **خلاصه‌سازی و ویرایش بافت** | [`12_context.py`](../../examples/features/12_context.py) | [فهرس harness](../en/harness/index.md) |
| ![تأیید HITL](../assets/features/13_hitl.svg) | **تأیید HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![پاک‌سازی PII](../assets/features/14_pii.svg) | **پاک‌سازی PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![برنامه‌ریزی Todo](../assets/features/15_todo.svg) | **برنامه‌ریزی Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![جستجو و انتخاب ابزار](../assets/features/16_tool_search.svg) | **جستجو و انتخاب ابزار** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![عاملان فرعی](../assets/features/17_subagent.svg) | **عاملان فرعی** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![سامانه فایل و جستجو](../assets/features/19_filesystem.svg) | **سامانه فایل و جستجو** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![حافظه بلندمدت](../assets/features/20_memory.svg) | **حافظه بلندمدت** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![دستورات Shell](../assets/features/21_shell.svg) | **دستورات Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![تبدیل MCP](../assets/features/22_mcp.svg) | **تبدیل MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![ارائه‌دهنده سازگار با OpenAI](../assets/features/23_providers.svg) | **ارائه‌دهنده سازگار با OpenAI** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![کارخانه harness](../assets/features/24_harness_factory.svg) | **کارخانه harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## حلقه ReAct و میانی‌افزار دوبخشی: قلاب‌ها کجا زندگی می‌کنند

```mermaid
flowchart TB
    BA["before_agent (مسار گره)"] --> BM["before_model (مسار گره)"]
    BM --> WM["wrap_model_call (مسار پوسته، از بیرون به درون)"]
    WM --> MO["فراخوانی مدل"]
    MO --> AM["after_model (مسار گره، معکوس)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → توزیع Tool Node"]
    WT --> BM
    AM -->|"بدون tool_calls"| GO["بازبینی Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (مسار گره)"]
```

- **مسار گره** (before/after agent·model): گام‌های صریح در گراف، قابل مشاهده در جریان
  و ماندگار؛ مناسب بازنویسی وضعیت/تاریخ (مثل `Summarization` و پرکردن نتایج shell
  زمینه‌ای).
- **مسار پوسته** (wrap model/tool): بدون گره اضافی؛ فراخوانی‌های تکی را می‌پیچد؛
  مناسب تلاش مجدد/بازگشت/پاک‌سازی/مداخله در تأیید.
- میانی‌افزار پوسته‌ای محض **صفر** گره گراف هزینه دارد؛ گره‌های مسیر گره فقط در صورت
  نیاز (فقط قلاب‌های بازنویسی‌شده) کامپایل می‌شوند.

## شروع سریع

آفلاین، بدون کلید (CI / بررسی محلی با پخش مجدد `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

مدل واقعی (اعتبارنامه‌ها صریحاً داده می‌شوند؛ متغیرهای محیطی هرگز خوانده نمی‌شوند):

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
print(agent.invoke({"messages": [{"role": "user", "content": "هوای پکن؟"}]}))
```

نمونه‌های دیگر: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(تور آفلاین PII / todo / جستجوی ابزار / HITL / خلاصه‌سازی / حدود) و 24 demo امکان زیر
[`examples/features/`](../../examples/features).

## هزینه ورود چقدر کم است

- **نصب**: Python ≥ 3.11؛ وابستگی‌های پایه فقط `freegraph` / `pydantic` / `httpx` /
  `anyio` (صفر SDK فروشنده، صفر وابستگی LangChain). PyPI فعلاً جای‌نگهدار `0.0.1` را
  نگه می‌دارد؛ نسخه توانمندی به‌عنوان `0.1.1` منتشر شد (0.1.0 برداشته‌شده).
- **مسیر**: یک نمونه (10 خط) بخوانید → به مدل واقعی سوئیچ کنید → در صورت نیاز
  میانی‌افزار وصل کنید؛ بدون خواندن کد منبع ممکن است (README + `COMPAT.md` + نمونه‌ها
  تمام سطح است).
- **دوستدار برنامه‌نویسی با کمک IA**: نام‌گذاری هم‌راستا با LangChain v1، نقطه ورود
  واحد `create_agent`، خطاهای خودتوضیحی؛ آزمون‌های اختلاف رفتار هم‌پوشان را لنگر
  می‌کنند، پس کد تولید IA به سبک LangChain معمولاً همان‌طور کار می‌کند.

## خطوط قرمز (تضمین‌شده با CI)

- بستار وابستگی شامل `langchain*` / `langgraph*` / `langsmith*` / `deepagents` نیست
  (پیمایش بستار + دروازه واردات venv منزوی)؛
- بدون خواندن متغیرهای محیطی، بدون خروج فعال، بدون تله‌متری داخلی؛ توانمندی‌های
  خطرناک مجوز صریح می‌خواهند (دروازه socket صفر-خروج + پیمایش سیاست منبع)؛
- اشیاء پیام/ابزار خارجی (خانواده LangChain) حمل نمی‌شوند؛ اول تبدیل کنید؛
- پیاده‌سازی مستقل: بدون نشان تجاری/لوگو/متن رسمی خانواده LangChain.

## مستندات کاربر (docs/)

ورود کامل: **[`docs/index.md`](../en/index.md)** (Overview + فهرست کامل). مسیر خود را
انتخاب کنید:

| شما… | مسیر |
|---|---|
| برای اولین بار freechain را می‌شنوید | [Quickstart](../en/quickstart.md) (5 دقیقه آفلاین + مدل واقعی) |
| اتخاذ را ارزیابی می‌کنید | [فلسفه](../en/philosophy.md) → جدول امکانات بالا → [COMPAT.md](../../COMPAT.md) |
| کد می‌نویسید و امکان می‌جوید | فصل‌های concepts / harness / provider (پیوندها در جدول)؛ demo آفلاین هر امکان: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| از LangChain مهاجرت می‌کنید | [راهنمای مهاجرت](../en/migration.md) |
| آزمون می‌نویسید / اشکال‌زدایی می‌کنید | [آزمون‌ها و پذیرش آفلاین](../en/testing.md) |

### سایر مستندات مخزن

| فایل | محتوا |
|---|---|
| [`docs/readme/`](.) | READMEهای ترجمه‌شده (شامل همین فایل) |
| [`AGENTS.md`](../../AGENTS.md) | راهنمای توسعه قانون اساسی (100 تصمیم تأییدشده) |
| [`COMPAT.md`](../../COMPAT.md) | ماتریس مفاهیم LangChain (SAME / STRICTER / DIFF / DEFERRED) + خط پایه اختلاف |
| [`CHANGELOG.md`](../../CHANGELOG.md) | تاریخچه نسخه‌ها |
| [`RELEASING.md`](../../RELEASING.md) | راهنمای انتشار (Release → انتشار خودکار در PyPI) |
| [`harness/weekly/`](../../harness/weekly) | گزارش‌های هفتگی پیشرفت |
| [`examples/`](../../examples) | نمونه‌های قابل اجرا (آفلاین) |

## نقشه راه

- **M1 ✅**: تنه ReAct حداقلی برش عمودی؛
- **M2 ✅**: لایه ارائه‌دهندگان و خروجی ساخت‌یافته (شامل دود زنده)؛
- **M3 ✅**: مجموعه میانی‌افزار و harness + E2E در محیط واقعی؛
- **M4 (در جریان)**: سازگاری، مستندات و آماده‌سازی انتشار — منجمدسازی قرارداد عمومی
  (تأییدشده)، CHANGELOG، انتشار 0.1.1 (0.1.0 برداشته‌شده) و بررسی دروازه‌ها.

**یادداشت تاریخی (Q94)**: `0.0.1` در PyPI یک **جای‌نگهدار رزرو نام** است
(`import freechain` فقط شماره نسخه برمی‌گرداند). توانمندی اکنون وجود دارد؛
جای‌نگهدار به‌عنوان سابقه حفظ می‌شود و شاخه اصلی بالا منبع حقیقت است.

License: MIT

![freechain star history](../assets/star-history.svg)
