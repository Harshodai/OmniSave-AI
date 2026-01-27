"""
scraper.py

This module handles the logic for making authenticated requests to LinkedIn.
It loads cookies from the mounted 'cookies.json' file to impersonate the user.
"""

import requests
import json
import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

COOKIE_FILE_PATH = "/app/cookies.json"

def get_authenticated_session() -> requests.Session:
    """
    Creates a requests.Session and loads LinkedIn cookies from the JSON file.
    
    Returns:
        requests.Session: An authenticated session object.
    """
    session = requests.Session()
    
    # Default User-Agent
    ua_string = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
    
    # Try to load real User-Agent from host extraction
    ua_path = "/app/user_agent.json"
    if os.path.exists(ua_path):
        try:
            with open(ua_path, "r") as f:
                ua_data = json.load(f)
                if "User-Agent" in ua_data:
                    ua_string = ua_data["User-Agent"]
                    logger.info("Loaded custom User-Agent from file.")
        except Exception as e:
            logger.warning(f"Failed to load user_agent.json: {e}")

    session.headers.update({
        "User-Agent": ua_string,
        "Accept-Language": "en-US,en;q=0.9",
    })

    if not os.path.exists(COOKIE_FILE_PATH):
        logger.error(f"Cookie file not found at {COOKIE_FILE_PATH}. Scraping will fail.")
        return session

    try:
        with open(COOKIE_FILE_PATH, "r") as f:
            cookies = json.load(f)
            
        # Load cookies into the session
        for c in cookies:
            # We map name, value, and domain. 
            # 'domain' in cookies.json might start with '.', requests handles this.
            session.cookies.set(c["name"], c["value"], domain=c["domain"], path=c["path"])
            
        logger.info(f"Loaded {len(cookies)} cookies into session.")
        
    except Exception as e:
        logger.error(f"Failed to load cookies: {e}")

    return session

def fetch_post_content(url: str) -> Optional[dict]:
    """
    Fetches and parses the full content of a LinkedIn post.
    
    Args:
        url (str): The full URL of the post.
    
    Returns:
        dict: Post data dict with keys 'content', 'image_url', 'author', etc., or None.
    """
    session = get_authenticated_session()
    
    try:
        logger.info(f"Fetching URL: {url}")
        response = session.get(url, timeout=15)
        response.raise_for_status()
        html_content = response.text
        
        # Reuse the robust extraction logic
        # The single post page structure is similar to the feed
        posts = extract_posts_from_html(html_content, limit=5)
        
        if posts:
            # Return the most relevant post (usually the first one, or one matching the URN)
            # Todo: precise URN matching if needed, but for now first valid post is likely it.
            logger.info(f"Successfully parsed post data from {url}")
            return posts[0]
            
        logger.warning(f"No structured post data found in {url}")
        return None
        
    except requests.RequestException as e:
        logger.error(f"Failed to fetch {url}: {e}")
        return None

def scrape_saved_posts(limit: int = 50) -> list[dict]:
    """
    Scrapes the user's 'Saved Posts' from LinkedIn using Playwright.
    Robust against cookie expiry by using persistent context.
    
    Args:
        limit (int): Max number of posts to find.
    
    Returns:
        list[dict]: List of post data dictionaries.
    """
    logger.info("Starting Playwright Scraper for Saved Posts...")
    
    try:
        from playwright.sync_api import sync_playwright
        
        with sync_playwright() as p:
            # Launch persistent context
            # Notes:
            # - Headless=True for Docker
            # - user_data_dir is mounted volume for persistence
            browser = p.chromium.launch_persistent_context(
                user_data_dir="/app/linkedin_browser_profile",
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox"],
                viewport={"width": 1280, "height": 800}
            )
            
            page = browser.pages[0] if browser.pages else browser.new_page()
            
            # Load fresh cookies if available (fixes expiry)
            if os.path.exists(COOKIE_FILE_PATH):
                try:
                    with open(COOKIE_FILE_PATH, "r") as f:
                        cookies = json.load(f)
                    
                    # Convert to Playwright format
                    pw_cookies = []
                    for c in cookies:
                        pw_cookie = {
                            "name": c["name"],
                            "value": c["value"],
                            "domain": c.get("domain", ".linkedin.com"),
                            "path": c.get("path", "/"),
                        }
                        if "expirationDate" in c:
                            pw_cookie["expires"] = c["expirationDate"]
                        pw_cookies.append(pw_cookie)
                        
                    browser.add_cookies(pw_cookies)
                    logger.info(f"Loaded {len(pw_cookies)} cookies into browser context.")
                except Exception as e:
                    logger.warning(f"Failed to load cookies: {e}")
            
            # Go to saved posts
            logger.info("Navigating to LinkedIn Saved Posts...")
            page.goto("https://www.linkedin.com/my-items/saved-posts/", wait_until="domcontentloaded")
            
            # Check auth
            if "login" in page.url or "authwall" in page.url:
                logger.error("Playwright: Redirected to Login/Authwall. Cookies expired.")
                page.screenshot(path="/app/static/debug_login.png")
                browser.close()
                return []
                
            page.wait_for_timeout(5000) # Wait for initial load
            
            # DEBUG: Take a screenshot of what we see
            page.screenshot(path="/app/static/debug_dashboard.png")
            logger.info("Saved debug screenshot to /app/static/debug_dashboard.png")
            
            # Scroll logic
            logger.info("Scrolling to load posts...")
            import time
            import re
            
            posts = []
            seen_urns = set()
            scroll_attempts = 0
            
            # Simple scroll loop (up to limit)
            while len(posts) < limit and scroll_attempts < 15:
                # Scroll
                try:
                    page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
                    # Wait for stability - networkidle is safer than just time
                    try:
                        page.wait_for_load_state("networkidle", timeout=2000)
                    except:
                        time.sleep(1) # Fallback if network matches never settle
                        
                    scroll_attempts += 1
                    
                    # Extract
                    content = page.content()
                    new_posts = extract_posts_from_html(content, limit)
                    
                    added_count = 0
                    for post in new_posts:
                        # Use URL as unique key
                        if post['url'] not in seen_urns:
                            seen_urns.add(post['url'])
                            posts.append(post)
                            added_count += 1
                    
                    logger.info(f"Scroll {scroll_attempts}: Found {added_count} new posts (Total: {len(posts)})")
                except Exception as e:
                    logger.warning(f"Error during scroll/extract: {e}")
                    time.sleep(1)
                    continue
                
                if len(posts) >= limit:
                    break
                    
            browser.close()
            return posts[:limit]
            
    except ImportError:
        logger.error("Playwright not installed in environment.")
        return []
    except Exception as e:
        logger.error(f"Playwright Sync Error: {e}")
        return []


