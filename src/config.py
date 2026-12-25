"""Settings, read from environment variables. See .env.example."""
import os


def _list(name, default):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


# Base URL of the server started by Notebooks/kaggle_server_run.ipynb.
MODEL_URL = os.getenv("SUMMARIQ_MODEL_URL", "").rstrip("/")

# Any OpenAI-compatible chat API.
LLM_URL = os.getenv("SUMMARIQ_LLM_URL", "").rstrip("/")
LLM_API_KEY = os.getenv("SUMMARIQ_LLM_API_KEY", "")
LLM_MODEL = os.getenv("SUMMARIQ_LLM_MODEL", "")
LLM_TIMEOUT = float(os.getenv("SUMMARIQ_LLM_TIMEOUT", "180"))
LLM_MAX_CHARS = int(os.getenv("SUMMARIQ_LLM_MAX_CHARS", "120000"))

# "llm"; "remote" calls T5 at MODEL_URL; "local" runs T5 in this process.
CHOSEN_BACKEND = os.getenv("SUMMARIQ_BACKEND", "")
BACKEND = CHOSEN_BACKEND or (
    "llm" if LLM_API_KEY else "remote" if MODEL_URL else "local"
)
MODEL_NAME = os.getenv("SUMMARIQ_MODEL_NAME", "google-t5/t5-small")
MODEL_TIMEOUT = float(os.getenv("SUMMARIQ_MODEL_TIMEOUT", "60"))

MAX_UPLOAD_MB = int(os.getenv("SUMMARIQ_MAX_UPLOAD_MB", "20"))
# Seconds to read one PDF, OCR included. LaTeX never gets more than 30.
PARSE_TIMEOUT = float(os.getenv("SUMMARIQ_PARSE_TIMEOUT", "120"))
# Other websites that may call the API. The page itself does not need it.
CORS_ORIGINS = _list("SUMMARIQ_CORS_ORIGINS", "")
# On hosts that lose their files, feedback goes here instead of into the database.
FEEDBACK_URL = os.getenv("SUMMARIQ_FEEDBACK_URL", "")

# Characters in one feedback message.
MAX_NAME = 100
MAX_COMMENTS = 5000

DB_PATH = os.getenv("SUMMARIQ_DB_PATH", "data/summariq.db")
# New papers per day, for all visitors together. Cached papers do not count.
DAILY_LIMIT = int(os.getenv("SUMMARIQ_DAILY_LIMIT", "50"))
# The same for new comparisons. They need no language model, only time and arXiv.
COMPARE_LIMIT = int(os.getenv("SUMMARIQ_COMPARE_LIMIT", "200"))
# New papers and comparisons per day for one visitor, so that nobody uses up the rest.
VISITOR_LIMIT = int(os.getenv("SUMMARIQ_VISITOR_LIMIT", "20"))
