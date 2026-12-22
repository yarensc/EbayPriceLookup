from app.listings import Book, best_listing, contains_identifier, is_lot, search_words, title_matches


def item(title, price, condition_id="5000", condition="Good", currency="USD"):
    return {
        "title": title,
        "conditionId": condition_id,
        "condition": condition,
        "price": {"value": price, "currency": currency},
        "itemWebUrl": "https://www.ebay.com/itm/1",
    }


def test_best_listing_skips_lots_new_copies_and_other_currencies():
    chosen = best_listing(
        [
            item("Lot of novels", 80),
            item("Box set mystery", 70),
            item("Bundle of stories", 60),
            item("Set of 3 novels", 55),
            item("Collection of essays", 50),
            item("4 books mystery", 45),
            item("Signed novel", 40, "1000", "New"),
            item("Import novel", 30, currency="GBP"),
            item("Reading copy", 8, "6000", "Acceptable"),
            item("Nice copy", 15, "2750", "Like New"),
        ]
    )
    assert chosen is not None
    assert chosen.price == 15
    assert chosen.condition == "Like New"


def test_isbn_must_be_its_own_number():
    assert contains_identifier("Example 978-0-306-40615-7 paperback", ["9780306406157"])
    assert not contains_identifier("Number 97803064061570 extra", ["9780306406157"])
    assert contains_identifier("Older 0-306-40615-2 printing", ["0306406152"])


def test_title_match_needs_the_title_and_the_author_surname():
    assert title_matches("Example Book: A Memoir", "Ada Lovelace", "Example Book by Ada Lovelace")
    assert title_matches("Example Book", "Lovelace, Ada", "Example Book Lovelace")
    assert not title_matches("Example Book", "Ada Lovelace", "Example Book by Grace Hopper")
    assert not title_matches("Example Book", "Ada Lovelace", "Different Book Lovelace")


def test_lot_detector_leaves_ordinary_titles():
    assert is_lot("Lot of 2 paperbacks")
    assert not is_lot("The Lottery")


def test_search_words_use_the_main_title_and_surname():
    assert search_words(Book("Example Book: A Memoir", "Ada Lovelace", None)) == ["example", "book", "lovelace"]
