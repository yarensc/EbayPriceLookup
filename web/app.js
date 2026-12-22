const SECRET_KEY = "booklookup.secret";
const formats = ["ean_13", "ean_8", "upc_a", "upc_e"];

const setup = document.querySelector("#setup");
const setupForm = document.querySelector("#setup-form");
const setupError = document.querySelector("#setup-error");
const workspace = document.querySelector("#workspace");
const cameraWrap = document.querySelector("#camera-wrap");
const video = document.querySelector("#camera");
const cameraNote = document.querySelector("#camera-note");
const frame = document.querySelector("#frame");
const manual = document.querySelector("#manual");
const codeInput = document.querySelector("#code");
const statusLine = document.querySelector("#status");
const result = document.querySelector("#result");
const cacheFlag = document.querySelector("#cache-flag");
const cover = document.querySelector("#cover");
const bookTitle = document.querySelector("#book-title");
const bookAuthor = document.querySelector("#book-author");
const bookCode = document.querySelector("#book-code");
const lookedUp = document.querySelector("#looked-up");
const listPrice = document.querySelector("#list-price");
const listMeta = document.querySelector("#list-meta");
const listingLink = document.querySelector("#listing-link");
const soldPrice = document.querySelector("#sold-price");
const refreshButton = document.querySelector("#refresh");
const scanNext = document.querySelector("#scan-next");
const recentList = document.querySelector("#recent-list");
const installButton = document.querySelector("#install");
const forgetButton = document.querySelector("#forget");

let secret = readSecret();
let scanning = false;
let busy = false;
let scanTimer = 0;
let detector = null;
let zxingReader = null;
let current = null;
let installEvent = null;

setupForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = setupForm.secret.value.trim();
  if (!value) return;
  secret = value;
  writeSecret(secret);
  setupError.hidden = true;
  openWorkspace();
});

manual.addEventListener("submit", (event) => {
  event.preventDefault();
  const code = codeInput.value.trim();
  if (!code) return;
  scanning = false;
  lookup(code, false);
});

refreshButton.addEventListener("click", () => {
  if (current) lookup(current.code, true);
});

scanNext.addEventListener("click", () => {
  statusLine.textContent = "";
  scanning = true;
  scheduleScan();
});

forgetButton.addEventListener("click", () => {
  forgetSecret("Enter the shared secret again.");
});

installButton.addEventListener("click", async () => {
  if (!installEvent) return;
  installEvent.prompt();
  await installEvent.userChoice;
  installEvent = null;
  installButton.hidden = true;
});

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installEvent = event;
  installButton.hidden = false;
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

if (secret) openWorkspace();

function openWorkspace() {
  setup.hidden = true;
  workspace.hidden = false;
  statusLine.textContent = "";
  loadRecent();
  startCamera();
}

function readSecret() {
  try {
    return localStorage.getItem(SECRET_KEY) || "";
  } catch {
    return "";
  }
}

function writeSecret(value) {
  try {
    localStorage.setItem(SECRET_KEY, value);
  } catch {
    /* The page still works for this visit. */
  }
}

function forgetSecret(message) {
  secret = "";
  try {
    localStorage.removeItem(SECRET_KEY);
  } catch {
    /* Ignore storage failures. */
  }
  scanning = false;
  window.clearTimeout(scanTimer);
  workspace.hidden = true;
  setup.hidden = false;
  setupError.hidden = !message;
  setupError.textContent = message || "";
}

async function startCamera() {
  if (!window.isSecureContext) {
    showCameraNote("The camera needs HTTPS. Enter the ISBN below, or open this page on a secure address.");
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showCameraNote("This browser has no camera access. Enter the ISBN below.");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" } },
      audio: false,
    });
    video.srcObject = stream;
    await video.play();
  } catch {
    showCameraNote("Camera permission is blocked. Enter the ISBN below.");
    return;
  }
  detector = await createDetector();
  if (!detector) setupZxing();
  if (!detector && !zxingReader) {
    showCameraNote("This browser can't read barcodes. Enter the ISBN below.");
    return;
  }
  scanning = true;
  scheduleScan();
}

function showCameraNote(message) {
  cameraWrap.classList.add("camera-off");
  cameraNote.hidden = false;
  cameraNote.textContent = message;
}

async function createDetector() {
  if (!("BarcodeDetector" in window)) return null;
  try {
    const supported = await window.BarcodeDetector.getSupportedFormats();
    const usable = formats.filter((format) => supported.includes(format));
    if (!usable.length) return null;
    return new window.BarcodeDetector({ formats: usable });
  } catch {
    return null;
  }
}

function setupZxing() {
  if (!window.ZXing || !window.ZXing.MultiFormatReader) return;
  const hints = new Map();
  const barcodeFormats = [
    window.ZXing.BarcodeFormat.EAN_13,
    window.ZXing.BarcodeFormat.EAN_8,
    window.ZXing.BarcodeFormat.UPC_A,
    window.ZXing.BarcodeFormat.UPC_E,
  ].filter(Boolean);
  hints.set(window.ZXing.DecodeHintType.POSSIBLE_FORMATS, barcodeFormats);
  if (window.ZXing.DecodeHintType.TRY_HARDER) {
    hints.set(window.ZXing.DecodeHintType.TRY_HARDER, true);
  }
  zxingReader = new window.ZXing.MultiFormatReader();
  zxingReader.setHints(hints);
}

function scheduleScan() {
  window.clearTimeout(scanTimer);
  scanTimer = window.setTimeout(scanFrame, 280);
}

