# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Sıfır hesap · sıfır license anahtarı · sıfır aktif dışa çıkış · sıfır LangChain
> bağımlılığı** — freegraph grafik runtime'ının üstünde bir ajan framework'ü:
> araçları kullanan, onay için durdurulabilen, kalıcılaştırılabilir ve tekrar
> oynatılabilan ajanları birkaç onlarca satır Python ile yazın.

![freechain badges](../assets/badges.svg)

**Türkçe** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Durum**: M1–M4 ve İngilizce doküman turu tamamlandı; ilk yetenek sürümü **0.1.1** yayınlandı (yank edilmiş 0.1.0'ın yerini alır).

> **Bağımsız uygulama bildirimi**: freechain **tamamen bağımsız bir uygulamadır**,
> LangChain Inc. ürünü değildir ve onunla hiçbir ilişkisi yoktur. LangChain /
> LangSmith / LangGraph adları yalnızca betimleyici karşılaştırma için kullanılır
> (aynı adlı API'ler göçü kolaylaştırır); sembol-simbol matris
> [`COMPAT.md`](../../COMPAT.md) içindedir.

```mermaid
flowchart LR
    U["Kodunuz / AI ajanı"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain framework katmanı"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["model düğümü"] -->|"tool_calls"| T["Tool Node araçları yürütür"]
            T -->|"ToolMessage geri doldurma"| M
            M -->|"tool_calls yok"| G["Goal incelemesi (idle sınır)"]
            G -->|"continue"| M
        end
        MW["Çift hatlı middleware<br/>before/after agent·model (düğüm hattı)<br/>wrap model/tool (sarmal hat)"] -.kesişen.-> LOOP
    end
    LOOP --> FG["freegraph runtime<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI uyumlu · sıfır vendor SDK"]
```

## Neler kurabilirsiniz

| Ne kurmak istiyorsunuz… | freechain ne veriyor… |
|---|---|
| kodlama / ops ajanı (araçlar, shell, dosya okuma/yazma) | `create_agent` + açık `Tool` sözleşmesi + Shell / Filesystem / Skills middleware |
| destek / dahili asistan (hassas işlemler için onay, PII redaksiyonu, özetler, oturumlar arası hafıza) | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` middleware |
| çok adımlı otomasyon / RPA (yeniden deneme, fallback, çağrı sınırları, kesinti ve sürdürme) | `Retry` / `Fallback` / `CallLimit` middleware + freegraph interrupt / checkpoint |
| devasa araç kataloğuna sahip ajan | `ToolSearch` (BM25 tembel yükleme) / `LLMToolSelector` (LLM seçer) |
| çoklu ajan iş birliği (alt ajanlara devretme) | `SubAgentMiddleware` (yalıtılmış alt ajanlar + yerel async yol) |
| LangChain'den göç | aynı adlı çekirdek API + [`COMPAT.md`](../../COMPAT.md) + 39 farklılaşma senaryosu |

## 30 saniyede: tek diyagram

Yukarıdaki diyagram tüm mimaridir: **yalnızca `create_agent` ile karşılaşırsınız**;
model ve araçlar ReAct döngüsünde dönüşümlü çalışır; Goal eklentisi idle sınırında
hedefin gerçekten tamamlandığını inceler; middleware altı hook türüyle kesişerek
eker; altta freegraph durum / yönlendirme / kalıcılık / kesinti / akış sağlar;
sağda vendor SDK'sız OpenAI uyumlu sağlayıcı.

## Özellikler bir bakışta (özellik – demo – belge, bire bir)

> Her özelliğin üç kapısı var: bir **illüstrasyon** (görmek), bir **çevrimdışı demo
> betiği** (çalıştırmak), bir **belge bölümü** (anlamak). Tümünü çalıştırın:
> `uv run python examples/features/run_all.py` (24/24 çevrimdışı, anahtarsız, ağsız).
> İllüstrasyonlar bağımlılıksız üretici
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py) tarafından
> üretilir. Belge bölümleri şu an Çince; İngilizce tur planlandı.

| İllüstrasyon | Özellik | Demo | Belge |
|---|---|---|---|
| ![İletiler ve indirgeyiciler](../assets/features/01_messages.svg) | **İletiler ve indirgeyiciler** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Araç sistemi](../assets/features/02_tools.svg) | **Araç sistemi** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Model sözleşmesi](../assets/features/03_models.svg) | **Model sözleşmesi** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Yapılandırılmış çıktı](../assets/features/04_structured_output.svg) | **Yapılandırılmış çıktı** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Akış](../assets/features/05_streaming.svg) | **Akış** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Ajan ve ReAct döngüsü](../assets/features/06_agents.svg) | **Ajan ve ReAct döngüsü** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Zorunlu Goal incelemesi](../assets/features/07_goal.svg) | **Zorunlu Goal incelemesi** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware çift hat](../assets/features/08_middleware.svg) | **Middleware çift hat** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Kalıcılık / interrupt / Store](../assets/features/09_persistence.svg) | **Kalıcılık / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Yeniden deneme ve fallback](../assets/features/10_retry_fallback.svg) | **Yeniden deneme ve fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness index](../en/harness/index.md) |
| ![Çağrı sınırları](../assets/features/11_call_limits.svg) | **Çağrı sınırları** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness index](../en/harness/index.md) |
| ![Özet ve bağlam düzenleme](../assets/features/12_context.svg) | **Özet ve bağlam düzenleme** | [`12_context.py`](../../examples/features/12_context.py) | [harness index](../en/harness/index.md) |
| ![HITL onayı](../assets/features/13_hitl.svg) | **HITL onayı** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII redaksiyonu](../assets/features/14_pii.svg) | **PII redaksiyonu** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo planlama](../assets/features/15_todo.svg) | **Todo planlama** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Araç arama ve seçme](../assets/features/16_tool_search.svg) | **Araç arama ve seçme** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Alt ajanlar](../assets/features/17_subagent.svg) | **Alt ajanlar** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Dosya sistemi ve arama](../assets/features/19_filesystem.svg) | **Dosya sistemi ve arama** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Uzun dönem hafıza](../assets/features/20_memory.svg) | **Uzun dönem hafıza** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell komutları](../assets/features/21_shell.svg) | **Shell komutları** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP adaptörü](../assets/features/22_mcp.svg) | **MCP adaptörü** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI uyumlu sağlayıcı](../assets/features/23_providers.svg) | **OpenAI uyumlu sağlayıcı** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness fabrikası](../assets/features/24_harness_factory.svg) | **Harness fabrikası** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct döngüsü ve middleware çift hat: hook'lar nerede yaşar

```mermaid
flowchart TB
    BA["before_agent (düğüm hattı)"] --> BM["before_model (düğüm hattı)"]
    BM --> WM["wrap_model_call (sarmal hat, dıştan içe)"]
    WM --> MO["model çağrısı"]
    MO --> AM["after_model (düğüm hattı, ters sırada)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → Tool Node dağıtımı"]
    WT --> BM
    AM -->|"tool_calls yok"| GO["Goal incelemesi"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (düğüm hattı)"]
```

- **Düğüm hattı** (before/after agent·model): grafik adımları stream'de gözlemlenebilir
  ve kalıcıdır; durum / geçmiş yeniden yazımları için uygundur (ör. `Summarization`,
  arka plan shell sonucu doldurma).
- **Sarmal hat** (wrap model/tool): ek grafik düğümü yok; tekil çağrıları sarar;
  yeniden deneme / fallback / redaksiyon / onay yakalama için uygundur.
- Salt sarmal middleware **sıfır** grafik düğümü maliyetindedir; düğüm hattı
  düğümleri yalnızca geçersiz kılınan hook'lar için derlenir.

## Hızlı başlangıç

Çevrimdışı, anahtarsız (CI / yerel doğrulama, `FakeChatModel` tekrarı ile):

```bash
uv sync && uv run python examples/quickstart.py
```

Gerçek model (kimlik bilgileri açıkça geçirilir; ortam değişkenleri asla okunmaz):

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
print(agent.invoke({"messages": [{"role": "user", "content": "Pekin havası?"}]}))
```

Diğer çalıştırılabilir örnekler: [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(PII / todo / araç arama / HITL / özet / sınırlar çevrimdışı turu) ve
[`examples/features/`](../../examples/features) altında 24 özellik demosu.

## Giriş maliyeti ne kadar düşük

- **Kurulum**: Python ≥ 3.11; temel bağımlılıklar yalnızca `freegraph` / `pydantic` /
  `httpx` / `anyio` (sıfır vendor SDK, sıfır LangChain bağımlılığı). PyPI şu an `0.0.1`
  yer tutucuyu barındırıyor; yetenek sürümü `0.1.1` olarak yayınlandı (0.1.0 yank edildi).
- **Yol**: bir örneği okuyun (10 satır) → gerçek modele geçin → ihtiyaç duydukça
  middleware ekleyin; kaynak kodu okumadan da mümkün (README + `COMPAT.md` +
  örnekler tüm yüzeydir).
- **AI destekli kodlamaya uygun**: LangChain v1 ile hizalı adlandırma, tek giriş
  noktası `create_agent`, kendi kendisini açıklayan hatalar; farklılaşma testleri
  örtüşen davranışı çapalıyor, bu yüzden AI üretimi LangChain tarzı kod genellikle
  doğrudan çalışır.

## Kırmızı çizgiler (CI ile güvenceli)

- Bağımlılık kapanımı `langchain*` / `langgraph*` / `langsmith*` / `deepagents`
  içermez (kapanım taraması + yalıtılmış venv import geçidi);
- ortam değişkeni okuma yok, aktif dışa çıkış yok, yerleşik telemetri yok; tehlikeli
  yetenekler açık yetkilendirme gerektirir (sıfır-egress socket geçidi + kaynak kodu
  politikası taraması);
- harici (LangChain ailesi) ileti / araç nesneleri taşınmaz; önce dönüştürün;
- bağımsız uygulama: LangChain ailesi ticari marka / logo / resmi metin yok.

## Kullanıcı belgeleri (docs/)

Tam giriş: **[`docs/index.md`](../en/index.md)** (Overview + tam içindekiler). Yolunuzu
seçin:

| Siz… | Yol |
|---|---|
| freechain'i ilk kez duyuyorsunuz | [Quickstart](../en/quickstart.md) (5 dakika çevrimdışı + gerçek model) |
| adoptasyonu değerlendiriyorsunuz | [Felsefe](../en/philosophy.md) → yukarıdaki özellik tablosu → [COMPAT.md](../../COMPAT.md) |
| kod yazıyor ve yetenek arıyorsunuz | concepts / harness / provider bölümleri (tablodaki bağlantılar); her özellik için çevrimdışı demo: [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| LangChain'den göç ediyorsunuz | [göç kılavuzu](../en/migration.md) |
| test yazıyor / hata ayıklıyorsunuz | [testler ve çevrimdışı kabul](../en/testing.md) |

### Depodaki diğer belgeler

| Dosya | İçerik |
|---|---|
| [`docs/readme/`](.) | çevrilmiş README'ler (bu dosya dahil) |
| [`AGENTS.md`](../../AGENTS.md) | anayasal düzeyde geliştirme kılavuzu (100 doğrulanmış karar) |
| [`COMPAT.md`](../../COMPAT.md) | LangChain kavram matrisi (SAME / STRICTER / DIFF / DEFERRED) + farklılaşma taban çizgisi |
| [`CHANGELOG.md`](../../CHANGELOG.md) | sürüm geçmişi |
| [`RELEASING.md`](../../RELEASING.md) | yayın runbook'u (Release → PyPI otomatik yayın) |
| [`harness/weekly/`](../../harness/weekly) | haftalık ilerleme raporları |
| [`examples/`](../../examples) | çalıştırılabilir örnekler (çevrimdışı) |

## Yol haritası

- **M1 ✅**: dikey dilim olarak minimal ReAct gövdesi;
- **M2 ✅**: sağlayıcı katmanı ve yapılandırılmış çıktı (live smoke dahil);
- **M3 ✅**: middleware ve harness seti + gerçek ortam E2E;
- **M4 (sürüyor)**: uyumluluk, belgeler ve yayın hazırlığı — kamu sözleşmesi dondurma
  (onaylandı), CHANGELOG, 0.1.1 yayını (0.1.0 yank edildi) ve geçit incelemesi.

**Tarihi not (Q94)**: PyPI `0.0.1` bir **ad ayırma yer tutucudur**
(`import freechain` yalnızca sürüm numarası döndürür). Yetenek artık mevcut; yer
tutucu kayıt olarak korunur ve doğruluk kaynağı yukarıdaki ana dallır.

License: MIT

![freechain star history](../assets/star-history.svg)
