import re
from dataclasses import dataclass

from app.codes import Code

STOP_WORDS = {"a", "an", "the", "of", "and", "or", "for", "in", "on", "to", "with", "by"}
USED_CONDITION_IDS = {2750, 3000, 4000, 5000, 6000}
USED_CONDITION_NAMES = {"like new", "very good", "good", "acceptable", "used", "pre-owned"}
LOT_PATTERN = re.compile(
    r"\b(?:lot|lots)\b|"
    r"\bbox\s+set\b|"
    r"\bset\s+of\b|"
    r"\bcomplete\s+set\b|"
    r"\bbundle\b|"
    r"\bcollection\s+of\b|"
    r"\b\d+\s+books\b|"
    r"\bbooks\s+lot\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Book:
    title: str | None
    author: str | None
    cover_url: str | None


@dataclass(frozen=True)
class ChosenListing:
    title: str
    url: str | None
    condition: str | None
    price: float
    currency: str


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [word for word in words if word not in STOP_WORDS and len(word) > 1]


def surnames(author: str) -> list[str]:
    found: list[str] = []
    for part in re.split(r"\s*(?:;|/|&|\band\b)\s*", author, flags=re.IGNORECASE):
        piece = part.split(",", 1)[0].strip()
        words = tokens(piece)
        if words:
            found.append(words[-1])
    return found


def main_title(title: str) -> str:
    return re.split(r"\s*:\s+|\s+[-–—]\s+|\s+/\s+", title, maxsplit=1)[0]


def search_words(book: Book) -> list[str]:
    if not book.title:
        return []
    words = tokens(main_title(book.title))[:8]
    names = surnames(book.author or "")
    if names:
        words.append(names[0])
    return words


def is_lot(title: str) -> bool:
    return bool(LOT_PATTERN.search(title or ""))


def is_used(item: dict) -> bool:
    condition_id = item.get("conditionId")
    if condition_id is not None and str(condition_id).strip():
        try:
            return int(condition_id) in USED_CONDITION_IDS
        except ValueError:
            return False
    name = (item.get("condition") or "").strip().lower()
    return name in USED_CONDITION_NAMES


def contains_identifier(text: str, identifiers: list[str]) -> bool:
    collapsed = re.sub(r"(?<=\d)[\s-]+(?=\d)", "", text or "").upper()
    return any(
        identifier and re.search(rf"(?<![0-9X]){re.escape(identifier.upper())}(?![0-9X])", collapsed)
        for identifier in identifiers
    )


def title_matches(book_title: str, book_author: str | None, listing_title: str) -> bool:
    wanted = tokens(main_title(book_title))
    if not wanted:
        return False
    found = set(tokens(listing_title))
    hits = sum(1 for word in wanted if word in found)
    if hits / len(wanted) < 0.75:
        return False
    names = surnames(book_author or "")
    if names and not any(name in found for name in names):
        return False
    return True


def safe_https(url: str | None) -> str | None:
    if not url:
        return None
    if url.startswith("https://"):
        return url
    if url.startswith("http://"):
        return "https://" + url[7:]
    return None


def price_of(item: dict) -> tuple[float, str] | None:
    price = item.get("price") or {}
    raw_value = price.get("value")
    currency = price.get("currency") or ""
    if raw_value is None or currency != "USD":
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return value, currency


def best_listing(items: list[dict]) -> ChosenListing | None:
    chosen: list[ChosenListing] = []
    for item in items:
        title = (item.get("title") or "").strip()
        if not title or is_lot(title) or not is_used(item):
            continue
        priced = price_of(item)
        if priced is None:
            continue
        value, currency = priced
        chosen.append(
            ChosenListing(
                title=title,
                url=safe_https(item.get("itemWebUrl")),
                condition=(item.get("condition") or "").strip() or None,
                price=value,
                currency=currency,
            )
        )
    if not chosen:
        return None
    chosen.sort(key=lambda listing: listing.price, reverse=True)
    return chosen[0]


def matches_identifier(item: dict, code: Code) -> bool:
    if item.get("_match_source") in {"epid", "gtin"}:
        return True
    blob = " ".join(str(item.get(field) or "") for field in ("title", "gtin"))
    return contains_identifier(blob, code.identifiers)


def dedupe_items(items: list[dict]) -> list[dict]:
    seen: set[str] = set()
    unique: list[dict] = []
    for item in items:
        key = str(item.get("itemId") or item.get("itemWebUrl") or item.get("title") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique
