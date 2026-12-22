import re
from dataclasses import dataclass

from app.errors import CodeError


@dataclass(frozen=True)
class Code:
    raw: str
    code_type: str
    isbn13: str | None
    isbn10: str | None

    @property
    def identifiers(self) -> list[str]:
        values = [self.isbn13, self.isbn10, self.raw]
        found: list[str] = []
        for value in values:
            if value and value not in found:
                found.append(value)
        return found


def isbn13_check_digit(first12: str) -> str:
    total = sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(first12))
    return str((10 - (total % 10)) % 10)


def isbn10_check_digit(first9: str) -> str:
    total = sum(int(digit) * (10 - index) for index, digit in enumerate(first9))
    remainder = (11 - (total % 11)) % 11
    return "X" if remainder == 10 else str(remainder)


def is_valid_ean13(value: str) -> bool:
    return len(value) == 13 and value.isdigit() and value[-1] == isbn13_check_digit(value[:12])


def is_valid_isbn10(value: str) -> bool:
    if not re.fullmatch(r"\d{9}[\dX]", value):
        return False
    return value[-1] == isbn10_check_digit(value[:9])


def is_valid_upc(value: str) -> bool:
    if len(value) != 12 or not value.isdigit():
        return False
    total = sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(value[:11]))
    return value[-1] == str((10 - (total % 10)) % 10)


def is_valid_ean8(value: str) -> bool:
    if len(value) != 8 or not value.isdigit():
        return False
    total = sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(value[:7]))
    return value[-1] == str((10 - (total % 10)) % 10)


def isbn13_to_isbn10(isbn13: str) -> str | None:
    if not isbn13.startswith("978"):
        return None
    body = isbn13[3:12]
    return body + isbn10_check_digit(body)


def isbn10_to_isbn13(isbn10: str) -> str:
    body = "978" + isbn10[:9]
    return body + isbn13_check_digit(body)


def normalize(raw: str) -> Code:
    text = re.sub(r"[\s-]+", "", (raw or "").strip().upper())
    if not text:
        raise CodeError("Enter a barcode.")
    if not re.fullmatch(r"\d{9}[\dX]|\d+", text):
        raise CodeError("That code is not an ISBN or UPC.")
    if len(text) in (2, 5):
        raise CodeError("That looks like a price barcode. Scan the longer barcode.")
    if len(text) in (15, 18) and is_valid_ean13(text[:13]):
        text = text[:13]

    if len(text) == 10:
        if not is_valid_isbn10(text):
            raise CodeError("That ISBN check digit is wrong. Try the scan again.")
        isbn13 = isbn10_to_isbn13(text)
        return Code(raw=isbn13, code_type="isbn13", isbn13=isbn13, isbn10=text.upper())

    if len(text) == 13 and is_valid_ean13(text):
        if text.startswith(("978", "979")):
            return Code(
                raw=text,
                code_type="isbn13",
                isbn13=text,
                isbn10=isbn13_to_isbn10(text),
            )
        return Code(raw=text, code_type="ean13", isbn13=None, isbn10=None)

    if len(text) == 13:
        raise CodeError("That barcode check digit is wrong. Try the scan again.")

    if len(text) == 12:
        if not is_valid_upc(text):
            raise CodeError("That UPC check digit is wrong. Try the scan again.")
        return Code(raw=text, code_type="upc", isbn13=None, isbn10=None)

    if len(text) == 8:
        if not is_valid_ean8(text):
            raise CodeError("That barcode check digit is wrong. Try the scan again.")
        return Code(raw=text, code_type="ean8", isbn13=None, isbn10=None)

    raise CodeError("That code is not an ISBN or UPC.")
