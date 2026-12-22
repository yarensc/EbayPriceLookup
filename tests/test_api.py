from fastapi.testclient import TestClient

from app.config import Settings
from app.listings import Book
from app.lookup import LookupService
from app.main import create_app
from tests.test_lookup import FakeBooks, FakeEbay, listing


def make_settings(tmp_path) -> Settings:
    return Settings(
        ebay_client_id="",
        ebay_client_secret="",
        api_shared_secret="test-secret",
        books_category_id="267",
        data_path=tmp_path / "scans.sqlite",
    )


def test_page_secret_and_unconfigured_ebay(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "Book Lookup" in page.text
        assert "Not looked up yet" in client.get("/app.js").text

        missing = client.post("/api/lookup", json={"code": "9780306406157"})
        assert missing.status_code == 401

        rejected = client.post(
            "/api/lookup",
            headers={"X-API-Key": "nope"},
            json={"code": "9780306406157"},
        )
        assert rejected.status_code == 401

        unconfigured = client.post(
            "/api/lookup",
            headers={"X-API-Key": "test-secret"},
            json={"code": "9780306406157"},
        )
        assert unconfigured.status_code == 503
        assert "not configured" in unconfigured.json()["detail"]

        invalid = client.post(
            "/api/lookup",
            headers={"X-API-Key": "test-secret"},
            json={"code": "59999"},
        )
        assert invalid.status_code == 400


def test_lookup_history_round_trip(tmp_path):
    def factory(database):
        ebay = FakeEbay()
        ebay.products["9780306406157"] = ["55"]
        ebay.responses.append(
            (lambda params: params.get("epid") == "55", [listing("Example Book", 21, item_id="55")])
        )
        return LookupService(database, ebay, FakeBooks(Book("Example Book", "Ada Lovelace", None)))

    with TestClient(create_app(make_settings(tmp_path), factory)) as client:
        header = {"X-API-Key": "test-secret"}
        created = client.post("/api/lookup", headers=header, json={"code": "9780306406157"})
        assert created.status_code == 200
        body = created.json()
        assert body["list"]["price"] == 21
        assert body["sold"]["status"] == "not_implemented"

        history = client.get("/api/scans", headers=header)
        assert history.status_code == 200
        assert history.json()[0]["id"] == body["id"]

        one = client.get(f"/api/scans/{body['id']}", headers=header)
        assert one.json()["list"]["listing_title"] == "Example Book"
        assert client.get("/api/scans/999", headers=header).status_code == 404
