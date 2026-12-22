import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.codes import normalize
from app.db import Database
from app.errors import LookupError
from app.listings import Book
from app.lookup import LookupService


def listing(title, price, condition_id="5000", condition="Good", item_id="1"):
    return {
        "itemId": item_id,
        "title": title,
        "itemWebUrl": f"https://www.ebay.com/itm/{item_id}",
        "condition": condition,
        "conditionId": condition_id,
        "price": {"value": str(price), "currency": "USD"},
    }


class FakeEbay:
    def __init__(self):
        self.configured = True
        self.products = {}
        self.calls = []
        self.responses = []

    async def product_ids(self, gtin):
        self.calls.append(("catalog", gtin))
        value = self.products.get(gtin, [])
        if isinstance(value, Exception):
            raise value
        return value

    async def search_items(self, **kwargs):
        self.calls.append(kwargs)
        for predicate, result in self.responses:
            if predicate(kwargs):
                if isinstance(result, Exception):
                    raise result
                return result
        return []


class FakeBooks:
    def __init__(self, book=None):
        self.book = book
        self.calls = 0

    async def identify(self, code):
        self.calls += 1
        return self.book


def service(tmp_path: Path, ebay: FakeEbay, book: Book | None = None):
    database = Database(tmp_path / "scans.sqlite")
    database.init()
    clock = {"now": datetime(2026, 10, 10, 15, 0, tzinfo=timezone.utc)}
    books = FakeBooks(book)
    lookup = LookupService(database, ebay, books, clock=lambda: clock["now"])
    return lookup, database, books, clock


def test_isbn_match_uses_highest_used_single_copy(tmp_path):
    ebay = FakeEbay()
    ebay.products["9780306406157"] = ["55"]
    ebay.responses.append(
        (
            lambda params: params.get("epid") == "55",
            [
                listing("Example Book", 12, "5000", "Good", "low"),
                listing("Example Book", 40, "4000", "Very Good", "high"),
                listing("Lot of Example Books", 90, "4000", "Very Good", "lot"),
                listing("Example Book", 120, "1000", "New", "new"),
            ],
        )
    )
    lookup, database, books, _clock = service(tmp_path, ebay, Book("Example Book", "Ada Lovelace", None))

    result = asyncio.run(lookup.lookup("978-0-306-40615-7"))

    assert result["list"]["status"] == "found"
    assert result["list"]["price"] == 40
    assert result["list"]["match_type"] == "isbn"
    assert result["list"]["condition"] == "Very Good"
    assert result["list"]["listing_url"] == "https://www.ebay.com/itm/high"
    assert result["sold"]["status"] == "not_implemented"
    assert result["sold"]["price"] is None
    assert result["title"] == "Example Book"
    assert result["cached"] is False
    assert books.calls == 1
    assert database.get(result["id"])["match_type"] == "isbn"


def test_keyword_without_isbn_does_not_count_as_isbn_match(tmp_path):
    ebay = FakeEbay()
    ebay.responses.append(
        (
            lambda params: params.get("keyword_mode") == "or",
            [listing("A different novel", 30, item_id="other")],
        )
    )
    ebay.responses.append(
        (
            lambda params: params.get("keyword_mode") == "and",
            [listing("Example Book Ada Lovelace", 18, "6000", "Acceptable", "title-hit")],
        )
    )
    lookup, _database, _books, _clock = service(tmp_path, ebay, Book("Example Book", "Ada Lovelace", None))

    result = asyncio.run(lookup.lookup("9780306406157"))

    assert result["list"]["match_type"] == "title"
    assert result["list"]["price"] == 18
    assert result["list"]["listing_title"] == "Example Book Ada Lovelace"


def test_keyword_with_isbn_in_the_title_is_an_isbn_match(tmp_path):
    ebay = FakeEbay()
    ebay.responses.append(
        (
            lambda params: params.get("keyword_mode") == "or",
            [listing("Example Book 9780306406157", 22, item_id="isbn-title")],
        )
    )
    lookup, _database, _books, _clock = service(tmp_path, ebay, Book("Example Book", "Ada Lovelace", None))

    result = asyncio.run(lookup.lookup("9780306406157"))

    assert result["list"]["match_type"] == "isbn"
    assert result["list"]["price"] == 22


def test_no_used_listing_is_stored_separately_from_sold_price(tmp_path):
    ebay = FakeEbay()
    ebay.responses.append((lambda params: True, [listing("Example Book", 50, "1000", "New", "new")]))
    lookup, database, _books, _clock = service(tmp_path, ebay, Book("Unrelated", "Someone Else", None))

    result = asyncio.run(lookup.lookup("9780306406157"))

    assert result["list"]["status"] == "none"
    assert result["list"]["match_type"] == "none"
    assert result["list"]["price"] is None
    assert result["sold"]["status"] == "not_implemented"
    assert database.recent(10)[0]["sold_status"] == "not_implemented"


def test_cache_reuses_a_lookup_until_refresh_or_the_next_day(tmp_path):
    ebay = FakeEbay()
    ebay.responses.append((lambda params: params.get("keyword_mode") == "or", [listing("Example 9780306406157", 15)]))
    lookup, _database, books, clock = service(tmp_path, ebay)

    first = asyncio.run(lookup.lookup("9780306406157"))
    clock["now"] += timedelta(hours=2)
    second = asyncio.run(lookup.lookup("9780306406157"))
    refreshed = asyncio.run(lookup.lookup("9780306406157", refresh=True))
    clock["now"] += timedelta(hours=25)
    later = asyncio.run(lookup.lookup("9780306406157"))

    assert second["cached"] is True
    assert second["id"] == first["id"]
    assert books.calls == 3
    assert refreshed["cached"] is False
    assert refreshed["id"] != first["id"]
    assert later["id"] != refreshed["id"]
    browse_calls = [call for call in ebay.calls if isinstance(call, dict)]
    assert len(browse_calls) == 3


def test_failed_search_is_not_cached_as_no_listing(tmp_path):
    ebay = FakeEbay()
    ebay.products["9780306406157"] = LookupError("down")
    ebay.responses.append((lambda params: True, LookupError("down")))
    lookup, database, _books, _clock = service(tmp_path, ebay)

    try:
        asyncio.run(lookup.lookup("9780306406157"))
    except LookupError as exc:
        assert exc.status_code == 502
    else:
        raise AssertionError("expected a lookup error")
    assert database.recent(10) == []


def test_missing_ebay_credentials(tmp_path):
    ebay = FakeEbay()
    ebay.configured = False
    lookup, _database, books, _clock = service(tmp_path, ebay)

    try:
        asyncio.run(lookup.lookup("9780306406157"))
    except LookupError as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError("expected a configuration error")
    assert books.calls == 0


def test_upc_searches_by_gtin(tmp_path):
    ebay = FakeEbay()
    ebay.responses.append(
        (
            lambda params: params.get("gtin") == "036000291452",
            [listing("Paperback", 9, item_id="upc-item")],
        )
    )
    lookup, _database, _books, _clock = service(tmp_path, ebay)

    result = asyncio.run(lookup.lookup("036000291452"))

    assert result["code_type"] == "upc"
    assert result["list"]["match_type"] == "isbn"
    assert result["list"]["price"] == 9
    assert normalize("036000291452").code_type == "upc"
