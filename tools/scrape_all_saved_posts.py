"""
scrape_all_saved_posts.py

HIGH-SPEED, RELIABLE LinkedIn Saved Posts Export using Chrome DevTools Protocol.
Optimized for extracting 100+ posts quickly with robust error handling.

USAGE:
1. Close all Chrome windows
2. Run: chrome.exe --remote-debugging-port=9222 --remote-allow-origins=* --user-data-dir="C:\\temp\\chrome-debug"
3. Log in to LinkedIn, go to https://www.linkedin.com/my-items/saved-posts/
4. Run: py scrape_all_saved_posts.py
"""

import requests
import json
import time
import re
import sys
from datetime import datetime
from typing import Set, List, Dict, Optional

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Configuration
CDP_URL = "http://localhost:9222"
SCROLL_DELAY = 0.8       # Seconds between scrolls (optimized for speed)
MAX_SCROLLS = 50         # Maximum scroll attempts
NO_NEW_THRESHOLD = 5     # Stop after N scrolls with no new posts
BATCH_SIZE = 3           # Scrolls before extracting (batching = faster)


def get_chrome_pages() -> Optional[List[Dict]]:
    """Get list of open Chrome pages via CDP."""
    try:
        response = requests.get(f"{CDP_URL}/json", timeout=5)
        return response.json()
    except requests.RequestException as e:
        print(f"\n[ERROR] Cannot connect to Chrome CDP")
        print(f"        {e}")
        print(f"\n[TIP] Start Chrome with:")
        print(f'      chrome.exe --remote-debugging-port=9222 --remote-allow-origins=* --user-data-dir="C:\\temp\\chrome-debug"')
        return None


def find_linkedin_page(pages: List[Dict]) -> Optional[Dict]:
    """Find LinkedIn saved posts page."""
    for page in pages:
        url = page.get("url", "")
        if "linkedin.com/my-items" in url:
            return page
        if "linkedin.com" in url and "saved" in url.lower():
            return page
    # Fallback: any LinkedIn page
    for page in pages:
        if "linkedin.com" in page.get("url", ""):
            return page
    return None


class CDPConnection:
    """High-performance CDP WebSocket connection manager."""
    
    def __init__(self, ws_url: str):
        import websocket
        self.ws = websocket.create_connection(ws_url, timeout=60)
        self.cmd_id = 0
    
    def send(self, method: str, params: Dict = None) -> Dict:
        """Send CDP command and get response."""
        self.cmd_id += 1
        self.ws.send(json.dumps({
            "id": self.cmd_id,
            "method": method,
            "params": params or {}
        }))
        return json.loads(self.ws.recv())
    
    def scroll_page(self, amount: float = 0.85):
        """Scroll down by percentage of viewport."""
        self.send("Runtime.evaluate", {
            "expression": f"window.scrollBy(0, window.innerHeight * {amount})"
        })
    
    def scroll_to_bottom(self):
        """Quick scroll to very bottom."""
        self.send("Runtime.evaluate", {
            "expression": "window.scrollTo(0, document.body.scrollHeight)"
        })
    
    def get_scroll_position(self) -> tuple:
        """Get current scroll position and max height."""
        result = self.send("Runtime.evaluate", {
            "expression": "JSON.stringify({scroll: window.scrollY, max: document.body.scrollHeight, viewport: window.innerHeight})"
        })
        try:
            data = json.loads(result["result"]["result"]["value"])
            return data["scroll"], data["max"], data["viewport"]
        except:
            return 0, 10000, 800
    
    def extract_html(self) -> str:
        """Get current page HTML."""
        result = self.send("Runtime.evaluate", {
            "expression": "document.documentElement.outerHTML"
        })
        try:
            return result["result"]["result"]["value"]
        except:
            return ""
    
    def close(self):
        """Close connection."""
        try:
            self.ws.close()
        except:
            pass


def extract_post_urns(html: str) -> Set[str]:
    """Extract all post URNs from HTML content."""
    urns = set()
    
    patterns = [
        r'urn:li:activity:(\d+)',
        r'urn:li:ugcPost:(\d+)', 
        r'urn:li:share:(\d+)',
    ]
    
    for pattern in patterns:
        for match in re.finditer(pattern, html):
            urn_type = pattern.split(':')[2].split(':')[0]
            full_urn = f"urn:li:{urn_type}:{match.group(1)}"
            urns.add(full_urn)
    
    return urns


def extract_post_metadata(html: str, urn: str) -> Dict:
    """Extract metadata for a specific post from HTML."""
    # Basic extraction - we can enhance this later
    return {
        "urn": urn,
        "url": f"https://www.linkedin.com/feed/update/{urn}/",
        "extracted_at": datetime.now().isoformat()
    }


