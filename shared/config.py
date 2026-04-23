import os

CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.environ.get("CF_API_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
AZURE_OPENAI_API_KEY = os.environ.get("AZURE_OPENAI_API_KEY", "")
AZURE_OPENAI_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
AZURE_OPENAI_DEPLOYMENT_NAME = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME", "")
AZURE_OPENAI_API_VERSION = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")
LLM_PROVIDERS = [p.strip() for p in os.environ.get("LLM_PROVIDERS", "cloudflare").split(",")]

IMAP_HOST = os.environ.get("IMAP_HOST", "")
IMAP_PORT = int(os.environ.get("IMAP_PORT", "993"))
IMAP_USER = os.environ.get("IMAP_USER", "")
IMAP_PASS = os.environ.get("IMAP_PASS", "")
SPAM_FOLDER = os.environ.get("SPAM_FOLDER", "Spam-AI")
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "10"))
BATCH_DELAY = int(os.environ.get("BATCH_DELAY", "2"))
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
TZ = os.environ.get("TZ", "Europe/Prague")
