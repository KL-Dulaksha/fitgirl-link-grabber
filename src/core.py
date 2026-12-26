import asyncio
import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Callable
from urllib.parse import unquote, urlparse

import nodriver as uc
import requests
from bs4 import BeautifulSoup

if os.name == "nt":
    import winreg
else:
    winreg = None


CF_WAIT_SECS = 120
TURNSTILE_WAIT_SECS = 60
DEFAULT_HTTP_TIMEOUT = 15
CHROMIUM_EXES = {
    "chrome.exe",
    "msedge.exe",
    "brave.exe",
    "vivaldi.exe",
    "opera.exe",
    "chromium.exe",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}


@dataclass
class LinkItem:
    source_url: str
    display_name: str
    is_optional: bool
    status: str = "Pending"  # Pending | Grabbing | Done | Failed
    direct_url: str | None = None
    error: str | None = None


def get_profile_dir() -> str:
    """Return a persistent browser profile path safe for frozen PyInstaller builds."""
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return os.path.join(local_app_data, "FitGirlLinkGrabber", "browser_profile")
    return os.path.join(os.path.expanduser("~"), ".fitgirl_link_grabber", "browser_profile")


def suggest_txt_filename(game_title: str) -> str:
    """Sanitize a game title into a safe default Windows .txt filename."""
    safe = re.sub(r'[<>:"/\\|?*\s]+', "_", (game_title or "").strip()).strip("_")
    safe = safe[:80].strip("_") or "fitgirl"
    return f"{safe}_direct_links.txt"


def silence_pipe_teardown_noise(unraisable) -> None:
    """Drop harmless asyncio closed-pipe warnings emitted during Windows teardown."""
    message = str(unraisable.exc_value)
    if isinstance(unraisable.exc_value, (ValueError, RuntimeError)) and (
        "closed pipe" in message or "Event loop is closed" in message
    ):
        return
    sys.__unraisablehook__(unraisable)


def file_id_from_link(link: str) -> str:
    return urlparse(link).path.strip("/").split("/")[-1]


def make_link_item(url: str) -> LinkItem:
    parsed = urlparse(url)
    fragment = unquote(parsed.fragment).strip()
    file_id = parsed.path.strip("/").split("/")[-1]
    display_name = fragment or file_id or url
    lower_name = display_name.lower()
    is_optional = any(tok in lower_name for tok in ("fg-optional", "fg-selective"))
    return LinkItem(
        source_url=url,
        display_name=display_name,
        is_optional=is_optional,
    )


