"""
optimized_export.py

Optimized version of full_export_playwright.py.
Identical logic but blocks images/fonts/media for speed.
"""

import json
import re
import sys
from datetime import datetime
import time

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

def main():
    print("\n" + "="*60)
    print("OmniSave AI - Optimized Export (Playwright)")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("\n[ERROR] Playwright not installed!")
        return
    
    # Load cookies
    print("\n[1/5] Loading cookies...")
    try:
        with open("cookies.json", "r", encoding="utf-8") as f:
            cookies = json.load(f)
        
        pw_cookies = []
        for c in cookies:
            pw_cookie = {
                "name": c["name"],
                "value": c["value"],
                "domain": c.get("domain", ".linkedin.com"),
                "path": c.get("path", "/"),
            }
            if c.get("expirationDate"):
                pw_cookie["expires"] = c["expirationDate"]
            pw_cookies.append(pw_cookie)
        
        print(f"      Loaded {len(pw_cookies)} cookies")
    except FileNotFoundError:
        print("[ERROR] cookies.json not found!")
        return
    
    print("\n[2/5] Starting browser...")
    
    with sync_playwright() as p:
        # Use persistent context with separate profile
        context = p.chromium.launch_persistent_context(
            user_data_dir="./linkedin_browser_profile",
            headless=False,
            viewport={"width": 1280, "height": 900},
            args=["--disable-notifications"]
        )
        
        context.add_cookies(pw_cookies)
        page = context.pages[0] if context.pages else context.new_page()
        
        # OPTIMIZATION: Block unnecessary resources
        # We allow stylesheets to ensure layout loads correctly
        print("      Blocking images, fonts, media for speed...")
        page.route("**/*", lambda route: route.abort() 
                   if route.request.resource_type in ["image", "media", "font"] 
                   else route.continue_())
        
        print("\n[3/5] Opening LinkedIn...")
        page.goto("https://www.linkedin.com/my-items/saved-posts/?savedPostType=ALL", wait_until="networkidle")
        
        if "login" in page.url or "authwall" in page.url:
            print("\n[ERROR] Cookies expired!")
            context.close()
            return
        
        print(f"      Page loaded: {page.title()}")
        page.wait_for_timeout(5000) # Shorter initial wait since we block images
        
        # Scroll and extract
        print("\n[4/5] Scrolling to load all posts...")
        
        all_urns = set()
        last_count = 0
        no_change = 0
        scroll_num = 0
        
        start = time.time()
        
        while scroll_num < 500:
            # Scroll
            page.evaluate("window.scrollBy(0, window.innerHeight * 0.85)")
            # Slightly faster wait since no images to load
            page.wait_for_timeout(600) 
            scroll_num += 1
            
            # Extract URNs (Using proven Regex method)
            html = page.content()
            for pattern in [r'urn:li:activity:(\d+)', r'urn:li:ugcPost:(\d+)', r'urn:li:share:(\d+)', r'urn:li:article:(\d+)']:
                if ':' in pattern:
                     urn_type = pattern.split(':')[2].split(':')[0]
                else:
                     continue
                     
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
                if no_change >= 10: # Increased patience
                    # Try wiggle
                    page.evaluate("window.scrollBy(0, -50)")
                    page.wait_for_timeout(500)
                    page.evaluate("window.scrollBy(0, 100)")
                    
                    if no_change >= 15:
                        print("\n      Reached end")
                        break
            else:
                no_change = 0
            last_count = new_count
            
            # Check if at bottom
            at_bottom = page.evaluate("window.scrollY + window.innerHeight >= document.body.scrollHeight - 100")
            if at_bottom and no_change > 5:
                print("\n      Bottom of page")
                break
        
        context.close()
    
    # Save
    print("\n[5/5] Saving...")
    
    posts = [{
        "urn": urn,
        "url": f"https://www.linkedin.com/feed/update/{urn}/",
        "extracted_at": datetime.now().isoformat()
    } for urn in all_urns]
    
    filename = "optimized_saved_posts.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump({
            "exported_at": datetime.now().isoformat(),
            "total_count": len(posts),
            "posts": posts
        }, f, indent=2)
    
    elapsed = time.time() - start
    print(f"\n{'='*60}")
    print(f"SUCCESS! {len(posts)} POSTS EXPORTED")
    print(f"{'='*60}")
    print(f"Time: {elapsed:.0f}s | File: {filename}")

if __name__ == "__main__":
    main()
