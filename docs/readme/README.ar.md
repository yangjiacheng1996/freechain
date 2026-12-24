# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **صفر حسابات · صفر مفاتيح ترخيص · صفر خروج شبكي نشط · صفر اعتماد على LangChain**
> — إطار وكلاء فوق مشغل freegraph الرسومبي: اكتب وكلاء يستخدمون الأدوات ويمكن
> إيقافهم للموافقة والتخزين وإعادة التشغيل، بعشرات أسطر بايثون.

![freechain badges](../assets/badges.svg)

**العربية** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [فارسی](README.fa.md)

**الحالة**: اكتملت M1–M4 وجولة التوثيق الإنجليزي؛ صدرت أول إصدار قدرات **0.1.1** (يحل محل 0.1.0 المسحوب).

> **بيان الاستقلالية**: freechain **تنفيذ مستقل تمامًا**، وليس منتجًا من LangChain
> Inc. ولا علاقة له بها. أسماء LangChain / LangSmith / LangGraph تظهر فقط كمقارنة
> وصفية (أسماء API نفسها تسهّل الترحيل)؛ مصفوفة رمز-برمز في
> [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["كودك / وكيل IA"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["طبقة إطار freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["عقدة النموذج"] -->|"tool_calls"| T["Tool Node ينفذ الأدوات"]
            T -->|"ToolMessage للرد"| M
            M -->|"لا tool_calls"| G["مراجعة Goal (حد الخمول)"]
            G -->|"continue"| M
        end
        MW["وسيط مزدوج المسار<br/>before/after agent·model (مسار العقد)<br/>wrap model/tool (مسار الأغلفة)"] -.متقاطع.-> LOOP
    end
    LOOP --> FG["مشغل freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["مزود متوافق مع OpenAI · صفر SDK للبائع"]
```

## ماذا يمكنك أن تبني

| تريد بناء… | freechain يعطيك… |
|---|---|
| وكيل ترميز/عمليات (أدوات، shell، قراءة/كتابة ملفات) | `create_agent` + عقد `Tool` مفتوح + وسائط Shell / Filesystem / Skills |
| وكيل دعم/مساعد داخلي (موافقة للعمليات الحساسة، تنقية PII، تلخيص، ذاكرة بين الجلسات) | وسائط `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| أتمتة متعددة الخطوات / RPA (إعادة المحاولة، الرجوع، حدود النداءات، القطع والاستئناف) | وسائط `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint من freegraph |
| وكيل بفهرس أدوات ضخم | `ToolSearch` (تحميل كسول BM25) / `LLMToolSelector` (اختيار بواسطة LLM) |
| تعاون متعدد الوكلاء (تفويض إلى وكلاء فرعيين) | `SubAgentMiddleware` (وكلاء فرعيون معزولون + مسار غير متزامن أصلي) |
| الترحيل من LangChain | API جوهري بالأسماء نفسها + [`COMPAT.md`](../../COMPAT.md) + 39 سيناريو اختلاف |

## في 30 ثانية: مخطط واحد

المخطط أعلاه هو المعمارية كلها: **واجهة واحدة فقط هي `create_agent`**؛ النموذج
والأدوات يتبادلان الأدوار في حلقة ReAct؛ ملحق Goal يراجع عند حد الخمول ما إذا كان
الهدف تحقق فعلًا؛ الوسيط يقطع النظام عبر ستة أنواع من الخطافات؛ بالأسفل يوفر
freegraph الحالة والتوجيه والاستمرارية والقطع والبث؛ على اليمين المزود المتوافق مع
OpenAI دون SDK للبائع.

## لمحة عن الميزات (ميزة – demo – توثيق، واحد لواحد)

> لكل ميزة ثلاثة أبواب: **رسم توضيحي** (انظر)، **سكربت demo دون اتصال** (شغّل)،
> **فصل توثيق** (افهم). شغّل الكل:
> `uv run python examples/features/run_all.py` (24/24 دون اتصال، بلا مفاتيح، بلا
> شبكة). الرسوم التوضيحية يولدها المولّد الخالي من الاعتماديات
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). فصول التوثيق
> بالصينية حاليًا؛ جولة إنجليزية مخططة.

| الرسم | الميزة | demo | التوثيق |
|---|---|---|---|
| ![الرسائل والمرجات](../assets/features/01_messages.svg) | **الرسائل والمرجات** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![نظام الأدوات](../assets/features/02_tools.svg) | **نظام الأدوات** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![عقد النموذج](../assets/features/03_models.svg) | **عقد النموذج** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![مخرجات مهيكلة](../assets/features/04_structured_output.svg) | **مخرجات مهيكلة** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![بث](../assets/features/05_streaming.svg) | **بث** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![الوكيل وحلقة ReAct](../assets/features/06_agents.svg) | **الوكيل وحلقة ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![مراجعة Goal الإجبارية](../assets/features/07_goal.svg) | **مراجعة Goal الإجبارية** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![الوسيط المزدوج المسار](../assets/features/08_middleware.svg) | **الوسيط المزدوج المسار** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![استمرارية / قطع / مخزن](../assets/features/09_persistence.svg) | **استمرارية / قطع / مخزن** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![إعادة المحاولة والرجوع](../assets/features/10_retry_fallback.svg) | **إعادة المحاولة والرجوع** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [فهرس harness](../en/harness/index.md) |
| ![حدود النداءات](../assets/features/11_call_limits.svg) | **حدود النداءات** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [فهرس harness](../en/harness/index.md) |
| ![تلخيص وتحرير السياق](../assets/features/12_context.svg) | **تلخيص وتحرير السياق** | [`12_context.py`](../../examples/features/12_context.py) | [فهرس harness](../en/harness/index.md) |
| ![موافقة HITL](../assets/features/13_hitl.svg) | **موافقة HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![تنقية PII](../assets/features/14_pii.svg) | **تنقية PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![تخطيط Todo](../assets/features/15_todo.svg) | **تخطيط Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![بحث الأدوات واختيارها](../assets/features/16_tool_search.svg) | **بحث الأدوات واختيارها** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![الوكلاء الفرعيون](../assets/features/17_subagent.svg) | **الوكلاء الفرعيون** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![نظام الملفات والبحث](../assets/features/19_filesystem.svg) | **نظام الملفات والبحث** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![ذاكرة طويلة الأمد](../assets/features/20_memory.svg) | **ذاكرة طويلة الأمد** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![أوامر Shell](../assets/features/21_shell.svg) | **أوامر Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![محول MCP](../assets/features/22_mcp.svg) | **محول MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![مزود متوافق مع OpenAI](../assets/features/23_providers.svg) | **مزود متوافق مع OpenAI** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![مصنع harness](../assets/features/24_harness_factory.svg) | **مصنع harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## حلقة ReAct والوسيط المزدوج: أين تعيش الخطافات

```mermaid
flowchart TB
    BA["before_agent (مسار العقد)"] --> BM["before_model (مسار العقد)"]
    BM --> WM["wrap_model_call (مسار الأغلفة، من الخارج للداخل)"]
    WM --> MO["نداء النموذج"]
    MO --> AM["after_model (مسار العقد، بالترتيب المعاكس)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → توزيع Tool Node"]
    WT --> BM
    AM -->|"لا tool_calls"| GO["مراجعة Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (مسار العقد)"]
```

- **مسار العقد** (before/after agent·model): خطوات صورية في الرسم البياني، مرئية في
  البث ومخزنة؛ مناسب لإعادة كتابة الحالة/التاريخ (مثل `Summarization`، وتعبئة نتائج
  shell الخلفية).
- **مسار الأغلفة** (wrap model/tool): بلا عقد إضافية؛ يلتف حول النداءات المفردة؛
  مناسب لإعادة المحاولة/الرجوع/التنقية/اعتراض الموافقة.
- الوسيط الغلفي الصرف يكلف **صفر** عقد رسومية؛ عقد مسار العقد تُصرَّف عند الطلب
  (فقط الخطافات المعدَّلة).

## بداية سريعة

دون اتصال، بلا مفاتيح (CI / تحقق محلي مع إعادة تشغيل `FakeChatModel`):

```bash
uv sync && uv run python examples/quickstart.py
```

نموذج حقيقي (بيانات الاعتماد تُمرَّر صراحةً؛ متغيرات البيئة لا تُقرأ أبدًا):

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
print(agent.invoke({"messages": [{"role": "user", "content": "طقس بكين؟"}]}))
```

أمثلة أخرى قابلة للتشغيل: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(جولة دون اتصال عبر PII / todo / بحث الأدوات / HITL / التلخيص / الحدود) و24 عرض
ميزات تحت [`examples/features/`](../../examples/features).

## ما مدى انخفاض تكلفة البدء

- **التثبيت**: Python ≥ 3.11؛ الاعتماديات الأساسية فقط `freegraph` / `pydantic` /
  `httpx` / `anyio` (صفر SDK للبائع، صفر اعتماد على LangChain). يستضيف PyPI حاليًا
  العنصر المؤقت `0.0.1`؛ إصدار القدرات صدر كـ `0.1.1` (0.1.0 مسحوب).
- **المسار**: اقرأ مثالًا واحدًا (10 أسطر) → بدّل إلى نموذج حقيقي → أرفق الوسائط عند
  الحاجة؛ ممكن دون قراءة الكود المصدري (README + `COMPAT.md` + الأمثلة هي كل
  السطح).
- **ودود للبرمجة بمساعدة IA**: تسمية متوافقة مع LangChain v1، مدخل واحد
  `create_agent`، أخطاء تشرح نفسها؛ اختبارات الاختلاف ترسيخ السلوك المتداخل، لذا كود
  بأسلوب LangChain مولَّد بواسطة IA يعمل غالبًا كما هو.

## الخطوط الحمراء (مضمونة بواسطة CI)

- إغلاق الاعتماديات لا يحتوي `langchain*` / `langgraph*` / `langsmith*` / `deepagents`
  (فحص الإغلاق + بوابة استيراد venv معزول)؛
- لا قراءة متغيرات بيئة، لا خروج نشط، لا قياس عن بُعد مضمَّن؛ القدرات الخطرة تتطلب
  تفويضًا صريحًا (بوابة socket صفر-خروج + فحص سياسة المصدر)؛
- لا تُحمل كائنات رسائل/أدوات خارجية (عائلة LangChain)؛ حوّل أولًا؛
- تنفيذ مستقل: لا علامات تجارية/شعارات/نصوص رسمية لعائلة LangChain.

## توثيق المستخدم (docs/)

المدخل الكامل: **[`docs/index.md`](../en/index.md)** (Overview + جدول المحتويات الكامل).
اختر مسارك:

| أنت… | المسار |
|---|---|
| تسمع عن freechain لأول مرة | [Quickstart](../en/quickstart.md) (5 دقائق دون اتصال + نموذج حقيقي) |
| تقيّم التبنّي | [الفلسفة](../en/philosophy.md) → جدول الميزات أعلاه → [COMPAT.md](../../COMPAT.md) |
| تكتب كودًا وتبحث عن قدرات | فصول concepts / harness / provider (روابط في الجدول)؛ demo دون اتصال لكل ميزة: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| ترحّل من LangChain | [دليل الترحيل](../en/migration.md) |
| تكتب اختبارات / تصحيحات | [الاختبارات والقبول دون اتصال](../en/testing.md) |

### مستندات أخرى في المستودع

| الملف | المحتوى |
|---|---|
| [`docs/readme/`](.) | READMEs مترجمة (يشمل هذا الملف) |
| [`AGENTS.md`](../../AGENTS.md) | دليل تطوير دستوري (100 قرار مؤكد) |
| [`COMPAT.md`](../../COMPAT.md) | مصفوفة مفاهيم LangChain (SAME / STRICTER / DIFF / DEFERRED) + خط أساس الاختلاف |
| [`CHANGELOG.md`](../../CHANGELOG.md) | سجل الإصدارات |
| [`RELEASING.md`](../../RELEASING.md) | دليل الإصدار (Release → نشر تلقائي إلى PyPI) |
| [`harness/weekly/`](../../harness/weekly) | تقارير تقدم أسبوعية |
| [`examples/`](../../examples) | أمثلة قابلة للتشغيل (دون اتصال) |

## خارطة الطريق

- **M1 ✅**: جذع ReAct أدنى كشريحة عمودية؛
- **M2 ✅**: طبقة المزودات والمخرجات المهيكلة (شاملة اختبار دخان حي)؛
- **M3 ✅**: مجموعة الوسائط وحزمة harness + E2E في بيئة حقيقية؛
- **M4 (جارٍ)**: التوافق والتوثيق والتحضير للإصدار — تجميد العقد العام (مُقرّ)،
  CHANGELOG، إطلاق 0.1.1 (0.1.0 مسحوب) ومراجعة البوابات.

**ملاحظة تاريخية (Q94)**: `0.0.1` على PyPI هو **عنصر حجز اسم** (`import freechain`
يعيد رقم الإصدار فقط). القدرة موجودة الآن؛ يُحفظ عنصر الحجز كسجل، والفرع الرئيسي
أعلاه هو مصدر الحقيقة.

License: MIT

![freechain star history](../assets/star-history.svg)
