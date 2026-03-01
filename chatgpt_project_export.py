#!/usr/bin/env python3
"""
Cross-platform ChatGPT Project Exporter
=======================================

This script uses Selenium + Chrome to:

1. Open ChatGPT in a dedicated Selenium Chrome profile
2. Let the user log in manually if needed
3. Discover available ChatGPT project folders
4. Let the user choose which projects to export
5. Let the user choose the top-level output folder
6. Export each conversation in the selected projects to JSON files

Key properties
--------------
- Cross-platform: macOS and Windows
- No hard-coded personal paths
- No hard-coded personal project URLs
- Uses a dedicated Selenium browser profile stored beside the script
- Verbose comments for maintainability

Limitations
-----------
- This is browser automation against a dynamic web UI.
- ChatGPT's DOM can change, so selectors may need adjustment over time.
- The script is best-effort and logs what it is doing.

Typical output structure
------------------------
<chosen_output_root>/
  <project_name>/
    _manifest.json
    <conversation_title>__<conversation_id>.json
"""

from __future__ import annotations

import json
import platform
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable, List, Optional, Set

from selenium import webdriver
from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver import ChromeOptions
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver, WebElement


# =============================================================================
# GLOBAL SETTINGS
# =============================================================================

# ChatGPT home page used as the initial landing page.
CHATGPT_HOME_URL = "https://chatgpt.com/"

# Store Selenium profile and driver log beside the script so the repo is
# portable across macOS and Windows.
SCRIPT_DIR = Path(__file__).resolve().parent
SELENIUM_PROFILE_DIR = SCRIPT_DIR / "chrome-selenium-profile"
CHROMEDRIVER_LOG_PATH = SCRIPT_DIR / "chromedriver.log"

# Default export location if the user presses Enter at the prompt.
DEFAULT_EXPORT_DIR = SCRIPT_DIR / "ChatGPT_Export"

# Headless mode is disabled by default because users usually need to authenticate
# manually on first run and visual debugging is easier in a normal browser.
HEADLESS = False

# Timing and retry controls. These values are deliberately conservative because
# ChatGPT is a dynamic web app that may lazy-load content.
PAGE_READY_TIMEOUT_SECONDS = 45
POST_NAVIGATION_PAUSE_SECONDS = 1.5
POST_SCROLL_PAUSE_SECONDS = 1.2
MAX_PROJECT_LIST_SCROLLS = 80
MAX_CONVERSATION_LIST_SCROLLS = 80

# Skip already-exported conversations when rerunning.
SKIP_EXISTING_EXPORTS = True

# Write a per-project manifest file listing discovered conversation URLs.
WRITE_MANIFEST_FILE = True


# =============================================================================
# DATA MODELS
# =============================================================================

@dataclass
class ProjectInfo:
    """Represents one discovered ChatGPT project."""
    name: str
    url: str


@dataclass
class Message:
    """Represents one extracted conversation message."""
    role: str
    text: str


@dataclass
class Conversation:
    """Represents one exported conversation."""
    id: str
    url: str
    title: str
    project: str
    messages: List[Message]


# =============================================================================
# GENERAL HELPERS
# =============================================================================

def print_banner() -> None:
    """Print startup information."""
    print("=" * 78)
    print("ChatGPT Project Exporter")
    print("=" * 78)
    print(f"Platform detected: {platform.system()} {platform.release()}")
    print(f"Python version: {platform.python_version()}")
    print(f"Selenium profile directory: {SELENIUM_PROFILE_DIR}")
    print(f"ChromeDriver log path: {CHROMEDRIVER_LOG_PATH}")
    print("=" * 78)
    print()


def slugify(value: str, max_len: int = 120) -> str:
    """
    Convert arbitrary text into a safer filesystem name.

    This strips or replaces characters that are awkward in file or folder names.
    """
    value = (value or "").strip()
    value = value.replace("/", "-").replace("\\", "-").replace(":", " -")
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"[^A-Za-z0-9._ -]", "", value)
    value = value.strip("._ -")
    return (value or "untitled")[:max_len]


def safe_text(value: Optional[str]) -> str:
    """Normalize possibly-empty text values."""
    return (value or "").strip()


