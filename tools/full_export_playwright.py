"""
full_export_playwright.py

FULLY AUTOMATED LinkedIn Export using Playwright.
Uses a separate browser profile so you DON'T need to close your Chrome!

Install: py -m pip install playwright && py -m playwright install chromium

Run: py full_export_playwright.py
"""

import json
import re
import sys
from datetime import datetime

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

def main():
    print("\n" + "="*60)
    print("OmniSave AI - Full Automated Export (Playwright)")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("\n[ERROR] Playwright not installed!")
        print("[FIX]   Run: py -m pip install playwright")
        return

    print("\n[1/4] Connecting to your existing Chrome...")
    
    with sync_playwright() as p:
        browser = None
        context = None
        
        # Method 1: Connect to existing Chrome (Primary)
        try:
            browser = p.chromium.connect_over_cdp("http://localhost:9222")
            context = browser.contexts[0]
            print("      [SUCCESS] Connected to your OPEN Chrome! Using existing login.")
        except Exception as e:
            print("\n[ERROR] Could not connect to your browser!")
            print("      Make sure Chrome is running with:")
            print(r'      chrome.exe --remote-debugging-port=9222 --user-data-dir="C:\chrome-debug"')
            print(f"      Details: {e}")
            
            # Use fallback only if explicit (User wants existing browser, so maybe just exit?)
            # User said: "remove cookie extractor... make sure... it needs to capture from my linkedin page"
            # So if we can't connect, we should probably stop and tell them to open Chrome correctly.
            print("\n[STOPPING] Please restart Chrome with the debug port and try again.")
            return

        # Get the page
        # Note: In CDP, we might attach to the active tab or a new one.
        # Let's try to find an existing LinkedIn tab first.
        page = None
        for pg in context.pages:
            if "linkedin.com" in pg.url:
                page = pg
                print(f"      Found existing LinkedIn tab: {pg.url[:60]}...")
                break
        
        if not page:
            print("      Opening new tab in your browser...")
            page = context.new_page()
        
        # Navigate (only if not already there)
        print("\n[2/4] Verifying LinkedIn Saved Posts...")
        if "my-items/saved-posts" not in page.url:
            page.goto("https://www.linkedin.com/my-items/saved-posts/?savedPostType=ALL")
        else:
            print("      Already on Saved Posts page.")
            
        page.wait_for_load_state("domcontentloaded")
        
        # No cookie loading needed - we are in the user's session!
        
        if "login" in page.url or "authwall" in page.url:
            print("\n[ERROR] It seems you are not logged in!")
            print("      Please log in to LinkedIn in this browser window, then run the script again.")
            return
        
        print(f"      Page ready")
        
        # Scroll and extract
        print("\n[3/4] Scrolling to load all posts...")
        
        all_urns = set()
        last_count = 0
        no_change = 0
        scroll_num = 0
        
        import time
        start = time.time()
        
        while scroll_num < 500:
            # Scroll
            page.evaluate("window.scrollBy(0, window.innerHeight * 0.85)")
            time.sleep(0.5) # Small sleep for visual confirmation
            scroll_num += 1
            
            # Extract URNs
            html = page.content()
            for pattern in [r'urn:li:activity:(\d+)', r'urn:li:ugcPost:(\d+)', r'urn:li:share:(\d+)']:
                urn_type = pattern.split(':')[2].split(':')[0]
                for m in re.finditer(pattern, html):
                    all_urns.add(f"urn:li:{urn_type}:{m.group(1)}")
            
            # Progress
            new_count = len(all_urns)
            delta = new_count - last_count
            elapsed = time.time() - start
            rate = new_count / elapsed if elapsed > 0 else 0
            
            print(f"\r      Scroll {scroll_num:2d} | Posts: {new_count:4d} | +{delta:2d} | {rate:.1f}/s ", end="", flush=True)
            
            if delta == 0:
                no_change += 1
                if no_change >= 8: # Increased patience
                    print("\n      Reached end")
                    break
            else:
                no_change = 0
            last_count = new_count
            
            # Check if at bottom
            at_bottom = page.evaluate("window.scrollY + window.innerHeight >= document.body.scrollHeight - 100")
            if at_bottom:
                print("\n      Bottom of page")
                break
        
        # Note: Do NOT close context/browser since it's the user's actual browser!
        # page.close() # Optional, maybe keep it open for user to see
        print("\n[4/4] Extraction finished.")

    # Save
    print("\n[Info] Saving data...")
    
    posts = [{
        "urn": urn,
        "url": f"https://www.linkedin.com/feed/update/{urn}/",
        "extracted_at": datetime.now().isoformat()
    } for urn in all_urns]
    
    with open("all_saved_posts.json", "w", encoding="utf-8") as f:
        json.dump({
            "exported_at": datetime.now().isoformat(),
            "total_count": len(posts),
            "posts": posts
        }, f, indent=2)
    
    elapsed = time.time() - start
    print(f"\n{'='*60}")
    print(f"SUCCESS! {len(posts)} POSTS EXPORTED")
    print(f"{'='*60}")
    print(f"Time: {elapsed:.0f}s | File: all_saved_posts.json")

if __name__ == "__main__":
    main()
