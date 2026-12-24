# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **Zéro compte · zéro license key · zéro egress actif · zéro dépendance LangChain**
> — Un framework d'agents au-dessus du runtime de graphes freegraph : écrivez des
> agents qui utilisent des outils, peuvent être suspendus pour approbation et
> persistés & rejoués, en quelques dizaines de lignes de Python.

![freechain badges](../assets/badges.svg)

**Français** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**Statut** : M1–M4 et le tour de docs anglais terminés ; première version capacité **0.1.1** publiée (remplace la 0.1.0 yankée).

> **Notice d'implémentation indépendante** : freechain est une **implémentation
> entièrement indépendante**, sans lien ni recommandation de LangChain Inc. Les noms
> LangChain / LangSmith / LangGraph n'apparaissent qu'à titre de comparaison
> descriptive (APIs aux mêmes noms pour faciliter la migration) ; la matrice
> symbole par symbole se trouve dans [`COMPAT.md`](../../COMPAT.md).

```mermaid
flowchart LR
    U["Votre code / agent IA"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["couche framework freechain"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["nœud modèle"] -->|"tool_calls"| T["Tool Node exécute les outils"]
            T -->|"ToolMessage en retour"| M
            M -->|"pas de tool_calls"| G["revue Goal (limite idle)"]
            G -->|"continue"| M
        end
        MW["Middleware double piste<br/>before/after agent·model (piste nœud)<br/>wrap model/tool (piste wrapper)"] -.transversal.-> LOOP
    end
    LOOP --> FG["runtime freegraph<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>compatible OpenAI · zéro SDK vendor"]
```

## Que pouvez-vous construire avec

| Vous voulez construire… | freechain vous offre… |
|---|---|
| agent coding / ops (outils, shell, lecture/écriture fichiers) | `create_agent` + contrat `Tool` ouvert + middleware Shell / Filesystem / Skills |
| agent support / assistant interne (approbation des opérations sensibles, masquage PII, résumé, mémoire inter-sessions) | middleware `HumanInTheLoop` / `PII` / `Summarization` / `Memory` |
| automatisation multi-étapes / RPA (retries, fallback, limites d'appels, interruption & reprise) | middleware `Retry` / `Fallback` / `CallLimit` + interrupt / checkpoint freegraph |
| agent avec un catalogue d'outils énorme | `ToolSearch` (BM25 lazy loading) / `LLMToolSelector` (choix par LLM) |
| collaboration multi-agents (délégation vers sous-agents) | `SubAgentMiddleware` (sous-agents isolés + chemin async natif) |
| migration depuis LangChain | API cœur aux mêmes noms + [`COMPAT.md`](../../COMPAT.md) + 39 scénarios de différence |

## En 30 secondes : un diagramme

Le diagramme ci-dessus est toute l'architecture : **vous ne facez qu'à
`create_agent`** ; modèle et outils alternent dans la boucle ReAct ; le plugin Goal
révise à la limite idle si l'objectif est vraiment atteint ; le middleware traverse
via six types de hooks ; en dessous, freegraph fournit état / routage / persistance /
interruption / streaming ; à droite, le provider OpenAI-compatible sans SDK vendor.

## Aperçu des fonctions (fonction – démo – doc, un-à-un)

> Chaque fonction a trois portes : une **illustration** (voir), un **script de démo
> hors ligne** (exécuter), un **chapitre de doc** (comprendre). Tout exécuter :
> `uv run python examples/features/run_all.py` (24/24 hors ligne, sans clé, sans
> réseau). Les illustrations sont produites par le générateur sans dépendance
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py). Les chapitres
> de doc sont actuellement en chinois ; une passe anglaise est planifiée.

