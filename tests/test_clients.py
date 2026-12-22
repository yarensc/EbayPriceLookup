import asyncio
from pathlib import Path
from urllib.parse import parse_qs

import httpx

from app.books import BookClient
from app.config import Settings
from app.ebay import BASE_SCOPE, CATALOG_SCOPE, EbayClient


def settings() -> Settings:
    return Settings(
        ebay_client_id="app-id",
        ebay_client_secret="app-secret",
        api_shared_secret="secret",
        books_category_id="267",
        data_path=Path("data/unused.sqlite"),
    )


def test_filtered_search_retries_without_filter_and_reads_catalog_isbn():
    seen = {"token_scopes": [], "browse": []}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            scope = parse_qs(request.content.decode()).get("scope", [""])[0]
            if "commerce.catalog.readonly" in scope:
                seen["token_scopes"].append("catalog")
                return httpx.Response(400, json={"error": "invalid_scope"})
            seen["token_scopes"].append("base")
            assert scope == BASE_SCOPE
            return httpx.Response(200, json={"access_token": "token", "expires_in": 7200})
        if request.url.path.endswith("/product_summary/search"):
            assert request.url.params["gtin"] == "9780306406157"
            assert request.headers["authorization"] == "Bearer token"
            return httpx.Response(200, json={"productSummaries": [{"epid": "99"}]})
        seen["browse"].append(dict(request.url.params))
        if request.url.params.get("filter"):
            return httpx.Response(400, json={"errors": [{"message": "bad filter"}]})
        return httpx.Response(200, json={"itemSummaries": [{"itemId": "1", "title": "Example"}]})

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as http:
            client = EbayClient(settings(), http)
            assert client._scope == CATALOG_SCOPE
            identifiers = await client.product_ids("9780306406157")
            items = await client.search_items(
                keywords=["9780306406157", "0306406152"],
                keyword_mode="or",
                category=True,
            )
            return identifiers, items

    identifiers, items = asyncio.run(run())
    assert seen["token_scopes"] == ["catalog", "base"]
    assert identifiers == ["99"]
    assert items == [{"itemId": "1", "title": "Example"}]
    assert seen["browse"][0]["category_ids"] == "267"
    assert "category_ids" not in seen["browse"][1]
    assert seen["browse"][1]["q"] == "(9780306406157, 0306406152)"


def test_catalog_rejection_does_not_fail_the_client():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            return httpx.Response(200, json={"access_token": "token", "expires_in": 7200})
        return httpx.Response(403, json={})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await EbayClient(settings(), http).product_ids("9780306406157")

    assert asyncio.run(run()) == []


def test_open_library_identity_and_google_fallback():
    def library(request: httpx.Request) -> httpx.Response:
        assert request.url.params["bibkeys"] == "ISBN:9780306406157"
        return httpx.Response(
            200,
            json={
                "ISBN:9780306406157": {
                    "title": "Example Book",
                    "authors": [{"name": "Ada Lovelace"}],
                    "cover": {"medium": "http://covers.example/example.jpg"},
                }
            },
        )

    def google(request: httpx.Request) -> httpx.Response:
        if "openlibrary.org" in str(request.url):
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            json={"items": [{"volumeInfo": {"title": "Fallback", "authors": ["Grace Hopper"]}}]},
        )

    async def run(handler):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await BookClient(http).identify("9780306406157")

    library_book = asyncio.run(run(library))
    google_book = asyncio.run(run(google))
    assert library_book is not None
    assert library_book.title == "Example Book"
    assert library_book.author == "Ada Lovelace"
    assert library_book.cover_url == "https://covers.example/example.jpg"
    assert google_book is not None
    assert google_book.title == "Fallback"
    assert google_book.author == "Grace Hopper"