def pause(seconds: float) -> None:
    """Small wrapper around sleep for readability."""
    time.sleep(seconds)


def unique_preserve_order(items: Iterable[str]) -> List[str]:
    """Deduplicate strings while preserving order."""
    seen = set()
    output = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        output.append(item)
    return output


# =============================================================================
# SELENIUM / BROWSER STARTUP
# =============================================================================

def build_driver() -> WebDriver:
    """
    Start Chrome using a dedicated Selenium profile.

    Why this matters:
    - Avoids locking or colliding with the user's normal Chrome profile
    - Preserves ChatGPT login state across runs
    - Works the same way on macOS and Windows
    """
    SELENIUM_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    CHROMEDRIVER_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    options = ChromeOptions()

    # Use a dedicated Chrome profile located beside the script.
    options.add_argument(f"--user-data-dir={str(SELENIUM_PROFILE_DIR)}")

    # Quality-of-life settings.
    options.add_argument("--window-size=1440,1400")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-blink-features=AutomationControlled")

    if HEADLESS:
        options.add_argument("--headless=new")

    service = Service(log_path=str(CHROMEDRIVER_LOG_PATH), verbose=True)

    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(60)
    return driver


# =============================================================================
# WAIT / FIND UTILITIES
# =============================================================================

def wait_for_document_ready(driver: WebDriver, timeout: int = PAGE_READY_TIMEOUT_SECONDS) -> None:
    """
    Wait for document.readyState == 'complete'.

    This is a useful baseline signal that page loading has mostly finished.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            state = driver.execute_script("return document.readyState")
            if state == "complete":
                return
        except Exception:
            pass
        pause(0.25)
    raise TimeoutException("document.readyState did not reach 'complete'")


def wait_for_any_selector(
    driver: WebDriver,
    selectors: List[str],
    timeout: int = PAGE_READY_TIMEOUT_SECONDS,
) -> List[WebElement]:
    """
    Wait until at least one selector matches one or more elements.

    This improves resilience because the exact UI structure may vary.
    """
    deadline = time.time() + timeout
    last_error: Optional[Exception] = None

    while time.time() < deadline:
        for selector in selectors:
            try:
                elems = driver.find_elements(By.CSS_SELECTOR, selector)
                if elems:
                    return elems
            except Exception as exc:
                last_error = exc
        pause(0.3)

    if last_error:
        raise last_error
    raise TimeoutException(f"No selectors matched within timeout: {selectors}")


# =============================================================================
# INTERACTIVE USER INPUT
# =============================================================================

def prompt_for_output_root() -> Path:
    """
    Ask the user which top-level folder should receive the export.

    If the user presses Enter, a local default folder is used.
    """
    print("Choose the top-level folder where exported files should be written.")
    print(f"Press Enter to use the default: {DEFAULT_EXPORT_DIR}")
    raw = input("Export folder: ").strip()

    if not raw:
        output_root = DEFAULT_EXPORT_DIR
    else:
        output_root = Path(raw).expanduser()

    output_root.mkdir(parents=True, exist_ok=True)
    output_root = output_root.resolve()

    print(f"Using export folder: {output_root}")
    print()
    return output_root


def prompt_for_project_selection(projects: List[ProjectInfo]) -> List[ProjectInfo]:
    """
    Let the user choose which discovered projects to export.

    Accepted input:
    - all
    - 1,3,5
    - 2
    """
    if not projects:
        return []

    print("Discovered projects:")
    for idx, project in enumerate(projects, start=1):
        print(f"  {idx:>3}. {project.name}")
    print()

    while True:
        raw = input("Enter project numbers to export (e.g. 1,3,5) or 'all': ").strip().lower()

        if raw == "all":
            print(f"Selected all {len(projects)} projects.")
            print()
            return projects

        selected_indexes = set()
        valid = True

        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if not part.isdigit():
                valid = False
                break

            idx = int(part)
            if not (1 <= idx <= len(projects)):
                valid = False
                break

            selected_indexes.add(idx - 1)

        if valid and selected_indexes:
            selected = [projects[i] for i in sorted(selected_indexes)]
            print(f"Selected {len(selected)} project(s).")
            print()
            return selected

        print("Invalid selection. Enter 'all' or a comma-separated list such as 1,3,5.")
        print()


# =============================================================================
# LOGIN HANDLING
# =============================================================================

def ensure_logged_in(driver: WebDriver) -> None:
    """
    Open ChatGPT and let the user authenticate manually if needed.

    This supports normal login flows including Google/Microsoft/Apple/email and MFA.
    The dedicated Selenium profile preserves the session between runs.
    """
    driver.get(CHATGPT_HOME_URL)

    try:
        wait_for_document_ready(driver, timeout=30)
    except Exception:
        # Not fatal for this site.
        pass

    print()
    print("Chrome opened with the dedicated Selenium profile.")
    print(f"Profile directory: {SELENIUM_PROFILE_DIR}")
    print()
    print("If you are not already signed in to ChatGPT:")
    print("  1. Complete login in the opened Chrome window")
    print("  2. If you use Google authentication, click 'Continue with Google'")
    print("  3. Complete any MFA prompts")
    print("  4. Wait until the ChatGPT interface is fully visible")
    print()

    input("Press Enter here after ChatGPT is logged in and visible... ")

    wait_for_any_selector(
        driver,
        selectors=[
            "main",
            '[role="main"]',
            "nav",
            'a[href*="/project"]',
            'a[href*="/c/"]',
        ],
        timeout=120,
    )


# =============================================================================
# PROJECT DISCOVERY
# =============================================================================

def open_home_and_prepare_for_project_discovery(driver: WebDriver) -> None:
    """Open the ChatGPT home page and wait for the interface to settle."""
    driver.get(CHATGPT_HOME_URL)
    wait_for_document_ready(driver, timeout=PAGE_READY_TIMEOUT_SECONDS)
    wait_for_any_selector(driver, ["main", '[role="main"]', "nav"], timeout=PAGE_READY_TIMEOUT_SECONDS)
    pause(POST_NAVIGATION_PAUSE_SECONDS)


def scroll_sidebar_or_page(driver: WebDriver) -> None:
    """
    Scroll likely containers to trigger lazy loading of projects or conversations.
    """
    driver.execute_script(
        """
        const candidates = [
            document.querySelector('nav'),
            document.querySelector('main'),
            document.scrollingElement,
            document.body
        ].filter(Boolean);

        for (const el of candidates) {
            try { el.scrollTop = el.scrollHeight; } catch (e) {}
        }

        try { window.scrollTo(0, document.body.scrollHeight); } catch (e) {}
        """
    )


def extract_project_links_from_current_view(driver: WebDriver) -> List[ProjectInfo]:
    """
    Extract project links from the currently visible ChatGPT UI.

    This is best-effort. If the UI structure changes, these selectors may
    need to be updated.
    """
    selectors = [
        'a[href*="/project"]',
        'nav a[href*="/project"]',
        'main a[href*="/project"]',
        'a[href*="/g/"][href*="/project"]',
    ]

    raw_projects: List[ProjectInfo] = []

    for selector in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception:
            elems = []

        for elem in elems:
            try:
                href = safe_text(elem.get_attribute("href")).split("?")[0]
                if not href or "/project" not in href:
                    continue

                visible_name = safe_text(elem.text)
                fallback_name = href.rstrip("/").split("/")[-2]
                name = visible_name or fallback_name or "project"

                raw_projects.append(ProjectInfo(name=name, url=href))
            except StaleElementReferenceException:
                continue

    deduped: List[ProjectInfo] = []
    seen_urls: Set[str] = set()

    for project in raw_projects:
        if project.url in seen_urls:
            continue
        seen_urls.add(project.url)
        deduped.append(project)

    return deduped


def collect_projects(driver: WebDriver, max_scrolls: int = MAX_PROJECT_LIST_SCROLLS) -> List[ProjectInfo]:
    """
    Discover project folders available to the current account.

    Method:
    - open ChatGPT home
    - repeatedly scan visible project links
    - repeatedly scroll to reveal additional lazy-loaded items
    """
    open_home_and_prepare_for_project_discovery(driver)

    discovered: List[ProjectInfo] = []
    seen_urls: Set[str] = set()
    unchanged_rounds = 0
    previous_count = 0

    for _ in range(max_scrolls):
        current = extract_project_links_from_current_view(driver)

        for project in current:
            if project.url not in seen_urls:
                seen_urls.add(project.url)
                discovered.append(project)

        if len(discovered) == previous_count:
            unchanged_rounds += 1
        else:
            unchanged_rounds = 0
            previous_count = len(discovered)

        if unchanged_rounds >= 3:
            break

        scroll_sidebar_or_page(driver)
        pause(POST_SCROLL_PAUSE_SECONDS)

    discovered.sort(key=lambda p: p.name.lower())
    return discovered


# =============================================================================
# PROJECT-SPECIFIC CONVERSATION DISCOVERY
# =============================================================================

def get_project_name_from_page(driver: WebDriver, fallback: str = "project") -> str:
    """Extract the project title from the current page."""
    selectors = [
        '[data-testid="project-title"]',
        "main h1",
        "h1",
    ]

    for selector in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, selector)
            for elem in elems:
                text = safe_text(elem.text)
                if text:
                    return text
        except Exception:
            pass

    title = safe_text(driver.title)
    if title:
        return title

    return fallback


def open_project_page(driver: WebDriver, project_url: str) -> None:
    """Open one project page and wait for it to load."""
    driver.get(project_url)
    wait_for_document_ready(driver, timeout=PAGE_READY_TIMEOUT_SECONDS)
    wait_for_any_selector(driver, ["main", '[role="main"]', "nav"], timeout=PAGE_READY_TIMEOUT_SECONDS)
    pause(POST_NAVIGATION_PAUSE_SECONDS)


def extract_conversation_links_from_current_project_view(driver: WebDriver) -> List[str]:
    """
    Extract conversation URLs currently visible on a project page.
    """
    selectors = [
        'a[href*="/c/"]',
        'main a[href*="/c/"]',
        'nav a[href*="/c/"]',
    ]

    urls: List[str] = []

    for selector in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception:
            elems = []

        for elem in elems:
            try:
                href = safe_text(elem.get_attribute("href"))
                if href and "/c/" in href:
                    urls.append(href.split("?")[0])
            except StaleElementReferenceException:
                continue

    return unique_preserve_order(urls)


def collect_project_conversation_urls(
    driver: WebDriver,
    project_url: str,
    max_scrolls: int = MAX_CONVERSATION_LIST_SCROLLS,
) -> List[str]:
    """
    Enumerate conversation URLs in a given project.
    """
    open_project_page(driver, project_url)

    found_urls: List[str] = []
    seen_urls: Set[str] = set()
    unchanged_rounds = 0
    previous_count = 0

    for _ in range(max_scrolls):
        current_urls = extract_conversation_links_from_current_project_view(driver)

        for url in current_urls:
            if url not in seen_urls:
                seen_urls.add(url)
                found_urls.append(url)

        if len(found_urls) == previous_count:
            unchanged_rounds += 1
        else:
            unchanged_rounds = 0
            previous_count = len(found_urls)

        if unchanged_rounds >= 3:
            break

        scroll_sidebar_or_page(driver)
        pause(POST_SCROLL_PAUSE_SECONDS)

    return found_urls


# =============================================================================
# CONVERSATION SCRAPING
# =============================================================================

def open_conversation(driver: WebDriver, conversation_url: str) -> None:
    """Open one conversation page and wait for it to stabilize."""
    driver.get(conversation_url)
    wait_for_document_ready(driver, timeout=PAGE_READY_TIMEOUT_SECONDS)
    wait_for_any_selector(driver, ["main", '[role="main"]'], timeout=PAGE_READY_TIMEOUT_SECONDS)
    pause(POST_NAVIGATION_PAUSE_SECONDS)


def extract_conversation_title(driver: WebDriver) -> str:
    """Extract the conversation title from the page."""
    selectors = [
        "main h1",
        "h1",
    ]

    for selector in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, selector)
            for elem in elems:
                text = safe_text(elem.text)
                if text:
                    return text
        except Exception:
            pass

    title = safe_text(driver.title)
    if title:
        return title

    return "untitled"


def expand_conversation_fully(driver: WebDriver) -> None:
    """
    Best-effort attempt to force additional lazy-loaded conversation content
    to render by scrolling.
    """
    for _ in range(10):
        driver.execute_script(
            """
            try { window.scrollTo(0, document.body.scrollHeight); } catch (e) {}
            const main = document.querySelector('main');
            if (main) {
                try { main.scrollTop = main.scrollHeight; } catch (e) {}
            }
            """
        )
        pause(0.8)

    try:
        body = driver.find_element(By.TAG_NAME, "body")
        body.send_keys(Keys.HOME)
        pause(0.5)
        body.send_keys(Keys.END)
        pause(1.0)
    except Exception:
        pass


def extract_message_blocks(driver: WebDriver) -> List[WebElement]:
    """
    Locate likely message block elements.
    """
    selectors = [
        "[data-message-author-role]",
        "article",
        '[role="article"]',
    ]

    for selector in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, selector)
            if elems:
                return elems
        except Exception:
            pass

    return []


def infer_message_role(block: WebElement, text: str) -> str:
    """
    Infer whether a message came from the user or assistant.
    """
    attr_role = safe_text(block.get_attribute("data-message-author-role")).lower()
    if attr_role:
        return attr_role

    lowered = text.lower()
    if lowered.startswith("you\n") or lowered.startswith("user\n"):
        return "user"
    if lowered.startswith("chatgpt\n") or lowered.startswith("assistant\n"):
        return "assistant"

    return "unknown"


def dedupe_messages(messages: List[Message]) -> List[Message]:
    """
    Remove duplicate messages while preserving order.
    """
    deduped: List[Message] = []
    seen = set()

    for message in messages:
        cleaned = message.text.strip()
        if not cleaned:
            continue

        key = (message.role, cleaned)
        if key in seen:
            continue

        seen.add(key)
        deduped.append(Message(role=message.role, text=cleaned))

    return deduped


def extract_messages(driver: WebDriver) -> List[Message]:
    """
    Extract visible messages from the current conversation page.
    """
    expand_conversation_fully(driver)
    blocks = extract_message_blocks(driver)

    messages: List[Message] = []

    for block in blocks:
        try:
            text = safe_text(block.text)
            if not text:
                continue

            role = infer_message_role(block, text)
            messages.append(Message(role=role, text=text))
        except StaleElementReferenceException:
            continue

    return dedupe_messages(messages)


def scrape_one_conversation(driver: WebDriver, project_name: str, conversation_url: str) -> Conversation:
    """
    Scrape one conversation into a structured Conversation object.
    """
    open_conversation(driver, conversation_url)

    conversation_id = conversation_url.rstrip("/").split("/")[-1]
    title = extract_conversation_title(driver)
    messages = extract_messages(driver)

    return Conversation(
        id=conversation_id,
        url=conversation_url,
        title=title,
        project=project_name,
        messages=messages,
    )


# =============================================================================
# FILE OUTPUT
# =============================================================================

def get_project_output_dir(output_root: Path, project_name: str) -> Path:
    """Return the output directory for one project."""
    project_dir = output_root / slugify(project_name)
    project_dir.mkdir(parents=True, exist_ok=True)
    return project_dir


def get_conversation_output_path(output_root: Path, project_name: str, title: str, conv_id: str) -> Path:
    """Build the JSON file path for one conversation export."""
    project_dir = get_project_output_dir(output_root, project_name)
    filename = f"{slugify(title)}__{slugify(conv_id)}.json"
    return project_dir / filename


def save_conversation(conv: Conversation, output_root: Path) -> Path:
    """
    Save one conversation as JSON.
    """
    output_path = get_conversation_output_path(
        output_root=output_root,
        project_name=conv.project,
        title=conv.title,
        conv_id=conv.id,
    )

    payload = {
        "id": conv.id,
        "url": conv.url,
        "title": conv.title,
        "project": conv.project,
        "messages": [asdict(msg) for msg in conv.messages],
    }

    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def save_manifest(project: ProjectInfo, project_name: str, conversation_urls: List[str], output_root: Path) -> Path:
    """
    Save a manifest file describing one exported project.
    """
    project_dir = get_project_output_dir(output_root, project_name)
    manifest_path = project_dir / "_manifest.json"

    payload = {
        "project_name": project_name,
        "project_url": project.url,
        "conversation_count_found": len(conversation_urls),
        "conversation_urls": conversation_urls,
    }

    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def conversation_already_exported(output_root: Path, project_name: str, conv_id: str) -> bool:
    """
    Check whether a conversation has already been exported for this project.
    """
    project_dir = get_project_output_dir(output_root, project_name)
    pattern = f"*__{slugify(conv_id)}.json"
    matches = list(project_dir.glob(pattern))
    return bool(matches)


# =============================================================================
# HIGH-LEVEL EXPORT FLOW
# =============================================================================

def export_selected_projects(driver: WebDriver, selected_projects: List[ProjectInfo], output_root: Path) -> None:
    """
    Export all conversations for all selected projects.
    """
    for project_index, project in enumerate(selected_projects, start=1):
        print("-" * 78)
        print(f"[Project {project_index}/{len(selected_projects)}] Opening project: {project.name}")
        print(f"URL: {project.url}")

        try:
            open_project_page(driver, project.url)
            actual_project_name = get_project_name_from_page(driver, fallback=project.name)
        except Exception as exc:
            print(f"Failed to open project page: {exc}")
            continue

        print(f"Resolved project name: {actual_project_name}")

        try:
            conversation_urls = collect_project_conversation_urls(driver, project.url)
        except Exception as exc:
            print(f"Failed to collect conversations for project '{actual_project_name}': {exc}")
            continue

        print(f"Discovered {len(conversation_urls)} conversation URL(s) in project '{actual_project_name}'")

        if WRITE_MANIFEST_FILE:
            try:
                manifest_path = save_manifest(project, actual_project_name, conversation_urls, output_root)
                print(f"Saved manifest: {manifest_path}")
            except Exception as exc:
                print(f"Warning: failed to save manifest for '{actual_project_name}': {exc}")

        if not conversation_urls:
            print("No conversation URLs found for this project.")
            continue

        for conv_index, conversation_url in enumerate(conversation_urls, start=1):
            conv_id = conversation_url.rstrip("/").split("/")[-1]

            if SKIP_EXISTING_EXPORTS and conversation_already_exported(output_root, actual_project_name, conv_id):
                print(f"  [{conv_index}/{len(conversation_urls)}] Skipping existing export for conversation {conv_id}")
                continue

            print(f"  [{conv_index}/{len(conversation_urls)}] Scraping conversation: {conversation_url}")

            try:
                conversation = scrape_one_conversation(driver, actual_project_name, conversation_url)

                if not conversation.messages:
                    print("    Warning: no messages extracted from this conversation")

                saved_path = save_conversation(conversation, output_root)
                print(f"    Saved: {saved_path}")
            except Exception as exc:
                print(f"    Failed: {exc}")


def main() -> int:
    """
    Main program flow.

    Steps:
    1. Start Chrome with a dedicated Selenium profile
    2. Let the user log in manually if needed
    3. Prompt for output folder
    4. Discover projects
    5. Let the user choose projects
    6. Export conversations
    """
    print_banner()

    try:
        driver = build_driver()
    except WebDriverException as exc:
        print("Failed to start Chrome through Selenium.")
        print(f"Reason: {exc}")
        print()
        print(f"Check ChromeDriver log for more details: {CHROMEDRIVER_LOG_PATH}")
        return 1

    try:
        ensure_logged_in(driver)

        output_root = prompt_for_output_root()

        print("Enumerating ChatGPT projects...")
        projects = collect_projects(driver)

        if not projects:
            print("No projects were discovered.")
            print()
            print("Likely causes:")
            print("- The current ChatGPT UI structure differs from the selectors in this script")
            print("- Projects are not visible in the current page state")
            print("- The account may not have any projects")
            print()
            print("If needed, inspect the page DOM and update project selectors.")
            return 1

        print(f"Discovered {len(projects)} project(s).")
        print()

        selected_projects = prompt_for_project_selection(projects)
        if not selected_projects:
            print("No valid projects selected.")
            return 1

        print("Beginning export...")
        print()
        export_selected_projects(driver, selected_projects, output_root)

        print()
        print("=" * 78)
        print("Export complete.")
        print(f"Output root: {output_root}")
        print("=" * 78)
        return 0

    finally:
        try:
            driver.quit()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())