def scroll_and_extract(cdp: CDPConnection) -> List[Dict]:
    """Main extraction loop - optimized for speed and reliability."""
    
    all_urns: Set[str] = set()
    no_new_count = 0
    scroll_count = 0
    
    print(f"\n{'='*60}")
    print("LINKEDIN SAVED POSTS EXPORT")
    print(f"{'='*60}")
    print(f"Config: scroll_delay={SCROLL_DELAY}s, max_scrolls={MAX_SCROLLS}")
    print(f"{'='*60}\n")
    
    start_time = time.time()
    
    # Initial extraction
    html = cdp.extract_html()
    initial_urns = extract_post_urns(html)
    all_urns.update(initial_urns)
    print(f"[START] Initial posts found: {len(all_urns)}")
    
    while scroll_count < MAX_SCROLLS:
        # Batch scrolling for speed
        for _ in range(BATCH_SIZE):
            cdp.scroll_page()
            time.sleep(SCROLL_DELAY)
            scroll_count += 1
        
        # Extract after batch
        html = cdp.extract_html()
        new_urns = extract_post_urns(html)
        new_count = len(new_urns - all_urns)
        all_urns.update(new_urns)
        
        # Progress bar
        scroll_pos, max_height, viewport = cdp.get_scroll_position()
        progress = min(100, int((scroll_pos + viewport) / max_height * 100))
        
        elapsed = time.time() - start_time
        rate = len(all_urns) / elapsed if elapsed > 0 else 0
        
        bar = "█" * (progress // 5) + "░" * (20 - progress // 5)
        print(f"\r[{bar}] {progress:3d}% | Posts: {len(all_urns):4d} | +{new_count} new | {rate:.1f}/sec ", end="", flush=True)
        
        # Check if we've reached the end
        if new_count == 0:
            no_new_count += 1
            if no_new_count >= NO_NEW_THRESHOLD:
                print(f"\n\n[DONE] Reached end of posts (no new posts in {NO_NEW_THRESHOLD} scrolls)")
                break
        else:
            no_new_count = 0
        
        # Check if at bottom
        if scroll_pos + viewport >= max_height - 100:
            print(f"\n\n[DONE] Reached bottom of page")
            break
    
    # Final stats
    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"EXTRACTION COMPLETE")
    print(f"{'='*60}")
    print(f"Total posts:  {len(all_urns)}")
    print(f"Time taken:   {elapsed:.1f} seconds")
    print(f"Speed:        {len(all_urns)/elapsed:.1f} posts/second")
    print(f"Scrolls:      {scroll_count}")
    print(f"{'='*60}\n")
    
    # Convert to list of dicts
    posts = []
    for urn in all_urns:
        posts.append({
            "urn": urn,
            "url": f"https://www.linkedin.com/feed/update/{urn}/",
            "author": "Unknown",
            "content": "",
            "extracted_at": datetime.now().isoformat()
        })
    
    return posts


def save_export(posts: List[Dict], filename: str = "all_saved_posts.json"):
    """Save posts to JSON file."""
    export_data = {
        "exported_at": datetime.now().isoformat(),
        "source": "linkedin_saved_posts",
        "total_count": len(posts),
        "posts": posts
    }
    
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(export_data, f, indent=2, ensure_ascii=False)
    
    print(f"[SAVED] {filename} ({len(posts)} posts)")
    return filename


def main():
    print("\n" + "="*60)
    print("OmniSave AI - LinkedIn Full Export")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    # Step 1: Connect to Chrome
    print("\n[1/3] Connecting to Chrome...")
    pages = get_chrome_pages()
    
    if not pages:
        return
    
    print(f"      Found {len(pages)} browser tabs")
    
    # Step 2: Find LinkedIn page
    print("\n[2/3] Finding LinkedIn Saved Posts page...")
    linkedin_page = find_linkedin_page(pages)
    
    if not linkedin_page:
        print("\n[ERROR] No LinkedIn page found!")
        print("[TIP]   Open: https://www.linkedin.com/my-items/saved-posts/")
        return
    
    print(f"      Found: {linkedin_page['url'][:60]}...")
    
    # Step 3: Extract posts
    print("\n[3/3] Extracting posts...")
    
    try:
        cdp = CDPConnection(linkedin_page["webSocketDebuggerUrl"])
        posts = scroll_and_extract(cdp)
        cdp.close()
        
        if posts:
            save_export(posts)
            
            print("\n" + "="*60)
            print("SUCCESS! Your saved posts have been exported.")
            print("="*60)
            print("\nSample URLs:")
            for p in posts[:5]:
                print(f"  • {p['url']}")
            if len(posts) > 5:
                print(f"  ... and {len(posts) - 5} more")
        else:
            print("\n[WARNING] No posts extracted. Make sure you're on the Saved Posts page.")
            
    except ImportError:
        print("\n[ERROR] websocket-client not installed")
        print("[FIX]   Run: py -m pip install websocket-client")
    except Exception as e:
        print(f"\n[ERROR] Export failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