| Illustration | Fonction | Démo | Doc |
|---|---|---|---|
| ![Messages & réducteurs](../assets/features/01_messages.svg) | **Messages & réducteurs** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![Système d'outils](../assets/features/02_tools.svg) | **Système d'outils** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![Contrat modèle](../assets/features/03_models.svg) | **Contrat modèle** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![Sortie structurée](../assets/features/04_structured_output.svg) | **Sortie structurée** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![Streaming](../assets/features/05_streaming.svg) | **Streaming** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent & boucle ReAct](../assets/features/06_agents.svg) | **Agent & boucle ReAct** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Revue Goal obligatoire](../assets/features/07_goal.svg) | **Revue Goal obligatoire** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware double piste](../assets/features/08_middleware.svg) | **Middleware double piste** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![Persistance / interrupt / Store](../assets/features/09_persistence.svg) | **Persistance / interrupt / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![Retry & fallback](../assets/features/10_retry_fallback.svg) | **Retry & fallback** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [index harness](../en/harness/index.md) |
| ![Limites d'appels](../assets/features/11_call_limits.svg) | **Limites d'appels** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [index harness](../en/harness/index.md) |
| ![Résumé & édition de contexte](../assets/features/12_context.svg) | **Résumé & édition de contexte** | [`12_context.py`](../../examples/features/12_context.py) | [index harness](../en/harness/index.md) |
| ![Approbation HITL](../assets/features/13_hitl.svg) | **Approbation HITL** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![Masquage PII](../assets/features/14_pii.svg) | **Masquage PII** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Planification Todo](../assets/features/15_todo.svg) | **Planification Todo** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![Recherche & choix d'outils](../assets/features/16_tool_search.svg) | **Recherche & choix d'outils** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![Sous-agents](../assets/features/17_subagent.svg) | **Sous-agents** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills](../assets/features/18_skills.svg) | **Skills** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![Système de fichiers & recherche](../assets/features/19_filesystem.svg) | **Système de fichiers & recherche** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![Mémoire long terme](../assets/features/20_memory.svg) | **Mémoire long terme** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Commandes Shell](../assets/features/21_shell.svg) | **Commandes Shell** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![Adaptateur MCP](../assets/features/22_mcp.svg) | **Adaptateur MCP** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![Provider OpenAI-compatible](../assets/features/23_providers.svg) | **Provider OpenAI-compatible** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Usine à harness](../assets/features/24_harness_factory.svg) | **Usine à harness** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## Boucle ReAct & double piste middleware : où vivent les hooks

```mermaid
flowchart TB
    BA["before_agent (piste nœud)"] --> BM["before_model (piste nœud)"]
    BM --> WM["wrap_model_call (piste wrapper, extérieur→intérieur)"]
    WM --> MO["appel modèle"]
    MO --> AM["after_model (piste nœud, ordre inverse)"]
    AM -->|"tool_calls"| WT["wrap_tool_call → dispatch Tool Node"]
    WT --> BM
    AM -->|"pas de tool_calls"| GO["revue Goal"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent (piste nœud)"]
```

- **Piste nœud** (before/after agent·model) : étapes explicites du graphe, visibles
  dans le stream et persistées ; adaptée aux réécritures d'état / d'historique (ex.
  `Summarization`, remplissage des résultats shell en arrière-plan).
- **Piste wrapper** (wrap model/tool) : aucun nœud supplémentaire ; encapsule les
  appels unitaires ; adaptée aux retries / fallback / masquage / interception.
- Le middleware purement wrapper coûte **zéro** nœud graphe ; les nœuds de piste
  nœud sont compilés à la demande (seuls les hooks surchargés).

## Démarrage rapide

Hors ligne, sans clé (CI / vérification locale avec replay `FakeChatModel`) :

```bash
uv sync && uv run python examples/quickstart.py
```

