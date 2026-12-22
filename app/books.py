import logging

import httpx

from app.listings import Book, safe_https

OPEN_LIBRARY_URL = "https://openlibrary.org/api/books"
GOOGLE_BOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
logger = logging.getLogger(__name__)


class BookClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def identify(self, code: str) -> Book | None:
        book = await self._open_library(code)
        if book and book.title:
            return book
        return await self._google(code)

    async def _open_library(self, code: str) -> Book | None:
        try:
            response = await self.http.get(
                OPEN_LIBRARY_URL,
                params={"bibkeys": f"ISBN:{code}", "format": "json", "jscmd": "data"},
            )
        except httpx.HTTPError:
            logger.warning("Open Library request failed", exc_info=True)
            return None
        if response.status_code != 200:
            return None
        payload = response.json()
        if not isinstance(payload, dict) or not payload:
            return None
        record = payload.get(f"ISBN:{code}")
        if not isinstance(record, dict):
            record = next((value for value in payload.values() if isinstance(value, dict)), None)
        if not isinstance(record, dict):
            return None
        authors = [author.get("name", "").strip() for author in record.get("authors") or []]
        cover = record.get("cover") or {}
        return Book(
            title=(record.get("title") or "").strip() or None,
            author=", ".join(name for name in authors if name) or None,
            cover_url=safe_https(cover.get("medium") or cover.get("large")),
        )

    async def _google(self, code: str) -> Book | None:
        try:
            response = await self.http.get(GOOGLE_BOOKS_URL, params={"q": f"isbn:{code}", "maxResults": 1})
        except httpx.HTTPError:
            logger.warning("Google Books request failed", exc_info=True)
            return None
        if response.status_code != 200:
            return None
        items = (response.json() or {}).get("items") or []
        if not items:
            return None
        info = items[0].get("volumeInfo") or {}
        image = (info.get("imageLinks") or {}).get("thumbnail")
        authors = info.get("authors") or []
        return Book(
            title=(info.get("title") or "").strip() or None,
            author=", ".join(str(name).strip() for name in authors if str(name).strip()) or None,
            cover_url=safe_https(image),
        )
