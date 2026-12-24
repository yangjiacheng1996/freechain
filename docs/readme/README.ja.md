# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **アカウント不要 · ライセンスキー不要 · 能動的外部通信なし · LangChain 依存なし**
> — freegraph のグラフランタイム上に構築されたエージェントフレームワーク。
> ツールを使い、承認のために一時停止でき、永続化・再生可能なエージェントを
> 数十行の Python で記述します。

![freechain badges](../assets/badges.svg)

**日本語** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**状態**：M1–M4 と英語ドキュメントラウンド完了；最初の能力バージョン **0.1.1** を公開（yank 済み 0.1.0 を置き換え）。

> **独立実装宣言**：freechain は**完全な独立実装**であり、LangChain Inc. の製品では
> なく、同社との関係も推薦もありません。LangChain / LangSmith / LangGraph などの名称は
> 記述的な対照（同名 API による移行容易性）のためにのみ使用します。符号単位の
> 対照矩阵は [`COMPAT.md`](../../COMPAT.md) を参照してください。

```mermaid
flowchart LR
    U["あなたのコード / AI エージェント"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain フレームワーク層"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["モデルノード"] -->|"tool_calls"| T["Tool Node がツール実行"]
            T -->|"ToolMessage 補充"| M
            M -->|"tool_calls なし"| G["Goal レビュー（アイドル境界）"]
            G -->|"continue"| M
        end
        MW["Middleware デュアルトラック<br/>before/after agent·model（ノードトラック）<br/>wrap model/tool（ラッパートラック）"] -.横断.-> LOOP
    end
    LOOP --> FG["freegraph ランタイム<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI 互換 · ベンダー SDK ゼロ"]
```

##できること

