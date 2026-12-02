import json
import os
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

URL = "https://www.weihnachtsfenster-in-olbernhau.info/_api/form-submission-service/v4/submissions"
PAGE_URL = "https://www.weihnachtsfenster-in-olbernhau.info/blank"
FORM_ID = "0b707187-9e5f-4328-ab6d-0a634717716c"
STATE_FILE = Path("wix_auth_cache.json")

FIELD_F156_POOL = [
    "Hübsch",
    "Sehr liebevoll gestaltet",
    "Toll beleuchtet und stimmungsvoll",
    "Wunderbar weihnachtlich",
    "Schöne Details entdeckt",
    "Festlich und gemütlich",
    "Mit viel Herz dekoriert",
    "Ein echter Hingucker",
    "Zaubert Weihnachtsstimmung",
    "Wunderschön geschmückt",
    "Ein Ort zum Staunen",
    "Liebevolle Dekoration überall",
    "Stimmungsvoll bis ins kleinste Detail",
    "Ein zauberhaftes Weihnachtserlebnis",
    "Richtig festliche Atmosphäre",
    "Ein wunderschöner Anblick",
    "So viele schöne Lichter",
    "Ein kleines Winterwunderland",
    "Weihnachtszauber pur",
    "Sehr geschmackvoll dekoriert",
    "Mit viel Liebe zum Detail",
    "Einladend und festlich",
    "Ein toller Ort für die Adventszeit",
    "Wunderschöne Weihnachtsdekoration",
    "Macht sofort gute Laune",
    "Ein echtes Highlight",
    "Richtig schön anzusehen",
    "Überall glitzert und funkelt es",
    "Perfekt für Weihnachtsstimmung",
    "Eine zauberhafte Atmosphäre",
    "So schön weihnachtlich",
    "Ein tolles Erlebnis für die ganze Familie",
    "Festliche Stimmung an jeder Ecke",
    "Sehr beeindruckend gestaltet",
    "Hier kommt Weihnachtsfreude auf",
    "Ein Ort voller Weihnachtszauber",
    "Traumhaft beleuchtet",
    "Wunderbar gemütliche Stimmung",
    "Alles harmoniert richtig schön",
    "Ein schöner Ausflug in der Weihnachtszeit",
    "Es gibt überall etwas zu entdecken",
    "Richtig schön in Szene gesetzt",
    "Ein liebevoll gestaltetes Ambiente",
    "Ein festlicher Blickfang",
    "Verbreitet sofort Weihnachtsfreude",
    "Ein Highlight in der Adventszeit",
    "Sehr stimmungsvoll dekoriert",
    "Einfach zauberhaft",
    "Wunderschöne Lichterwelt",
    "Eine richtig tolle Atmosphäre",
    "Mit vielen kreativen Ideen gestaltet",
    "Festlich, aber trotzdem gemütlich",
    "Ein wunderbarer Ort zum Verweilen",
    "Die Dekoration ist sehr gelungen",
    "Ein märchenhafter Anblick",
    "So macht die Weihnachtszeit noch mehr Spaß",
    "Ein besonders schöner Weihnachtsort",
    "Stimmungsvoll und einladend",
    "Ein tolles Zusammenspiel aus Licht und Deko",
    "Mit vielen liebevollen Überraschungen",
    "Ein schöner Ort für einen winterlichen Spaziergang",
]

MEHRFACHAUSWAHL_OPTIONS = [
    "Kreative Idee",
    "Weihnachtliche Gestaltung",
    "Erzgebirgische Tradition",
    "Handwerk & Details",
    "Beleuchtung",
    "Besonders originell",
]

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
    "Content-Type": "application/json; charset=utf-8",
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "x-wix-brand": "wix",
    "Origin": "https://www.weihnachtsfenster-in-olbernhau.info",
    "Referer": PAGE_URL,
}


