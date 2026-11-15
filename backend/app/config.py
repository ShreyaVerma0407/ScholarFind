"""Central configuration for ScholarFind."""

from pathlib import Path

APP_NAME = "ScholarFind"
APP_VERSION = "0.2.0"

# ---------- Paths ----------
BASE_DIR = Path(__file__).resolve().parent.parent      # .../ScholarFind/backend
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "scholarfind.db"

# ---------- arXiv API ----------
ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_DELAY_SECONDS = 3.0      # arXiv asks for at most 1 request every 3 seconds
PAGE_SIZE = 100                # papers requested per API call
REQUEST_TIMEOUT = 30           # seconds
MAX_RETRIES = 3

# arXiv asks clients to identify themselves. Put YOUR email below.
USER_AGENT = "ScholarFind/1.0 (college IRM project; mailto:your-email@example.com)"

# Categories collected for the project (code -> readable name)
SUPPORTED_CATEGORIES = {
    "cs.AI": "Artificial Intelligence",
    "cs.LG": "Machine Learning",
    "cs.CV": "Computer Vision",
    "cs.CL": "Natural Language Processing",
    "cs.IR": "Information Retrieval",
}

# ---------- Frontend (Vite dev server) ----------
FRONTEND_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]