| 作りたいもの… | freechain が提供するもの… |
|---|---|
| コーディング / 運用エージェント（ツール・shell・ファイル読み書き） | `create_agent` + 開かれた `Tool` 契約 + Shell / Filesystem / Skills ミドルウェア |
| カスタマーサポート / 社内アシスタント（機微操作の承認、PII マスキング、要約、セッション跨ぎ記憶） | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` ミドルウェア |
| 多ステップ自動化 / RPA（再試行・フォールバック・呼び出し上限・中断再開） | `Retry` / `Fallback` / `CallLimit` ミドルウェア + freegraph interrupt / checkpoint |
| ツール Catalog が巨大なエージェント（コンテキストに収まらない） | `ToolSearch`（BM25 遅延ロード）/ `LLMToolSelector`（LLM が選択） |
| マルチエージェント協調（メインエージェントがサブエージェントへ委譲） | `SubAgentMiddleware`（隔離サブエージェント + ネイティブ非同期パス） |
| LangChain からの移行 | v1 と同名の核心 API + [`COMPAT.md`](../../COMPAT.md) 符号対照 + 39 の差分シナリオ |

## 30 秒で分かる：1 枚の図
上の図が全体像です。**あなたが向かうのは `create_agent` だけ**です。モデルとツールは
ReAct ループで往復し、Goal プラグインはアイドル境界で「目標は本当に達成されたか」
を強制レビューします。ミドルウェアは 6 種類のフックで横断的に注入されます。
状態 / ルーティング / 永続化 / 中断 / ストリーミングは freegraph の領域です。
右はベンダー SDK ゼロの OpenAI 互換プロバイダです。
右はベンダー SDK ゼロの OpenAI 互換プロバイダです。

## 機能一覧（機能 – demo 証明 – ドキュメント の一一対応）

> 各機能には 3 つの入口：**イラスト**（見る）、**オフライン demo スクリプト**（動かして
> 理解する）、**ドキュメント章**（深く理解する）。一括実行：
> `uv run python examples/features/run_all.py`（24/24 オフライン・キー不要・通信なし）。
> イラストは依存ゼロの生成器 [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py)
> が出力します。ドキュメント章は現在中国語簡体字です；英語版は計画中です。

| イラスト | 機能 | demo 証明 | ドキュメント |
|---|---|---|---|
| ![メッセージとリデューサ](../assets/features/01_messages.svg) | **メッセージとリデューサ** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![ツールシステム](../assets/features/02_tools.svg) | **ツールシステム** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![モデル契約](../assets/features/03_models.svg) | **モデル契約** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![構造化出力](../assets/features/04_structured_output.svg) | **構造化出力** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![ストリーミング](../assets/features/05_streaming.svg) | **ストリーミング** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![エージェントと ReAct ループ](../assets/features/06_agents.svg) | **エージェントと ReAct ループ** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Goal 強制レビュー](../assets/features/07_goal.svg) | **Goal 強制レビュー** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware デュアルトラック](../assets/features/08_middleware.svg) | **Middleware デュアルトラック** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![永続化 / 中断 / Store](../assets/features/09_persistence.svg) | **永続化 / 中断 / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![再試行とフォールバック](../assets/features/10_retry_fallback.svg) | **再試行とフォールバック** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness 一覧](../en/harness/index.md) |
| ![呼び出し上限](../assets/features/11_call_limits.svg) | **呼び出し上限** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness 一覧](../en/harness/index.md) |
| ![要約とコンテキスト編集](../assets/features/12_context.svg) | **要約とコンテキスト編集** | [`12_context.py`](../../examples/features/12_context.py) | [harness 一覧](../en/harness/index.md) |
| ![HITL 承認](../assets/features/13_hitl.svg) | **HITL 承認** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII マスキング](../assets/features/14_pii.svg) | **PII マスキング** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo 計画](../assets/features/15_todo.svg) | **Todo 計画** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![ツール検索と選択](../assets/features/16_tool_search.svg) | **ツール検索と選択** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![サブエージェント](../assets/features/17_subagent.svg) | **サブエージェント** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills スキル](../assets/features/18_skills.svg) | **Skills スキル** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![ファイルシステムと検索](../assets/features/19_filesystem.svg) | **ファイルシステムと検索** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![長期記憶](../assets/features/20_memory.svg) | **長期記憶** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell コマンド](../assets/features/21_shell.svg) | **Shell コマンド** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP アダプタ](../assets/features/22_mcp.svg) | **MCP アダプタ** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI 互換プロバイダ](../assets/features/23_providers.svg) | **OpenAI 互換プロバイダ** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness ファクトリ](../assets/features/24_harness_factory.svg) | **Harness ファクトリ** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct ループと middleware デュアルトラック：フックの位置

```mermaid
flowchart TB
    BA["before_agent（ノードトラック）"] --> BM["before_model（ノードトラック）"]
    BM --> WM["wrap_model_call（ラッパートラック、登録順外→内）"]
    WM --> MO["モデル呼び出し"]
    MO --> AM["after_model（ノードトラック、逆順）"]
    AM -->|"tool_calls あり"| WT["wrap_tool_call → Tool Node でディスパッチ"]
    WT --> BM
    AM -->|"tool_calls なし"| GO["Goal レビュー"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent（ノードトラック）"]
```

- **ノードトラック**（before/after agent·model）：グラフ実行順序に参加し、ストリーム
  観測と永続化が可能；状態 / 履歴の書き換え向き（`Summarization`、バックグラウンド
  shell 結果の補充など）。
- **ラッパートラック**（wrap model/tool）：グラフノードを増やさず単一呼び出しを
  ネスト；再試行 / フォールバック / マスキング / 承認インターセプト向き。
- ラッパーのみのミドルウェアは**グラフノードゼロ**；ノードトラックノードは必要時のみ
  コンパイル（オーバーライドされたフックのみ）。

## クイックスタート

オフライン・キー不要（CI / ローカル検証、`FakeChatModel` リプレイ）：

```bash
uv sync && uv run python examples/quickstart.py
```

実モデル（認証情報は明示的に渡す；環境変数は一切読まない）：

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
print(agent.invoke({"messages": [{"role": "user", "content": "北京の天気は？"}]}))
```

その他の実行可能例：[`examples/middleware_tour.py`](../../examples/middleware_tour.py)
（PII / todo / ツール検索 / HITL / 要約 / 上限のオフラインツアー）と
[`examples/features/`](../../examples/features) 配下の 24 個の特徴 demo。

## 導入コストはどれだけ低いか

- **インストール**：Python ≥ 3.11；基礎依存は `freegraph` / `pydantic` / `httpx` /
  `anyio` のみ（ベンダー SDK ゼロ、LangChain 依存ゼロ）。PyPI 現状は `0.0.1`
  プレースホルダ；能力バージョンは `0.1.1` としてリリース済み（0.1.0 は yank）。
- **学習パス**：1 つの例（10 行）を読む → 実モデルに差し替える → 必要に応じて
  ミドルウェアを付ける；ソースを読まなくても完了可能（本 README + `COMPAT.md` +
  例が全表面）。
- **AI 補助コーディングに友好**：LangChain v1 と揃えた命名、単一入口
  `create_agent`、自己説明可能なエラー；差分テストが上流との重複挙動を固定するため、
  AI 生成の LangChain スタイルコードはほぼそのまま動作します。

## レッドライン（CI ゲート化）

- 依存クロージャに `langchain*` / `langgraph*` / `langsmith*` / `deepagents` なし
  （クロージャスキャン + 隔離 venv インポートチェック）；
- 環境変数を読まない、能動的に外部通信しない、telemetry 内蔵なし；危険な能力は
  明示的承認が必要（ゼロ外部通信ソケットゲート + ソース静的スキャン）；
- 外部（LangChain 系）メッセージ / ツールオブジェクトをそのまま運ばない；まず
  freechain 型へ変換する；
- 独立実装であり、LangChain 系の商標 / ロゴ / 公式文案を使用しない。

## ユーザードキュメント（docs/）

完全な入口：**[`docs/index.md`](../en/index.md)**（Overview + 全目次）。あなたの立場から
パスを選んでください：

| あなたは… | パス |
|---|---|
| はじめて freechain を知る | [Quickstart](../en/quickstart.md)（5 分のオフライン + 実モデル実行） |
| 採用を評価している | [設計思想](../en/philosophy.md) → 本 README の機能マップ → [COMPAT.md](../../COMPAT.md) |
| コードを書いていて機能を調べる | 概念篇 / Harness 篇 / Provider 篇（上表の直リンク）；各機能にオフライン demo：[`examples/features/run_all.py`](../../examples/features/run_all.py) |
| LangChain から移行している | [移行ガイド](../en/migration.md) |
| テストを書く / トラブルシュート | [テストとオフライン受け入れ](../en/testing.md) |

### リポジトリのその他のドキュメント

| ファイル | 内容 |
|---|---|
| [`docs/readme/`](.) | 多言語 README（本ファイルを含む） |
| [`AGENTS.md`](../../AGENTS.md) | 憲法レベルの開発ガイド（100 の確認済み意思決定） |
| [`COMPAT.md`](../../COMPAT.md) | LangChain 概念対照（SAME / STRICTER / DIFF / DEFERRED）+ 差分ベースライン |
| [`CHANGELOG.md`](../../CHANGELOG.md) | バージョン履歴 |
| [`RELEASING.md`](../../RELEASING.md) | リリース手册（Releases → PyPI 自動公開） |
| [`harness/weekly/`](../../harness/weekly) | 週次進捗レポート |
| [`examples/`](../../examples) | 実行可能な例（オフライン） |

## ロードマップ

- **M1 ✅**：最小 ReAct トランクの縦スライス；
- **M2 ✅**：プロバイダ層と構造化出力（live スモーク含む）；
- **M3 ✅**：ミドルウェアと Harness 一式 + 実環境 E2E；
- **M4（進行中）**：互換・ドキュメント・リリース準備——公開契約凍結（承認済み）、
  CHANGELOG、0.1.1 リリース済み（0.1.0 は yank）とゲート再確認。

**歴史説明（Q94）**：PyPI の `0.0.1` は**名前予約プレースホルダ**です
（`import freechain` はバージョン番号のみ返す）。能力はすでに存在します；
プレースホルダ記録は保持され、現在の主ブランチの能力が上記のとおりです。

License: MIT

![freechain star history](../assets/star-history.svg)
