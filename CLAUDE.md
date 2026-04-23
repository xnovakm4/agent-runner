# Multi-Agent Runner – Project Spec

## Kontext & cíl

Homelab projekt: jeden Docker kontejner běžící v Portaineru, který hostuje více mini-agentů.
Každý agent řeší specifický task autonomně podle svého schedule.
LLM inference jde přes **Cloudflare Workers AI REST API** (free tier, žádné lokální GPU).

---

## Architektura

```
agent-runner/
├── CLAUDE.md
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── main.py                  ← APScheduler entry point, auto-discovery agentů
├── shared/
│   ├── __init__.py
│   ├── llm.py               ← multi-provider LLM wrapper s fallbackem
│   ├── imap_client.py       ← IMAP utility (sdílené napříč agenty)
│   └── config.py            ← načítání env proměnných
└── agents/
    ├── __init__.py
    ├── spam_cleaner.py      ← první agent (viz níže)
    └── ...                  ← další agenti přibývají sem
```

### Princip přidání nového agenta

Každý agent je jeden `.py` soubor v `agents/`. Musí implementovat:

```python
def run():
    """Hlavní logika agenta."""
    pass

def register(scheduler):
    """Zaregistruje job do APScheduleru."""
    scheduler.add_job(run, "interval", minutes=30, id="agent_name")
```

`main.py` automaticky discoveryuje všechny moduly v `agents/` a volá jejich `register()`.

---

## LLM Provider

### Primární: Cloudflare Workers AI
- REST API: `https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{model}`
- Auth: Bearer token (`CF_API_TOKEN`)
- Free tier: 10 000 Neuronů/den, reset každý den 00:00 UTC
- Preferovaný model pro klasifikaci: `@cf/meta/llama-3.3-70b-instruct-fp8-fast`
- Lehčí alternativa: `@cf/mistralai/mistral-7b-instruct-v0.2`

### Fallback providers (v pořadí)
1. Cloudflare Workers AI
2. Azure OpenAI (Enterprise, velmi stabilní)
3. Google Gemini API (free tier, `gemini-2.0-flash`)
4. Anthropic API (Claude Haiku – placený, jen jako poslední záchrana)

### Konfigurace priority
Env proměnná `LLM_PROVIDERS=cloudflare,azure,gemini,anthropic` určuje pořadí.
`shared/llm.py` prochází providery dokud jeden neuspěje.

---

## Sdílené utility

### `shared/llm.py`
```python
def classify(prompt: str) -> str:
    """Hlavní funkce – projde providery dle LLM_PROVIDERS env."""
    ...
```

Každý provider implementuje stejný interface: přijme string prompt, vrátí string odpověď.
Pro JSON odpovědi: prompt explicitně požaduje JSON, wrapper stripne markdown fences před parsováním.

### `shared/imap_client.py`
```python
def connect() -> imaplib.IMAP4_SSL:
    """Připojí se k IMAP serveru z env proměnných."""
    ...

def ensure_folder(mail, folder: str):
    """Vytvoří složku pokud neexistuje."""
    ...
```

---

## První agent: spam_cleaner

**Soubor:** `agents/spam_cleaner.py`  
**Schedule:** každých 5 minut  
**Funkce:** přečte nové nepřečtené emaily z INBOX, klasifikuje je přes LLM, SPAM přesune do definované složky

### Logika
1. Připojit se přes IMAP
2. Načíst max `BATCH_SIZE` nepřečtených emailů (default 5)
3. Pro každý email extrahovat: `From`, `Subject`, prvních 400 znaků body
4. Poslat **jeden LLM call** pro celý batch (úspora tokenů!)
5. LLM vrátí JSON array s verdikty
6. SPAM emaily přesunout do `SPAM_FOLDER`

### Klasifikační prompt – klíčová pravidla
- **SPAM:** hromadný marketing, newslettery bez přihlášení, obecné nabídky, cold sales
- **KEEP:** potvrzení objednávek, tracking zásilek, přímá osobní komunikace, faktury, bezpečnostní notifikace
- **Při pochybnostech → KEEP** (false positive je horší než false negative)