async function scanFrame() {
  if (!scanning || busy) {
    if (scanning) scheduleScan();
    return;
  }
  try {
    const code = await readCode();
    if (code) {
      scanning = false;
      codeInput.value = code;
      await lookup(code, false);
      return;
    }
  } catch {
    /* A missed frame is normal. */
  }
  if (scanning) scheduleScan();
}

async function readCode() {
  if (video.readyState < 2) return "";
  if (detector) {
    const found = await detector.detect(video);
    return found.length ? found[0].rawValue : "";
  }
  if (!zxingReader || !video.videoWidth) return "";
  frame.width = video.videoWidth;
  frame.height = video.videoHeight;
  frame.getContext("2d", { willReadFrequently: true }).drawImage(video, 0, 0);
  const source = new window.ZXing.HTMLCanvasElementLuminanceSource(frame);
  const bitmap = new window.ZXing.BinaryBitmap(new window.ZXing.HybridBinarizer(source));
  try {
    return zxingReader.decode(bitmap).getText();
  } catch (error) {
    if (!/NotFound|Checksum|Format/i.test(String(error))) {
      console.warn(error);
    }
    return "";
  }
}

async function lookup(code, refresh) {
  setBusy(true);
  statusLine.textContent = "Checking eBay…";
  try {
    const response = await fetch("/api/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": secret },
      body: JSON.stringify({ code, refresh }),
    });
    const body = await response.json().catch(() => ({}));
    if (response.status === 401) {
      forgetSecret("The shared secret was rejected.");
      return;
    }
    if (!response.ok) {
      statusLine.textContent = typeof body.detail === "string" ? body.detail : "Lookup failed.";
      return;
    }
    statusLine.textContent = "";
    showResult(body);
    await loadRecent();
  } catch {
    statusLine.textContent = "The server could not be reached.";
  } finally {
    setBusy(false);
  }
}

function showResult(payload) {
  current = payload;
  result.hidden = false;
  cacheFlag.hidden = !payload.cached;
  cacheFlag.textContent = payload.cached ? "Used the lookup from the last day" : "";
  bookTitle.textContent = payload.title || "Unknown book";
  bookAuthor.textContent = payload.author || "";
  bookCode.textContent = codeLabel(payload);
  lookedUp.textContent = payload.scanned_at ? `Looked up ${formatWhen(payload.scanned_at)}` : "";
  if (payload.cover_url) {
    cover.hidden = false;
    cover.src = payload.cover_url;
    cover.alt = payload.title ? `Cover of ${payload.title}` : "Book cover";
  } else {
    cover.hidden = true;
    cover.removeAttribute("src");
  }
  if (payload.list.status === "found") {
    listPrice.textContent = money(payload.list.price, payload.list.currency);
    listPrice.classList.remove("missing");
    const bits = [matchLabel(payload), payload.list.condition].filter(Boolean);
    listMeta.textContent = bits.join(" · ");
  } else {
    listPrice.textContent = "No used listing found";
    listPrice.classList.add("missing");
    listMeta.textContent = "";
  }
  if (payload.list.listing_url) {
    listingLink.hidden = false;
    listingLink.href = payload.list.listing_url;
  } else {
    listingLink.hidden = true;
    listingLink.removeAttribute("href");
  }
  soldPrice.textContent = soldText(payload.sold);
  result.scrollIntoView({ block: "nearest" });
}

function soldText(sold) {
  if (!sold || sold.status === "not_implemented") return "Not looked up yet";
  if (sold.price == null) return "No sold listing found";
  return money(sold.price, sold.currency);
}

function matchLabel(payload) {
  if (payload.list.match_type === "title") return "Title match";
  if (payload.list.match_type !== "isbn") return "";
  if (payload.code_type === "upc") return "UPC match";
  if (payload.code_type === "ean13" || payload.code_type === "ean8") return "Barcode match";
  return "ISBN match";
}

function codeLabel(payload) {
  if (payload.code_type === "upc") return `UPC ${payload.code}`;
  if (payload.code_type === "ean8" || payload.code_type === "ean13") return `Barcode ${payload.code}`;
  return `ISBN ${payload.code}`;
}

function money(price, currency) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "USD" }).format(price);
}

function formatWhen(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

async function loadRecent() {
  try {
    const response = await fetch("/api/scans?limit=20", { headers: { "X-API-Key": secret } });
    if (response.status === 401) {
      forgetSecret("The shared secret was rejected.");
      return;
    }
    if (!response.ok) return;
    renderRecent(await response.json());
  } catch {
    /* History can load on the next scan. */
  }
}

function renderRecent(scans) {
  recentList.replaceChildren();
  if (!scans.length) {
    const item = document.createElement("li");
    item.textContent = "No scans yet.";
    recentList.append(item);
    return;
  }
  for (const scan of scans) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    const title = document.createElement("strong");
    title.textContent = scan.title || scan.code;
    const detail = document.createElement("span");
    const price = scan.list.status === "found" ? money(scan.list.price, scan.list.currency) : "No used listing";
    detail.textContent = `${price} · ${formatWhen(scan.scanned_at)}`;
    button.append(title, document.createTextNode(" "), detail);
    button.addEventListener("click", () => showStored(scan.id));
    item.append(button);
    recentList.append(item);
  }
}

async function showStored(id) {
  const response = await fetch(`/api/scans/${id}`, { headers: { "X-API-Key": secret } });
  if (!response.ok) return;
  showResult(await response.json());
}

function setBusy(value) {
  busy = value;
  refreshButton.disabled = value;
  manual.querySelector("button").disabled = value;
}
