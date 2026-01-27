"""
Script: extract_cookies_cdp.py

Description:
    Extracts LinkedIn authentication cookies and User-Agent from a running Google Chrome instance
    using the Chrome DevTools Protocol (CDP). This method bypasses App-Bound 
    Encryption by leveraging the browser's internal decryption capabilities.

Prerequisites:
    1. Close all running instances of Chrome.
    2. Launch Chrome with the following command:
       chrome.exe --remote-debugging-port=9222 --remote-allow-origins=* --user-data-dir="C:/Users/[User]/AppData/Local/Google/Chrome/User Data"
    3. Install dependencies: pip install requests websocket-client

Author: Domain Expert (Automation/Security)
"""

import json
import requests
import websocket
import sys
import time
from typing import List, Dict, Optional

# Constants
DEBUG_PORT = 9222
DEBUG_URL = f"http://localhost:{DEBUG_PORT}/json"
TARGET_DOMAIN = "linkedin.com"
OUTPUT_COOKIES = "cookies.json"
OUTPUT_UA = "user_agent.json"

def get_debugger_ws_url() -> Optional[str]:
    """
    Connects to the Chrome Remote Debugging HTTP endpoint to retrieve
    the WebSocket URL for an active page.
    """
    try:
        response = requests.get(DEBUG_URL)
        response.raise_for_status()
        tabs = response.json()
        
        # We need a target that supports the Network domain. 'page' is the standard target.
        for tab in tabs:
            if tab.get('type') == 'page' and 'webSocketDebuggerUrl' in tab:
                return tab.get('webSocketDebuggerUrl')
                
        print("Error: No debuggable 'page' targets found. Open a tab in Chrome.")
        return None

    except requests.exceptions.ConnectionError:
        print(f"Error: Could not connect to localhost:{DEBUG_PORT}.")
        print("Ensure Chrome is running with '--remote-debugging-port=9222'.")
        return None

def fetch_data_via_cdp(ws_url: str) -> tuple[List, Optional[str]]:
    """
    Establishes a WebSocket connection to Chrome and executes:
    1. Network.getAllCookies to get cookies
    2. Runtime.evaluate(navigator.userAgent) to get the exact User-Agent
    """
    cookies = []
    user_agent = None
    
    try:
        ws = websocket.create_connection(ws_url)
        
        # 1. Enable Network domain
        ws.send(json.dumps({"id": 1, "method": "Network.enable"}))
        _ = ws.recv() 
        
        # 2. Get Cookies
        print("Sending Network.getAllCookies command...")
        ws.send(json.dumps({"id": 2, "method": "Network.getAllCookies"}))
        
        # 3. Get User Agent
        print("Sending User-Agent query...")
        ws.send(json.dumps({
            "id": 3, 
            "method": "Runtime.evaluate",
            "params": {"expression": "navigator.userAgent"}
        }))
        
        # Collect responses
        pending = {2, 3}
        while pending:
            response = ws.recv()
            data = json.loads(response)
            msg_id = data.get('id')
            
            if msg_id == 2:
                cookies = data.get('result', {}).get('cookies', [])
                pending.discard(2)
            elif msg_id == 3:
                val = data.get('result', {}).get('result', {}).get('value')
                if val:
                    user_agent = val
                pending.discard(3)
                
        ws.close()
        return cookies, user_agent

    except Exception as e:
        print(f"WebSocket Error: {e}")
        return [], None

def process_and_save(all_cookies: List, user_agent: str) -> None:
    """
    Filters LinkedIn cookies and saves them + UA to files.
    """
    linkedin_cookies = []
    
    # Filter for LinkedIn
    for cookie in all_cookies:
        if TARGET_DOMAIN in cookie.get('domain', ''):
            cookie_data = {
                "name": cookie['name'],
                "value": cookie['value'],
                "domain": cookie['domain'],
                "path": cookie['path'],
                "secure": cookie['secure'],
                "httpOnly": cookie['httpOnly']
            }
            if 'expires' in cookie:
                cookie_data['expires'] = cookie['expires']
            
            linkedin_cookies.append(cookie_data)
            
    if not linkedin_cookies:
        print(f"Warning: No cookies found for {TARGET_DOMAIN}. Are you logged in?")
    
    # Save Cookies
    with open(OUTPUT_COOKIES, 'w') as f:
        json.dump(linkedin_cookies, f, indent=2)
    print(f"Saved {len(linkedin_cookies)} cookies to '{OUTPUT_COOKIES}'.")
    
    # Save User Agent
    if user_agent:
        with open(OUTPUT_UA, 'w') as f:
            json.dump({"User-Agent": user_agent}, f, indent=2)
        print(f"Saved User-Agent to '{OUTPUT_UA}'.")
    else:
        print("Warning: Could not extract User-Agent.")

if __name__ == "__main__":
    print("--- Starting CDP Cookie & UA Extraction ---")
    ws_url = get_debugger_ws_url()
    
    if ws_url:
        print(f"Connected to Chrome page target.")
        cookies, ua = fetch_data_via_cdp(ws_url)
        if cookies:
            process_and_save(cookies, ua)
        else:
            print("No cookies returned from Chrome.")
    else:
        print("Extraction failed: No WebSocket URL.")