def extract_posts_from_html(html_content: str, limit: int = 50) -> list[dict]:
    """
    Extract post data from LinkedIn My Items HTML page.
    
    LinkedIn embeds data in multiple formats:
    1. URNs directly in the HTML (urn:li:activity:XXX, urn:li:ugcPost:XXX)
    2. JSON blobs in <code> tags with bpr-guid IDs
    3. React state in script tags
    
    Args:
        html_content (str): Raw HTML from the page
        limit (int): Maximum posts to extract
    
    Returns:
        list[dict]: List of post data dictionaries
    """
    import re
    import json
    
    posts = []
    seen_urns = set()
    
    # Strategy 1: Extract URNs directly from HTML using regex
    # This catches all activity and ugcPost URNs on the page
    urn_patterns = [
        r'urn:li:activity:(\d+)',
        r'urn:li:ugcPost:(\d+)',
        r'urn:li:share:(\d+)',
    ]
    
    for pattern in urn_patterns:
        matches = re.findall(pattern, html_content)
        urn_type = pattern.split(':')[2].split(':')[0]  # Extract 'activity', 'ugcPost', etc.
        
        for match_id in matches:
            full_urn = f"urn:li:{urn_type}:{match_id}"
            if full_urn not in seen_urns:
                seen_urns.add(full_urn)
                url = f"https://www.linkedin.com/feed/update/{full_urn}/"
                posts.append({
                    "url": url,
                    "author": "Unknown",  # Will be enriched later if needed
                    "content": "",
                    "image_url": None,
                    "file_url": None,
                    "timestamp": "Synced"
                })
    
    logger.info(f"Strategy 1 (URN regex): Found {len(posts)} unique post URNs")
    
    # Strategy 2: Parse embedded JSON blobs in <code> tags
    # LinkedIn stores API responses in <code id="bpr-guid-XXX">JSON</code>
    code_pattern = r'<code[^>]*id="bpr-guid-\d+"[^>]*>(.*?)</code>'
    json_blobs = re.findall(code_pattern, html_content, re.DOTALL)
    
    for blob in json_blobs:
        try:
            # Unescape HTML entities
            unescaped = blob.replace('&quot;', '"').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
            data = json.loads(unescaped)
            
            if isinstance(data, dict) and "included" in data:
                for item in data["included"]:
                    entity_urn = item.get("entityUrn", "")
                    
                    if any(t in entity_urn for t in ["activity:", "ugcPost:", "share:"]):
                        if entity_urn not in seen_urns:
                            seen_urns.add(entity_urn)
                            
                            # Extract additional data if available
                            author = extract_author_from_item(item, data.get("included", []))
                            content = extract_content_from_item(item)
                            
                            posts.append({
                                "url": f"https://www.linkedin.com/feed/update/{entity_urn}/",
                                "author": author,
                                "content": content[:5000] if content else "",
                                "image_url": None,
                                "file_url": None,
                                "timestamp": str(item.get("postedAt", "Synced"))
                            })
        except (json.JSONDecodeError, TypeError):
            continue
    
    logger.info(f"Strategy 2 (JSON blobs): Total posts now {len(posts)}")
    
    # Return limited results
    return posts[:limit]


