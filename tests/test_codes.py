from app.codes import isbn13_check_digit, normalize
from app.errors import CodeError


def test_isbn13_and_isbn10_normalize_to_the_same_code():
    hyphenated = normalize("978-0-306-40615-7")
    from_ten = normalize("0306406152")

    assert hyphenated.raw == "9780306406157"
    assert hyphenated.code_type == "isbn13"
    assert hyphenated.isbn10 == "0306406152"
    assert from_ten == hyphenated


def test_price_addon_is_removed_and_a_price_barcode_is_rejected():
    assert normalize("978030640615759999").raw == "9780306406157"
    assert normalize("978030640615799").raw == "9780306406157"
    try:
        normalize("59999")
    except CodeError as exc:
        assert "price barcode" in exc.message
    else:
        raise AssertionError("expected a price barcode error")


def test_bad_check_digit_is_rejected():
    try:
        normalize("9780306406158")
    except CodeError as exc:
        assert "check digit" in exc.message
    else:
        raise AssertionError("expected a check digit error")


def test_979_isbn_has_no_isbn10_and_upc_stays_a_upc():
    body = "979000000000"
    isbn = body + isbn13_check_digit(body)
    code = normalize(isbn)
    assert code.code_type == "isbn13"
    assert code.isbn10 is None
    assert normalize("036000291452").code_type == "upc"


def test_other_ean13_is_not_labeled_as_an_isbn():
    body = "012345678901"
    code = normalize(body + isbn13_check_digit(body))
    assert code.code_type == "ean13"
    assert code.isbn13 is None
