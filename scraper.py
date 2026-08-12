import json
import sys
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

BASE_URL = "https://ekantipur.com"
ENTERTAINMENT_URL = f"{BASE_URL}/entertainment"
CARTOON_URL = f"{BASE_URL}/cartoon" 


def log(msg: str) -> None:
    """Print progress/debug info to stderr so it doesn't pollute stdout/JSON."""
    print(f"[scraper] {msg}", file=sys.stderr)


def make_absolute(url: str | None) -> str | None:
    """eKantipur sometimes uses relative URLs for images; normalize to absolute."""
    if not url:
        return None
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE_URL + url
    return url


def extract_entertainment_news(page) -> list[dict]:
    """
    Extract the top 5 entertainment articles.
    """
    log(f"Navigating to {ENTERTAINMENT_URL}")
    page.goto(ENTERTAINMENT_URL, wait_until="domcontentloaded")

    try:
        page.wait_for_selector("div.category", timeout=15000)
    except PlaywrightTimeoutError:
        log("WARNING: timed out waiting for div.category cards to appear")

    # Give lazy-loaded images a chance to start loading.
    page.mouse.wheel(0, 1500)
    page.wait_for_timeout(1000)

    cards = page.query_selector_all("div.category")
    log(f"Found {len(cards)} div.category cards on the page")

    results = []
    for card in cards:
        if len(results) >= 5:
            break

        record = {
            "title": None,
            "image_url": None,
            "category": "मनोरञ्जन",  # static: this is the entertainment section
            "author": None,
        }

        # --- title + confirm this card actually has a headline link ---
        try:
            title_el = card.query_selector("div.category-description h2 a")
            if not title_el:
                # Not every div.category on the page is a news card (some
                # are ads/section headers) — skip if there's no headline.
                continue
            record["title"] = (title_el.text_content() or "").strip() or None
        except Exception as e:
            log(f"WARNING: title extraction failed: {e}")
            continue

        if not record["title"]:
            continue

        # --- author ---
        try:
            author_el = card.query_selector("div.category-description div.author-name")
            if author_el:
                author_text = (author_el.text_content() or "").strip()
                record["author"] = author_text if author_text else None
        except Exception as e:
            log(f"WARNING: author extraction failed for '{record['title']}': {e}")

        # --- image_url ---
        try:
            img_el = card.query_selector("div.category-image img")
            if img_el:
                src = (
                    img_el.get_attribute("src")
                    or img_el.get_attribute("data-src")  # common lazy-load attr
                    or img_el.get_attribute("data-lazy-src")
                )
                record["image_url"] = make_absolute(src)
        except Exception as e:
            log(f"WARNING: image extraction failed for '{record['title']}': {e}")

        results.append(record)
        log(f"  -> {record['title'][:50]!r} | author={record['author']} | img={'yes' if record['image_url'] else 'no'}")

    return results


def extract_cartoon_of_the_day(page) -> dict:
    """
    Extract the "Cartoon of the Day" from the cartoon section.
    """
    log(f"Navigating to {CARTOON_URL}")
    page.goto(CARTOON_URL, wait_until="domcontentloaded")

    try:
        page.wait_for_selector("section.cartoon-main-wrapper div.col-lg-4", timeout=15000)
    except PlaywrightTimeoutError:
        log("WARNING: timed out waiting for cartoon cards to appear")

    page.wait_for_timeout(1000)

    result = {"title": None, "image_url": None, "author": None}

    try:
        # First card in the grid = today's / most recent cartoon.
        first_card = page.query_selector("section.cartoon-main-wrapper div.row.g-5 > div.col-lg-4")
        if not first_card:
            log("WARNING: could not find any div.col-lg-4 cartoon card")
            return result

        # image
        img_el = first_card.query_selector("div.cartoon-image img")
        if img_el:
            src = img_el.get_attribute("src") or img_el.get_attribute("data-src")
            result["image_url"] = make_absolute(src)

        # caption -> title + author
        caption_el = first_card.query_selector("div.cartoon-description p")
        caption_text = (caption_el.text_content() or "").strip() if caption_el else ""

        if caption_text:
            if " - " in caption_text:
                title_part, author_part = caption_text.split(" - ", 1)
                result["title"] = title_part.strip() or None
                author_clean = author_part.strip()
                result["author"] = author_clean if author_clean else None
            else:
                result["title"] = caption_text
    except Exception as e:
        log(f"WARNING: cartoon extraction failed: {e}")

    log(f"Cartoon of the day -> title={result['title']!r} author={result['author']!r}")
    return result


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ))

        entertainment_news = extract_entertainment_news(page)
        cartoon_of_the_day = extract_cartoon_of_the_day(page)

        browser.close()

    output = {
        "entertainment_news": entertainment_news,
        "cartoon_of_the_day": cartoon_of_the_day,
    }

    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    log(f"Wrote output.json with {len(entertainment_news)} articles + 1 cartoon")


if __name__ == "__main__":
    main()