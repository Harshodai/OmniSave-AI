"""
export_with_cookies.py

FULLY AUTOMATED LinkedIn Saved Posts Export
Uses existing cookies - NO Chrome debug mode needed!

This script:
1. Uses your existing LinkedIn cookies from cookies.json
2. Fetches the saved posts page
3. Extracts what's visible in initial load (~20 posts)

For FULL export (100+ posts), we need browser automation.
Run: py full_export_interactive.py
"""

import requests
import json
import re
import sys
from datetime import datetime

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

COOKIE_FILE = "cookies.json"

def load_session():
    """Create session with LinkedIn cookies."""
    with open(COOKIE_FILE, "r", encoding="utf-8") as f:
        cookies = json.load(f)
    
    session = requests.Session()
    for c in cookies:
        session.cookies.set(
            c["name"], 
            c["value"], 
            domain=c.get("domain", ".linkedin.com"),
            path=c.get("path", "/")
        )
    
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    
    return session

def extract_posts(html):
    """Extract post URNs from HTML."""
    urns = set()
    patterns = [
        r'urn:li:activity:(\d+)',
        r'urn:li:ugcPost:(\d+)', 
        r'urn:li:share:(\d+)',
    ]
    
    for pattern in patterns:
        for match in re.finditer(pattern, html):
            urn_type = pattern.split(':')[2].split(':')[0]
            urns.add(f"urn:li:{urn_type}:{match.group(1)}")
    
    return list(urns)

def main():
    print("="*60)
    print("OmniSave AI - Cookie-Based Export")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    print("\n[1/3] Loading cookies...")
    try:
        session = load_session()
    except FileNotFoundError:
        print("[ERROR] cookies.json not found!")
        print("[TIP]   Run: py extract_cookies_cdp.py")
        return
    
    print(f"      Loaded cookies from {COOKIE_FILE}")
    
    print("\n[2/3] Fetching LinkedIn Saved Posts...")
    url = "https://www.linkedin.com/my-items/saved-posts/?savedPostType=ALL"
    response = session.get(url, timeout=30)
    
    if response.status_code != 200:
        print(f"[ERROR] Failed to fetch: {response.status_code}")
        return
    
    if "authwall" in response.url or "/login" in response.url:
        print("[ERROR] Cookies expired - need to refresh")
        print("[TIP]   Log in to LinkedIn in Chrome, then run: py extract_cookies_cdp.py")
        return
    
    print(f"      Fetched {len(response.text):,} bytes")
    
    # Save HTML for reference
    with open("linkedin_saved_posts.html", "w", encoding="utf-8") as f:
        f.write(response.text)
    
    print("\n[3/3] Extracting posts...")
    urns = extract_posts(response.text)
    
    posts = [{
        "urn": urn,
        "url": f"https://www.linkedin.com/feed/update/{urn}/",
        "extracted_at": datetime.now().isoformat()
    } for urn in urns]
    
    # Save export
    export = {
        "exported_at": datetime.now().isoformat(),
        "method": "cookie_based_quick_export",
        "total_count": len(posts),
        "note": "This is a quick export. For full 100+ posts, need browser scrolling.",
        "posts": posts
    }
    
    with open("all_saved_posts.json", "w", encoding="utf-8") as f:
        json.dump(export, f, indent=2)
    
    print(f"\n{'='*60}")
    print(f"EXPORTED {len(posts)} POSTS")
    print(f"{'='*60}")
    print(f"\nSaved to: all_saved_posts.json")
    
    if posts:
        print("\nSample:")
        for p in posts[:5]:
            print(f"  • {p['url']}")
    
    if len(posts) < 50:
        print(f"\n[NOTE] Only {len(posts)} posts extracted (initial page load).")
        print("       For FULL export with scrolling, you need Chrome debug mode.")

if __name__ == "__main__":
    main()
