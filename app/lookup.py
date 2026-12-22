import logging
from collections.abc import Callable
from datetime import datetime, timezone

from app.books import BookClient
from app.codes import Code, normalize
from app.db import Database, stamp
from app.ebay import EbayClient
from app.errors import LookupError
from app.listings import (
    Book,
    ChosenListing,
    best_listing,
    dedupe_items,
    matches_identifier,
    search_words,
    title_matches,
)

SOLD_STATUS = "not_implemented"
logger = logging.getLogger(__name__)


def scan_payload(row: dict, *, cached: bool) -> dict:
    found = row["match_type"] != "none" and row["list_price"] is not None
    return {
        "id": row["id"],
        "code": row["code"],
        "code_type": row["code_type"],
        "title": row["title"],
        "author": row["author"],
        "cover_url": row["cover_url"],
        "scanned_at": row["scanned_at"],
        "cached": cached,
        "list": {
            "status": "found" if found else "none",
            "price": row["list_price"],
            "currency": row["list_currency"],
            "match_type": row["match_type"],
            "listing_title": row["listing_title"],
            "listing_url": row["listing_url"],
            "condition": row["listing_condition"],
        },
        "sold": {
            "status": row["sold_status"],
            "price": row["sold_price"],
            "currency": row["sold_currency"],
        },
    }


class LookupService:
    def __init__(
        self,
        database: Database,
        ebay: EbayClient,
        books: BookClient,
        *,
        cache_hours: int = 24,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.database = database
        self.ebay = ebay
        self.books = books
        self.cache_hours = cache_hours
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    async def lookup(self, raw_code: str, *, refresh: bool = False) -> dict:
        code = normalize(raw_code)
        now = self.clock()
        if not refresh:
            cached = self.database.latest_within(code.raw, now=now, hours=self.cache_hours)
            if cached:
                return scan_payload(cached, cached=True)
        if not self.ebay.configured:
            raise LookupError("eBay credentials are not configured on the server.", 503)

        try:
            book = await self.books.identify(code.isbn13 or code.raw)
        except Exception:
            logger.warning("Book identity lookup failed", exc_info=True)
            book = None
        listing, match_type = await self._find_listing(code, book)
        if listing is None and match_type == "failed":
            raise LookupError("eBay could not be searched. Try again.")

        saved = self.database.insert(
            {
                "code": code.raw,
                "code_type": code.code_type,
                "title": book.title if book else None,
                "author": book.author if book else None,
                "cover_url": book.cover_url if book else None,
                "scanned_at": stamp(now),
                "list_price": listing.price if listing else None,
                "list_currency": listing.currency if listing else None,
                "match_type": match_type if listing else "none",
                "listing_title": listing.title if listing else None,
                "listing_url": listing.url if listing else None,
                "listing_condition": listing.condition if listing else None,
                "sold_status": SOLD_STATUS,
                "sold_price": None,
                "sold_currency": None,
            }
        )
        return scan_payload(saved, cached=False)

    async def _find_listing(self, code: Code, book: Book | None) -> tuple[ChosenListing | None, str]:
        collected: list[dict] = []
        search_ok = False
        search_failed = False

        async def gather(source: str, **params) -> None:
            nonlocal search_ok, search_failed
            try:
                found = await self.ebay.search_items(**params)
            except LookupError:
                search_failed = True
                return
            search_ok = True
            collected.extend({**item, "_match_source": source} for item in found)

        try:
            product_ids = await self.ebay.product_ids(code.isbn13 or code.raw)
        except LookupError:
            product_ids = []
            search_failed = True

        for epid in product_ids[:3]:
            await gather("epid", epid=epid)
        if code.code_type == "upc":
            await gather("gtin", gtin=code.raw)
        await gather("keyword", keywords=code.identifiers, keyword_mode="or", category=True)

        listing = best_listing([item for item in dedupe_items(collected) if matches_identifier(item, code)])
        if listing:
            return listing, "isbn"

        words = search_words(book) if book else []
        if words:
            title_items: list[dict] = []
            try:
                title_items = await self.ebay.search_items(keywords=words, keyword_mode="and", category=True)
                search_ok = True
            except LookupError:
                search_failed = True
            matched = [
                item
                for item in title_items
                if book and book.title and title_matches(book.title, book.author, item.get("title") or "")
            ]
            listing = best_listing(matched)
            if listing:
                return listing, "title"

        if not search_ok and search_failed:
            return None, "failed"
        return None, "none"
