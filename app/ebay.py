import logging
import time

import httpx

from app.config import Settings
from app.errors import LookupError

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
BROWSE_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
CATALOG_URL = "https://api.ebay.com/commerce/catalog/v1_beta/product_summary/search"
# Browse gtin search accepts UPC only. ISBN goes through the Catalog API or a keyword search.
USED_FILTER = "conditionIds:{2750|3000|4000|5000|6000},priceCurrency:USD"
BASE_SCOPE = "https://api.ebay.com/oauth/api_scope"
CATALOG_SCOPE = f"{BASE_SCOPE} https://api.ebay.com/oauth/api_scope/commerce.catalog.readonly"
logger = logging.getLogger(__name__)


class EbayClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http = http
        self._token = ""
        self._expires = 0.0
        self._scope = CATALOG_SCOPE

    @property
    def configured(self) -> bool:
        return bool(self.settings.ebay_client_id and self.settings.ebay_client_secret)

    async def product_ids(self, gtin: str) -> list[str]:
        self._require_configured()
        response = await self._get(CATALOG_URL, {"gtin": gtin})
        if response.status_code in (400, 403, 404):
            logger.warning("eBay catalog search returned %s", response.status_code)
            return []
        if response.status_code != 200:
            raise LookupError("eBay catalog search failed.")
        identifiers: list[str] = []
        for product in (response.json() or {}).get("productSummaries") or []:
            epid = product.get("epid")
            if epid:
                identifiers.append(str(epid))
        return identifiers

    async def search_items(
        self,
        *,
        epid: str | None = None,
        gtin: str | None = None,
        keywords: list[str] | None = None,
        keyword_mode: str = "and",
        category: bool = False,
    ) -> list[dict]:
        self._require_configured()
        params: dict[str, str] = {"sort": "-price", "limit": "100", "filter": USED_FILTER}
        if epid:
            params["epid"] = epid
        if gtin:
            params["gtin"] = gtin
        if keywords:
            query = keyword_query(keywords, keyword_mode)
            if query:
                params["q"] = query
        if category and self.settings.books_category_id:
            params["category_ids"] = self.settings.books_category_id
        if "q" not in params and "epid" not in params and "gtin" not in params:
            return []
        response = await self._get(BROWSE_URL, params)
        if response.status_code == 400 and ("filter" in params or "category_ids" in params):
            logger.warning("eBay rejected the filtered listing search; retrying without those limits")
            slim = {key: value for key, value in params.items() if key not in {"filter", "category_ids"}}
            response = await self._get(BROWSE_URL, slim)
        if response.status_code != 200:
            logger.warning("eBay listing search failed: %s", response.status_code)
            raise LookupError("eBay listing search failed.")
        return list((response.json() or {}).get("itemSummaries") or [])

    def _require_configured(self) -> None:
        if not self.configured:
            raise LookupError("eBay credentials are not configured on the server.", 503)

    async def _token_value(self) -> str:
        now = time.monotonic()
        if self._token and now < self._expires:
            return self._token
        last_status = 0
        scopes: list[str] = []
        for scope in (self._scope, BASE_SCOPE):
            if scope not in scopes:
                scopes.append(scope)
        for scope in scopes:
            response = await self.http.post(
                TOKEN_URL,
                data={"grant_type": "client_credentials", "scope": scope},
                auth=(self.settings.ebay_client_id, self.settings.ebay_client_secret),
            )
            last_status = response.status_code
            if response.status_code == 200:
                body = response.json()
                self._token = body["access_token"]
                self._expires = now + max(int(body.get("expires_in", 7200)) - 60, 30)
                self._scope = scope
                return self._token
            if response.status_code not in (400, 401) or scope == BASE_SCOPE:
                break
        status = 503 if last_status in (400, 401) else 502
        raise LookupError("eBay rejected the application key.", status)

    async def _get(self, url: str, params: dict[str, str], *, allow_retry: bool = True) -> httpx.Response:
        try:
            token = await self._token_value()
            response = await self.http.get(
                url,
                params=params,
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
                    "Accept": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            logger.warning("eBay request failed: %s", exc)
            raise LookupError("eBay could not be reached.") from exc
        if response.status_code == 401 and allow_retry:
            self._token = ""
            return await self._get(url, params, allow_retry=False)
        return response


def keyword_query(parts: list[str], mode: str) -> str:
    cleaned = [" ".join(part.replace("*", " ").split()) for part in parts if part and part.strip()]
    cleaned = [part for part in cleaned if part]
    if not cleaned:
        return ""
    if mode == "or" and len(cleaned) > 1:
        return "(" + ", ".join(cleaned) + ")"
    return " ".join(cleaned)
