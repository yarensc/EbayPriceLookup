import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.books import BookClient
from app.config import Settings, load_settings
from app.db import Database
from app.ebay import EbayClient
from app.errors import CodeError, LookupError
from app.lookup import LookupService, scan_payload

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class LookupRequest(BaseModel):
    code: str
    refresh: bool = False


def create_app(settings: Settings | None = None, service_factory=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active = app.state.settings_override or load_settings()
        app.state.settings = active
        database = Database(active.data_path)
        database.init()
        app.state.db = database
        if app.state.service_factory:
            app.state.service = app.state.service_factory(database)
            yield
            return
        http = httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers={"User-Agent": "BookLookup/1.0"})
        app.state.http = http
        app.state.service = LookupService(
            database,
            EbayClient(active, http),
            BookClient(http),
            cache_hours=active.cache_hours,
        )
        try:
            yield
        finally:
            await http.aclose()

    app = FastAPI(title="Book Lookup", lifespan=lifespan)
    app.state.settings_override = settings
    app.state.service_factory = service_factory

    def current_settings() -> Settings:
        return app.state.settings

    def check_key(x_api_key: str | None) -> None:
        expected = current_settings().api_shared_secret.encode()
        given = (x_api_key or "").encode()
        if not secrets.compare_digest(given, expected):
            raise HTTPException(status_code=401, detail="The shared secret is wrong.")

    @app.post("/api/lookup")
    async def post_lookup(body: LookupRequest, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        try:
            return await app.state.service.lookup(body.code, refresh=body.refresh)
        except CodeError as exc:
            raise HTTPException(status_code=400, detail=exc.message) from exc
        except LookupError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    @app.get("/api/scans")
    async def get_scans(limit: int = 20, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        bounded = min(max(limit, 1), 50)
        return [scan_payload(row, cached=False) for row in app.state.db.recent(bounded)]

    @app.get("/api/scans/{scan_id}")
    async def get_scan(scan_id: int, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        row = app.state.db.get(scan_id)
        if row is None:
            raise HTTPException(status_code=404, detail="That scan is not in the history.")
        return scan_payload(row, cached=False)

    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)