def fetch_fitgirl_links(
    page_url: str,
    timeout: int = DEFAULT_HTTP_TIMEOUT,
) -> tuple[str, list[LinkItem]]:
    """Fetch and deduplicate fuckingfast.co links from a FitGirl repack page."""
    cleaned_url = (page_url or "").strip()
    parsed = urlparse(cleaned_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Please enter a valid http:// or https:// URL.")

    if cleaned_url.startswith("https://fuckingfast.co/"):
        return "Direct Links", [make_link_item(cleaned_url)]

    try:
        response = requests.get(cleaned_url, timeout=timeout, headers=DEFAULT_HEADERS)
        response.raise_for_status()
    except requests.exceptions.Timeout as exc:
        raise RuntimeError(
            "Request timed out while loading the page. Check your internet connection, VPN, or DNS."
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise RuntimeError(
            "Could not connect to the site. It may be blocked by your ISP — try a VPN or custom DNS."
        ) from exc
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        raise RuntimeError(f"Page returned HTTP error {status}.") from exc
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"Failed to fetch page: {exc}") from exc

    soup = BeautifulSoup(response.text, "html.parser")

    game_title = ""
    h1 = soup.find("h1", class_="entry-title")
    if h1 and h1.get_text(strip=True):
        game_title = h1.get_text(strip=True)
    elif soup.title and soup.title.get_text(strip=True):
        raw_title = soup.title.get_text(strip=True)
        game_title = re.sub(r"\s*[–-]\s*FitGirl Repacks.*$", "", raw_title, flags=re.IGNORECASE).strip()
    if not game_title:
        game_title = "FitGirl_Repack"

    raw_urls: list[str] = []
    for dlinks_div in soup.find_all("div", class_="dlinks"):
        for anchor in dlinks_div.find_all("a", href=True):
            href = anchor["href"].strip()
            if href.startswith("https://fuckingfast.co/"):
                raw_urls.append(href)

    if not raw_urls:
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            if href.startswith("https://fuckingfast.co/"):
                raw_urls.append(href)

    seen: set[str] = set()
    unique_urls: list[str] = []
    for u in raw_urls:
        if u not in seen:
            seen.add(u)
            unique_urls.append(u)

    if not unique_urls:
        raise ValueError(
            "No fuckingfast.co links found on this page. This repack may not have a FuckingFast mirror."
        )

    return game_title, [make_link_item(u) for u in unique_urls]


def _extract_exe_from_command(command: str) -> str | None:
    if not command:
        return None
    match = re.match(r'"([^"]+\.exe)"', command, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.match(r"(.+?\.exe)", command, re.IGNORECASE)
    if match:
        return match.group(1).strip('"')
    return None


def _get_registry_default_browser() -> str | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
        ) as key:
            prog_id, _ = winreg.QueryValueEx(key, "ProgId")

        command_paths = [
            rf"Software\Classes\{prog_id}\shell\open\command",
            rf"Software\Classes\{prog_id}\Application",
        ]

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for path in command_paths:
                try:
                    with winreg.OpenKey(root, path) as key:
                        command, _ = winreg.QueryValueEx(key, "")
                        exe = _extract_exe_from_command(command)
                        if exe and os.path.isfile(exe):
                            return exe
                except FileNotFoundError:
                    pass
    except Exception:
        pass
    return None


def detect_chromium_browser() -> str | None:
    """Return a valid Chromium-based browser executable on Windows, or None."""
    default_exe = _get_registry_default_browser()
    if default_exe and os.path.isfile(default_exe):
        if os.path.basename(default_exe).lower() in CHROMIUM_EXES:
            return default_exe

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(local_app_data, r"Google\Chrome\Application\chrome.exe") if local_app_data else "",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.join(local_app_data, r"BraveSoftware\Brave-Browser\Application\brave.exe") if local_app_data else "",
    ]

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def cleanup_stale_profile_processes(profile_dir: str) -> None:
    """Terminate any leftover browser process still holding profile_dir."""
    if os.name != "nt" or not profile_dir:
        return
    try:
        escaped = profile_dir.replace("'", "''")
        ps_cmd = (
            "Get-CimInstance Win32_Process | "
            f"Where-Object {{ $_.CommandLine -and $_.CommandLine.IndexOf('{escaped}', [System.StringComparison]::OrdinalIgnoreCase) -ge 0 }} | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


async def _sleep_cancellable(seconds: float, cancel_event: threading.Event) -> bool:
    """Sleep up to `seconds`, returning True immediately if cancelled."""
    remaining = seconds
    while remaining > 0:
        if cancel_event.is_set():
            return True
        step = min(0.25, remaining)
        await asyncio.sleep(step)
        remaining -= step
    return cancel_event.is_set()


async def js(tab, expression: str, await_promise: bool = False):
    raw = await tab.evaluate(
        expression,
        await_promise=await_promise,
        return_by_value=True,
    )
    if not isinstance(raw, str):
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


async def page_ready(tab) -> bool:
    state = await js(
        tab,
        """(() => {
            const title = document.title || '';
            const body = (document.body && document.body.innerText) || '';
            const hasChallenge = title.includes('Just a moment')
                || body.includes('Verifying you are human')
                || !!document.querySelector('#challenge-running, #cf-challenge-running, .cf-browser-verification');
            const hasDownload = !!document.querySelector('a.link-button')
                || !!document.querySelector('#cf-turnstile')
                || !!document.querySelector('meta[name="title"]')
                || /DOWNLOAD/i.test(body);
            return JSON.stringify({ hasChallenge, hasDownload, title });
        })()""",
    )
    if not isinstance(state, dict):
        return False
    return bool(not state.get("hasChallenge") and state.get("hasDownload"))


async def has_turnstile_widget(tab) -> bool:
    return await js(tab, "JSON.stringify(!!document.getElementById('cf-turnstile'))") is True


async def wait_for_cf_clear(
    tab,
    cancel_event: threading.Event,
    on_log: Callable[[str, str], None],
) -> bool:
    notified = False
    for i in range(CF_WAIT_SECS):
        if cancel_event.is_set():
            return False
        try:
            if await page_ready(tab):
                return True
        except Exception:
            pass

        if not notified and i == 1:
            on_log(
                "warn",
                "Waiting for Cloudflare check — complete verification in the browser window if prompted.",
            )
            notified = True
        elif i > 0 and i % 15 == 0:
            on_log("info", f"Still waiting for download page ({i}s)...")

        if await _sleep_cancellable(1.0, cancel_event):
            return False
    return False


async def wait_for_turnstile(
    tab,
    cancel_event: threading.Event,
    on_log: Callable[[str, str], None],
) -> str | None:
    """Passively wait for the user to complete Turnstile in the visible browser window."""
    on_log(
        "warn",
        "Verification required — please click/complete the Turnstile checkbox in the browser window.",
    )
    for _ in range(TURNSTILE_WAIT_SECS):
        if cancel_event.is_set():
            return None
        try:
            token = await js(
                tab,
                """JSON.stringify(
                    window.turnstileToken
                    || document.querySelector('[name="cf-turnstile-response"]')?.value
                    || ''
                )""",
            )
            if isinstance(token, str) and len(token) > 20:
                return token
        except Exception:
            pass

        if await _sleep_cancellable(1.0, cancel_event):
            return None
    return None


async def post_go(tab, file_id: str, token: str):
    return await js(
        tab,
        f"""
        (async () => {{
            const response = await fetch('/f/{file_id}/go', {{
                method: 'POST',
                headers: {{
                    'content-type': 'application/x-www-form-urlencoded',
                    'hx-request': 'true',
                    'hx-current-url': location.href,
                    'referer': location.href,
                }},
                body: new URLSearchParams({{ 'cf-turnstile-response': {json.dumps(token)} }}),
            }});
            const redirect = response.headers.get('HX-Redirect')
                || response.headers.get('hx-redirect');
            const body = await response.text();
            return JSON.stringify({{
                status: response.status,
                redirect: redirect,
                body: body.slice(0, 200),
            }});
        }})()
        """,
        await_promise=True,
    )


async def resolve_direct_url(
    tab,
    link: str,
    cancel_event: threading.Event,
    on_log: Callable[[str, str], None],
    attempts: int = 3,
) -> tuple[str | None, str | None]:
    file_id = file_id_from_link(link)
    last_error = "Unknown error"

    for attempt in range(1, attempts + 1):
        if cancel_event.is_set():
            return None, "Cancelled"

        await tab.get(link)

        if not await wait_for_cf_clear(tab, cancel_event, on_log):
            if cancel_event.is_set():
                return None, "Cancelled"
            last_error = "Timed out waiting for Cloudflare check"
        else:
            if await has_turnstile_widget(tab):
                token = await wait_for_turnstile(tab, cancel_event, on_log)
            else:
                token = ""

            if cancel_event.is_set():
                return None, "Cancelled"

            if token is None:
                last_error = "Turnstile verification timed out"
            else:
                result = await post_go(tab, file_id, token)
                if not isinstance(result, dict):
                    last_error = f"Unexpected browser response: {result!r}"
                elif result.get("redirect"):
                    return result["redirect"], None
                else:
                    last_error = f"No HX-Redirect ({result.get('body') or result.get('status')})"

        if attempt < attempts and not cancel_event.is_set():
            on_log("warn", f"Retrying ({attempt + 1}/{attempts}) — {last_error}")
            if await _sleep_cancellable(2.5, cancel_event):
                return None, "Cancelled"

    return None, last_error


async def shutdown_browser(browser) -> None:
    try:
        browser.stop()
    except Exception:
        pass

    process = getattr(getattr(browser, "config", None), "browser_process", None)
    if process is not None:
        for _ in range(20):
            if process.poll() is not None:
                break
            await asyncio.sleep(0.1)
        else:
            try:
                process.kill()
            except Exception:
                pass

    await asyncio.sleep(0.3)


async def grab_direct_links(
    items: list[LinkItem],
    cancel_event: threading.Event,
    on_log: Callable[[str, str], None],
    on_item_update: Callable[[LinkItem], None],
    on_progress: Callable[[int, int], None],
    on_browser_ready: Callable[[object], None] | None = None,
    profile_dir: str | None = None,
) -> list[LinkItem]:
    resolved_profile = profile_dir or get_profile_dir()
    os.makedirs(resolved_profile, exist_ok=True)
    cleanup_stale_profile_processes(resolved_profile)

    browser_exe = detect_chromium_browser()
    if browser_exe:
        on_log("info", f"Launching Chromium browser: {os.path.basename(browser_exe)}")
    else:
        on_log("warn", "No default Chromium browser found — letting nodriver auto-detect.")

    browser = await uc.start(
        headless=False,
        user_data_dir=resolved_profile,
        browser_executable_path=browser_exe,
        browser_args=[
            "--window-size=900,700",
            "--disable-popup-blocking",
        ],
    )

    if on_browser_ready is not None:
        on_browser_ready(browser)

    total = len(items)
    processed = 0

    try:
        tab = await browser.get("about:blank")

        for item in items:
            if cancel_event.is_set():
                on_log("warn", "Stopped by user.")
                break

            item.status = "Grabbing"
            item.error = None
            on_item_update(item)
            on_log("info", f"Processing: {item.display_name}")

            try:
                direct_url, err = await resolve_direct_url(
                    tab,
                    item.source_url,
                    cancel_event=cancel_event,
                    on_log=on_log,
                    attempts=3,
                )
            except Exception as exc:
                direct_url, err = None, str(exc)

            if cancel_event.is_set():
                item.status = "Pending"
                item.error = None
                on_item_update(item)
                on_log("warn", "Stopped by user.")
                break

            if direct_url:
                item.direct_url = direct_url
                item.status = "Done"
                item.error = None
                on_log("success", f"Grabbed: {item.display_name}")
            else:
                item.status = "Failed"
                item.error = err or "Failed to resolve link"
                on_log("error", f"Failed ({item.display_name}): {item.error}")

            processed += 1
            on_item_update(item)
            on_progress(processed, total)

            if await _sleep_cancellable(0.8, cancel_event):
                on_log("warn", "Stopped by user.")
                break
    finally:
        await shutdown_browser(browser)
        if on_browser_ready is not None:
            on_browser_ready(None)

    return items