### Prompt formát (batch)
```
Classify these emails as SPAM or KEEP.
[0] FROM: ... SUBJECT: ... PREVIEW: ...
[1] FROM: ... SUBJECT: ... PREVIEW: ...
...
Respond ONLY with JSON array: [{"index": 0, "verdict": "SPAM", "reason": "..."}, ...]
```

---

## Environment proměnné

| Proměnná | Popis | Default |
|---|---|---|
| `CF_ACCOUNT_ID` | Cloudflare Account ID | required |
| `CF_API_TOKEN` | Cloudflare API token (Workers AI permissions) | required |
| `GEMINI_API_KEY` | Google Gemini API key | optional |
| `ANTHROPIC_API_KEY` | Anthropic API key | optional |
| `AZURE_OPENAI_API_KEY` | Azure API klíč | optional |
| `AZURE_OPENAI_ENDPOINT` | Azure endpoint URI | optional |
| `AZURE_OPENAI_DEPLOYMENT_NAME` | Jméno OpenAI deploymentu v Azure | optional |
| `AZURE_OPENAI_API_VERSION` | Verze Azure OpenAI API (např. 2024-12-01-preview) | optional |
| `LLM_PROVIDERS` | Pořadí providerů oddělené čárkou | `cloudflare` |
| `IMAP_HOST` | IMAP server hostname | required |
| `IMAP_USER` | IMAP login | required |
| `IMAP_PASS` | IMAP heslo | required |
| `SPAM_FOLDER` | Cílová složka pro spam | `Spam-AI` |
| `BATCH_SIZE` | Max emailů zpracovaných v jedné dávce | `5` |
| `BATCH_DELAY` | Prodleva v sekundách mezi zpracováním jednotlivých dávek | `2` |
| `DRY_RUN` | Pokud `true`, jen loguje, nepřesouvá | `false` |
| `TZ` | Časová zóna pro scheduler | `Europe/Prague` |

---

## Docker

### Dockerfile požadavky
- Base image: `python:3.12-slim`
- Žádný cron daemon – scheduler běží přímo v Pythonu přes APScheduler (`BlockingScheduler`)
- Restart policy: `unless-stopped`

### docker-compose.yml
- Env proměnné načítané z `.env` souboru
- Agenti jsou includováni přímo do Docker image (baked-in při buildu přes `COPY agents/ ./agents/`)
- Volume mount `./logs:/app/logs` pro persistentní logy
- Volume mount `./data:/app/data` pro persistentní stav agentů (nesmazat mezi restarty!)

---

## Coding conventions

- Python 3.12
- Závislosti pouze: `anthropic`, `apscheduler`, `requests`, `google-generativeai` (pro Gemini)
- Logování přes `print` s prefixem `[agent_name]` – jednoduché, žádný logging framework
- Každý agent je samostatný, nezávislý modul – nesdílí stav s ostatními agenty
- Error handling: výjimky v agentu nesmí shodit celý scheduler – každý `run()` obalený try/except

---

## Co zatím NENÍ implementováno (backlog)

- Web UI / status endpoint (FastAPI `/status` se stavem posledních runů)
- Sdílená SQLite DB pro logování spotřeby tokenů a výsledků
- Alerting přes Ntfy/Gotify
- Dry-run mode pro testování bez side-effectů

---

## Jak začít v Claude Code

```bash
# 1. Vytvoř strukturu projektu
mkdir -p agent-runner/{shared,agents,logs}
cd agent-runner

# 2. Claude Code může rovnou implementovat:
# - main.py (scheduler s auto-discovery)
# - shared/llm.py (multi-provider wrapper)
# - shared/imap_client.py
# - shared/config.py
# - agents/spam_cleaner.py
# - Dockerfile + docker-compose.yml + requirements.txt
```

**Doporučený první prompt pro Claude Code:**
> "Implement the multi-agent runner as described in CLAUDE.md. Start with the full project structure, then implement all shared utilities and the spam_cleaner agent. Make sure DRY_RUN mode works for safe testing."
