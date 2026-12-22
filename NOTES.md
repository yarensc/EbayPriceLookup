# Notes

When a decision or an important finding changes, update this file in the same work. Keep it concise. Leave this instruction in the file.

## Product

One person looks up used books on an Android phone before selling them on eBay.com (United States, USD). Scan the barcode on the back of the book. Show the highest current used list price. Sold price is reserved and not looked up yet.

## Decisions

- Client is an installable Chrome page on Android, opened from the home screen. A Play Store app waits unless camera scanning fails on real books.
- The page needs HTTPS. The phone must reach the API on mobile data, so deploy is a real host or tunnel, not only localhost.
- Barcode reading uses `BarcodeDetector` for `ean_13`, `ean_8`, `upc_a`, and `upc_e`, with a ZXing decoder when `BarcodeDetector` is missing. Also offer a manual ISBN field.
- Book barcodes are EAN-13 starting with 978 or 979. Keep the 13-digit ISBN, ignore the short price barcode beside it, and convert ISBN-10 to ISBN-13. A 12-digit UPC is still looked up and labeled as a UPC.
- The phone calls a private API. The eBay application key stays on the server. Auth is the client-credentials token. The phone sends a shared secret so the public URL cannot spend the eBay quota.
- Identify the book with the Open Library books API (`/api/books?bibkeys=ISBN:`), then Google Books, for title, author, and cover. One Open Library call returns all three.
- Match listings in order: ISBN, then title and author, then no list price.
- ISBN match: Catalog `product_summary/search?gtin={isbn}` for the eBay product id, then Browse `item_summary/search?epid={id}&sort=-price`. Also keyword-search the ISBN in the Books category. A keyword hit counts when the ISBN appears in the listing title.
- Title match: if the ISBN steps find nothing acceptable, search the Books category by title and author, keep close matches, and label the price `title`.
- No acceptable listing: store and show the list price as missing (`none`).
- Highest list price is the highest Buy It Now `price.value` among used, single-book listings. Shipping is excluded. A book listed only as new counts as no list price. Drop lot, set, and bundle titles.
- Show the winning listing title, condition, and link. Cache each code for about a day, with an explicit refresh.
- Sold price is unimplemented. The scan record and the result screen still have a sold-price slot with status `not_implemented`. That status is separate from “looked up, none found” and from a missing list price.
- SQLite on the API stores each scan: code, title, author, time, list price, currency, match type (`isbn`, `title`, or `none`), winning listing title and URL, and sold status. The phone shows the latest result and recent scans. The same pages work in a desktop browser.
- The server is Python FastAPI. It serves the page and the API. The database file is `data/scans.sqlite`. Key setup and the run command are in `README.md`. On a computer, `http://localhost:8000` can use the camera. A phone needs HTTPS.
- Used listings are condition ids 2750 (Like New), 3000 (Used), 4000 (Very Good), 5000 (Good), and 6000 (Acceptable), in USD. If eBay rejects that filter, the search runs once more without it, and new listings are still dropped in code.
- ZXing 0.21.3 is stored at `web/vendor/zxing.min.js` for browsers without `BarcodeDetector`.

## Findings

- Browse `item_summary/search` accepts only UPC in `gtin`. ISBN and EAN must go through the Catalog API, which accepts them, or through a keyword search. `gtin` cannot be combined with `q`.
- Browse returns Buy It Now listings by default. `sort=-price` is highest item price first. One category id per request. A top-level category search must also include keywords. Expected Books category on eBay US is `267`. The used-condition filter above is what the app sends; confirm both on the first live call with a real eBay key.
- Finding API `findCompletedItems` was shut down in February 2025. Marketplace Insights (`item_sales/search`) is the sold-price replacement, covers about the last 90 days, and is limited-release. It is not used yet.