def refresh_auth_via_browser() -> dict[str, str]:
    """Liest Wix-Auth aus dem Browser-Kontext und dessen Formular-Requests."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright ist nicht installiert. Installiere es mit: "
            "pip install httpx playwright && playwright install chromium"
        ) from exc

    captured_auth: str | None = None
    captured_cookie_header: str | None = None
    observed_api_requests: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=DEFAULT_HEADERS["User-Agent"],
            locale="de-DE",
            viewport={"width": 1365, "height": 768},
        )
        page = context.new_page()

        def capture_request(request):
            nonlocal captured_auth, captured_cookie_header
            if "_api/" not in request.url:
                return
            observed_api_requests.append(request.url)
            headers = request.headers
            token = headers.get("authorization")
            if token and ("wix" in request.url or "form" in request.url):
                captured_auth = token
                captured_cookie_header = headers.get("cookie")

        page.on("request", capture_request)
        page.goto(PAGE_URL, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(5000)

        # Wix hält Site-/Visitor-Informationen teils im Speicher oder Web Storage.
        # Nur lesend prüfen; keine Aktionen auslösen, die ein Formular absenden.
        browser_auth = page.evaluate(
            """() => {
              const found = [];
              const visit = (value, path = '', depth = 0) => {
                if (depth > 6 || value == null) return;
                if (typeof value === 'string') {
                  if (/^(bearer\\s+)?[A-Za-z0-9._~+\\/-]{24,}={0,2}$/i.test(value) &&
                      /token|auth|visitor|identity/i.test(path)) found.push(value);
                  return;
                }
                if (Array.isArray(value)) {
                  value.forEach((v, i) => visit(v, path + '[' + i + ']', depth + 1));
                  return;
                }
                if (typeof value === 'object') {
                  for (const [k, v] of Object.entries(value)) {
                    visit(v, path + '.' + k, depth + 1);
                  }
                }
              };
              for (const storage of [localStorage, sessionStorage]) {
                for (let i = 0; i < storage.length; i++) {
                  const key = storage.key(i);
                  const raw = storage.getItem(key);
                  try { visit(JSON.parse(raw), key); } catch { visit(raw, key); }
                }
              }
              for (const key of ['wixBiSession', 'viewerSession', 'wixSession']) {
                try { visit(window[key], key); } catch {}
              }
              return found;
            }"""
        )
        if not captured_auth and browser_auth:
            captured_auth = browser_auth[0]

        cookies = context.cookies()
        browser.close()

    cookie_str = captured_cookie_header or "; ".join(
        f"{c['name']}={c['value']}" for c in cookies
    )
    if not captured_auth:
        reason = (
            "Die Wix-Seite stellte im Browser-Kontext keinen verwendbaren Auth-Token bereit. "
            + (
                f"Beobachtete Wix-API-Requests: {len(observed_api_requests)}. "
                if observed_api_requests
                else "Es wurden keine Wix-API-Requests beobachtet. "
            )
        )
        raise RuntimeError(
            reason
            + "Konnte keinen neuen 'authorization'-Token automatisch abfangen. "
            "Prüfe, ob die Seite erreichbar ist und das Formular dort geladen wird."
        )

    auth_data = {
        "authorization": captured_auth,
        "cookie": cookie_str,
    }
    STATE_FILE.write_text(
        json.dumps(auth_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return auth_data


def load_auth() -> dict[str, str]:
    env_auth = os.getenv("WIX_AUTH_TOKEN")
    env_cookie = os.getenv("WIX_COOKIE")
    if env_auth:
        data = {"authorization": env_auth}
        if env_cookie:
            data["cookie"] = env_cookie
        return data

    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))

    return refresh_auth_via_browser()


def build_payload() -> dict[str, Any]:
    count = random.randint(2, len(MEHRFACHAUSWAHL_OPTIONS))
    selected_categories = random.sample(MEHRFACHAUSWAHL_OPTIONS, k=count)
    selected_comment = random.choice(FIELD_F156_POOL)

    return {
        "submission": {
            "formId": FORM_ID,
            "submissions": {
                "form_field_62ba": 21,
                "form_field_f156": selected_comment,
                "mehrfachauswahl_5775": selected_categories,
                "weitere_bemerkungen_zum_wettbewerb_allgemein": " ",
            },
            "status": "PENDING",
        }
    }


def send_submission(auth: dict[str, str], payload: dict[str, Any]) -> httpx.Response:
    headers = dict(DEFAULT_HEADERS)
    headers["authorization"] = auth["authorization"]
    if auth.get("cookie"):
        headers["Cookie"] = auth["cookie"]

    with httpx.Client(http2=True, timeout=20.0) as client:
        return client.post(URL, headers=headers, json=payload)


def main() -> None:
    payload = build_payload()
    auth = load_auth()

    resp = send_submission(auth, payload)
    if resp.status_code in (401, 403):
        auth = refresh_auth_via_browser()
        resp = send_submission(auth, payload)

    print("Status:", resp.status_code)
    print(resp.text)

    if resp.status_code == 429:
        STATE_FILE.unlink(missing_ok=True)
        print("Rate Limit (429): STATE_FILE gelöscht, mache normal weiter.")
    else:
        resp.raise_for_status()

    """
    if resp.status_code == 429:
        STATE_FILE.unlink(missing_ok=True)
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                resume_at = datetime.now(timezone.utc).timestamp() + max(0, int(retry_after))
            except ValueError:
                try:
                    resume_at = parsedate_to_datetime(retry_after).timestamp()
                except (TypeError, ValueError, OverflowError):
                    resume_at = None
            if resume_at is not None:
                wait_seconds = max(
                    0,
                    int(resume_at - datetime.now(timezone.utc).timestamp()),
                )
                print(f"Rate limit erreicht. Bitte mindestens {wait_seconds} Sekunden warten.")
        raise RuntimeError(
            "HTTP 429: Serverlimit erreicht. Es wurde kein weiterer Versuch gestartet."
        )
    resp.raise_for_status()"""


if __name__ == "__main__":
    for i in range(int(input("Wie oft soll eine Abstimmung gesendet werden? "))):
        main()
        time.sleep(1)
        if i % 8 == 0:
            STATE_FILE.unlink(missing_ok=True)
            print("Deleting STATE_FILE")
  