Vrai modèle (identifiants passés explicitement ; les variables d'environnement ne
sont jamais lues) :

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
print(agent.invoke({"messages": [{"role": "user", "content": "Météo à Pékin ?"}]}))
```

Plus d'exemples exécutables : [`examples/middleware_tour.py`](../../examples/middleware_tour.py)
(tour hors ligne de PII / todo / recherche d'outils / HITL / résumé / limites) et 24
démos de fonctions sous [`examples/features/`](../../examples/features).

## Quel est le coût d'entrée

- **Installation** : Python ≥ 3.11 ; dépendances de base uniquement `freegraph` /
  `pydantic` / `httpx` / `anyio` (zéro SDK vendor, zéro dépendance LangChain). PyPI
  héberge actuellement le placeholder `0.0.1` ; la version capacité suivra en
  `0.1.1` (la 0.1.0 a été yankée).
- **Parcours** : lire un exemple (10 lignes) → brancher un vrai modèle → attacher du
  middleware au besoin ; possible sans lire le code source (README + `COMPAT.md` +
  exemples = toute la surface).
- **Friendly au codage assisté par IA** : nommage aligné sur LangChain v1, point
  d'entrée unique `create_agent`, erreurs explicites ; les tests de différence ancrent
  le comportement chevauchant, donc le code généré par IA au style LangChain fonctionne
  généralement tel quel.

## Lignes rouges (garde-fous CI)

- La clôture de dépendances ne contient pas `langchain*` / `langgraph*` / `langsmith*`
  / `deepagents` (scan de clôture + gate d'import venv isolé) ;
- aucune lecture de variables d'environnement, aucun egress actif, aucune télémétrie
  intégrée ; les capacités dangereuses exigent une autorisation explicite (gate
  socket zéro-egress + scan de policy source) ;
- aucun objet message / outil externe (famille LangChain) transporté ; convertir
  d'abord ;
- implémentation indépendante : aucune marque / logo / texte officiel LangChain.

## Documentation utilisateur (docs/)

Entrée complète : **[`docs/index.md`](../en/index.md)** (Overview + table des matières).
Choisissez votre parcours :

| Vous êtes… | Parcours |
|---|---|
| découvrez freechain | [Quickstart](../en/quickstart.md) (5 minutes hors ligne + vrai modèle) |
| évaluez l'adoption | [Philosophie](../en/philosophy.md) → tableau des fonctions ci-dessus → [COMPAT.md](../../COMPAT.md) |
| écrivez du code, cherchez une capacité | chapitres concepts / harness / provider (liens dans le tableau) ; démo hors ligne par fonction : [`examples/features/run_all.py`](../../examples/features/run_all.py) |
| migrez depuis LangChain | [guide de migration](../en/migration.md) |
| écrivez des tests / déboguez | [tests & recette hors ligne](../en/testing.md) |

### Autres documents du dépôt

| Fichier | Contenu |
|---|---|
| [`docs/readme/`](.) | README traduits (y compris ce fichier) |
| [`AGENTS.md`](../../AGENTS.md) | guide de développement constitutionnel (100 décisions confirmées) |
| [`COMPAT.md`](../../COMPAT.md) | matrice des concepts LangChain (SAME / STRICTER / DIFF / DEFERRED) + baseline de différence |
| [`CHANGELOG.md`](../../CHANGELOG.md) | historique des versions |
| [`RELEASING.md`](../../RELEASING.md) | runbook de publication (Release → PyPI auto-publish) |
| [`harness/weekly/`](../../harness/weekly) | rapports hebdomadaires |
| [`examples/`](../../examples) | exemples exécutables (hors ligne) |

## Roadmap

- **M1 ✅** : tronc ReAct minimal en tranche verticale ;
- **M2 ✅** : couche provider & sortie structurée (y compris smoke live) ;
- **M3 ✅** : suite middleware & harness + E2E environnement réel ;
- **M4 (en cours)** : compatibilité, doc & préparation de publication — gel du
  contrat public (approuvé), CHANGELOG, publication 0.1.1 (0.1.0 yankée) & revue des gates.

**Note historique (Q94)** : PyPI `0.0.1` est un **placeholder de réservation de
nom** (`import freechain` ne renvoie que le numéro de version). La capacité existe
désormais ; le placeholder est conservé comme enregistrement, la vérité étant la
branche principale ci-dessus.

License: MIT

![freechain star history](../assets/star-history.svg)
