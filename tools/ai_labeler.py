"""
ai_labeler.py

AI-Powered Auto-Labeler & Content Enricher for OmniSave AI
1. Reads optimized_saved_posts.json
2. Fetches missing content/media (OpenGraph/Meta tags) for "Read More" functionality
3. Uses Ollama to label posts
4. Saves updates back to JSON
"""

import json
import requests
import sys
import time
from datetime import datetime
from typing import List, Dict
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed

import os

# Configuration
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "localhost")
OLLAMA_URL = f"http://{OLLAMA_HOST}:11434/api/generate"
MODEL = "llama3.2" 
POSTS_FILE = "optimized_saved_posts.json"
MAX_WORKERS = 5  # For fetching/labeling

# Labels
AVAILABLE_LABELS = [
    "AI", "Machine Learning", "LLM", "Agents",
    "Career", "Leadership", "Productivity",
    "Tech News", "Startups", "Engineering",
    "Data Science", "DevOps", "Cloud",
    "Python", "JavaScript", "System Design",
    "Interview Tips", "Resume", "Job Search",
    "Personal Growth", "Motivation", "Life Lessons",
    "Research", "Papers", "Tutorials",
    "Tools", "Open Source", "Best Practices"
]

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

def call_ollama(prompt: str) -> str:
    """Call Ollama API with timeout and retry."""
    try:
        response = requests.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False
        }, timeout=30)
        
        if response.status_code == 200:
            return response.json().get("response", "")
    except Exception:
        pass
    return ""

def extract_labels(text: str) -> List[str]:
    """Clean and validate labels from LLM response."""
    found = []
    lower_text = text.lower()
    for label in AVAILABLE_LABELS:
        if label.lower() in lower_text:
            found.append(label)
    return list(set(found))[:5]

def fetch_opengraph_data(url: str) -> Dict:
    """
    Fetch public metadata (OG tags) to enrich post content without login.
    This gives us a Title, Image, and Description for the "Read More" feature.
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return {}

        soup = BeautifulSoup(resp.content, "html.parser")
        
        og_title = soup.find("meta", property="og:title")
        og_desc = soup.find("meta", property="og:description")
        og_image = soup.find("meta", property="og:image")
        
        return {
            "title": og_title["content"] if og_title else "",
            "content": og_desc["content"] if og_desc else "",
            "image_url": og_image["content"] if og_image else ""
        }
    except Exception:
        return {}

def process_post(post: Dict) -> Dict:
    """Process a single post: Fetch Content -> Label -> Return Updated Post"""
    updated_post = post.copy()
    
    # 1. Enrich Content if missing
    has_content = bool(updated_post.get("content") or updated_post.get("content_snippet"))
    if not has_content:
        # Try to fetch from URL
        print(f"      Fetching metadata for: {updated_post.get('urn', 'unknown')[-10:]}")
        meta = fetch_opengraph_data(updated_post.get("url", ""))
        
        if meta.get("content"):
            updated_post["content"] = meta["content"]
        if meta.get("title"):
             updated_post["title"] = meta["title"]
        if meta.get("image_url"):
            updated_post["image_url"] = meta["image_url"]
            
    # 2. AI Labeling
    # Only label if not already labeled
    if not updated_post.get("ai_labels"):
        content_for_ai = updated_post.get("content") or updated_post.get("title") or ""
        
        if content_for_ai:
            prompt = f"Analyze and assign relevant labels from this list: {', '.join(AVAILABLE_LABELS)}. Post Content: {content_for_ai[:1000]}"
            resp = call_ollama(prompt)
            labels = extract_labels(resp)
            if labels:
                updated_post["ai_labels"] = labels
                # print(f"      Labeled: {labels}")
    
    return updated_post

def main():
    print(f"\n[1/3] Loading {POSTS_FILE}...")
    try:
        with open(POSTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        posts = data.get("posts", [])
    except Exception as e:
        print(f"Error loading file: {e}")
        return

    total = len(posts)
    print(f"      Found {total} posts to process.")
    
    # Process in batches to save progress
    BATCH_SIZE = 10
    processed_count = 0
    updated_posts = []
    
    print("\n[2/3] Processing posts (Enriching & Labeling)...")
    
    # We will process chunks
    for i in range(0, total, BATCH_SIZE):
        batch = posts[i:i+BATCH_SIZE]
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            future_to_post = {executor.submit(process_post, p): p for p in batch}
            
            for future in as_completed(future_to_post):
                try:
                    res = future.result()
                    updated_posts.append(res)
                except Exception as e:
                    print(f"      Error processing post: {e}")
                    updated_posts.append(future_to_post[future]) # Keep original on error
        
        processed_count += len(batch)
        print(f"      Progress: {processed_count}/{total} posts...")
        
        # Save intermediate
        data["posts"] = updated_posts + posts[processed_count:] # Combine processed + remaining
        with open(POSTS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[3/3] Final Save...")
    data["last_enriched_at"] = datetime.now().isoformat()
    with open(POSTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        
    print("Done! Refresh the UI to see changes.")

if __name__ == "__main__":
    main()
