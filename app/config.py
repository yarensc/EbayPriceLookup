import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    ebay_client_id: str
    ebay_client_secret: str
    api_shared_secret: str
    books_category_id: str
    data_path: Path
    cache_hours: int = 24


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    secret = os.environ.get("API_SHARED_SECRET", "").strip()
    if not secret:
        raise RuntimeError("Set API_SHARED_SECRET in the environment or .env file.")
    data_path = os.environ.get("DATA_PATH", "").strip()
    category = os.environ.get("EBAY_BOOKS_CATEGORY_ID", "267").strip() or "267"
    return Settings(
        ebay_client_id=os.environ.get("EBAY_CLIENT_ID", "").strip(),
        ebay_client_secret=os.environ.get("EBAY_CLIENT_SECRET", "").strip(),
        api_shared_secret=secret,
        books_category_id=category,
        data_path=Path(data_path) if data_path else ROOT / "data" / "scans.sqlite",
    )