def extract_author_from_item(item: dict, included: list) -> str:
    """Extract author name from a LinkedIn item."""
    # Try direct actor reference
    actor = item.get("actor")
    if isinstance(actor, dict):
        name = actor.get("name")
        if isinstance(name, dict):
            return name.get("text", "Unknown")
        elif isinstance(name, str):
            return name
    
    # Try actor URN reference
    actor_urn = item.get("*actor") or item.get("actor")
    if isinstance(actor_urn, str):
        # Look up in included array
        for inc in included:
            if inc.get("entityUrn") == actor_urn:
                name = inc.get("name") or inc.get("title", {}).get("text")
                if name:
                    return name if isinstance(name, str) else name.get("text", "Unknown")
    
    return "Unknown"


def extract_content_from_item(item: dict) -> str:
    """Extract text content from a LinkedIn item."""
    # Try commentary
    commentary = item.get("commentary")
    if isinstance(commentary, dict):
        return commentary.get("text", "")
    elif isinstance(commentary, str):
        return commentary
    
    # Try text field
    text = item.get("text")
    if isinstance(text, dict):
        return text.get("text", "")
    elif isinstance(text, str):
        return text
    
    # Try content field
    content = item.get("content")
    if isinstance(content, dict):
        return content.get("text", "")
    elif isinstance(content, str):
        return content
    
    return ""

def parse_graphql_saved_posts(data: dict) -> list[dict]:
    """
    Parse LinkedIn GraphQL response to extract saved post data.
    
    Args:
        data (dict): Raw GraphQL response JSON
    
    Returns:
        list[dict]: List of post dictionaries with url, author, content, etc.
    """
    posts = []
    
    # GraphQL response has 'included' array with all entities
    included = data.get("included", [])
    
    # Build a lookup of URNs to data
    urn_lookup = {}
    for item in included:
        urn = item.get("entityUrn") or item.get("urn")
        if urn:
            urn_lookup[urn] = item
    
    # Find activity/share/ugcPost items
    for item in included:
        entity_urn = item.get("entityUrn", "")
        
        # Look for posts (activities, shares, ugcPosts)
        if any(t in entity_urn for t in ["activity:", "share:", "ugcPost:"]):
            post_data = extract_post_data(item, urn_lookup)
            if post_data and post_data.get("url"):
                posts.append(post_data)
        
        # Also check for 'feedUpdate' items which contain post references
        if "feedUpdate" in entity_urn.lower():
            # Try to extract the actual post URN
            inner_urn = item.get("*actor") or item.get("actor") or item.get("*content")
            if inner_urn and inner_urn in urn_lookup:
                post_data = extract_post_data(urn_lookup[inner_urn], urn_lookup)
                if post_data and post_data.get("url"):
                    posts.append(post_data)
    
    # Deduplicate by URL
    seen_urls = set()
    unique_posts = []
    for post in posts:
        if post["url"] not in seen_urls:
            seen_urls.add(post["url"])
            unique_posts.append(post)
    
    return unique_posts

def extract_post_data(item: dict, urn_lookup: dict) -> Optional[dict]:
    """
    Extract structured post data from a LinkedIn entity.
    
    Args:
        item (dict): The entity dict
        urn_lookup (dict): Lookup table for resolving references
    
    Returns:
        dict: Post data or None
    """
    entity_urn = item.get("entityUrn", "")
    
    # Build URL from URN
    url = None
    if any(t in entity_urn for t in ["activity:", "share:", "ugcPost:"]):
        url = f"https://www.linkedin.com/feed/update/{entity_urn}/"
    
    if not url:
        return None
    
    # Extract author info
    author = "Unknown"
    author_urn = item.get("*actor") or item.get("actor")
    if isinstance(author_urn, str) and author_urn in urn_lookup:
        author_data = urn_lookup[author_urn]
        author = author_data.get("name") or author_data.get("title", {}).get("text", "Unknown")
    elif isinstance(item.get("actor"), dict):
        author = item["actor"].get("name", {}).get("text", "Unknown")
    
    # Extract content/commentary
    content = ""
    commentary = item.get("commentary") or item.get("text") or item.get("content")
    if isinstance(commentary, dict):
        content = commentary.get("text", "")
    elif isinstance(commentary, str):
        content = commentary
    
    # Try alternative content locations
    if not content:
        if "headline" in item:
            content = item.get("headline", {}).get("text", "")
        elif "summary" in item:
            content = item.get("summary", {}).get("text", "")
    
    # Extract image URL if present
    image_url = None
    images = item.get("images") or item.get("*images")
    if images and isinstance(images, list) and len(images) > 0:
        first_image = images[0]
        if isinstance(first_image, str) and first_image in urn_lookup:
            img_data = urn_lookup[first_image]
            image_url = img_data.get("url")
        elif isinstance(first_image, dict):
            image_url = first_image.get("url")
    
    # Extract timestamp
    timestamp = item.get("postedAt") or item.get("createdAt") or "Unknown"
    
    return {
        "url": url,
        "author": author,
        "content": content[:5000] if content else "",  # Truncate for safety
        "image_url": image_url,
        "file_url": None,
        "timestamp": str(timestamp)
    }

