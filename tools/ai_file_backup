"""
ai_labeler.py

AI-Powered Auto-Labeler for LinkedIn Saved Posts
Uses Ollama (local LLM) to analyze posts and assign relevant labels.

Before running, make sure Ollama is running:
> ollama serve

Run: py ai_labeler.py
"""

import json
import requests
import sys
from datetime import datetime
from typing import List, Dict

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3"  # or "mistral", "llama2", etc.
POSTS_FILE = "all_saved_posts.json"

# Predefined labels to choose from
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


def call_ollama(prompt: str, model: str = MODEL) -> str:
    """Call Ollama API to get response."""
    try:
        response = requests.post(OLLAMA_URL, json={
            "model": model,
            "prompt": prompt,
            "stream": False
        }, timeout=60)
        
        if response.status_code == 200:
            return response.json().get("response", "")
        else:
            return ""
    except Exception as e:
        print(f"      [ERROR] Ollama: {e}")
        return ""


def extract_labels_from_text(text: str) -> List[str]:
    """Extract label names from LLM response."""
    labels = []
    text_lower = text.lower()
    
    for label in AVAILABLE_LABELS:
        if label.lower() in text_lower:
            labels.append(label)
    
    return labels[:5]  # Max 5 labels per post


def label_post(post: Dict) -> List[str]:
    """Use AI to suggest labels for a post."""
    content = post.get("content", "")[:500]  # Truncate for API
    author = post.get("author", "Unknown")
    url = post.get("url", "")
    
    if not content:
        # If no content, try to infer from URL
        return []
    
    prompt = f"""Analyze this LinkedIn post and suggest relevant labels from this list:
{', '.join(AVAILABLE_LABELS)}

Post by: {author}
Content: {content}

Return only the relevant labels from the list above, separated by commas. Choose 1-5 labels that best match the content."""

    response = call_ollama(prompt)
    labels = extract_labels_from_text(response)
    
    return labels


def fetch_post_content(post: Dict) -> str:
    """Return the post text from the export; this tool never contacts LinkedIn."""
    # For now, we'll skip this as it requires authenticated requests
    # In production, this would fetch the full post content
    return post.get("content", "")


def main():
    print("\n" + "="*60)
    print("OmniSave AI - AI Auto-Labeler")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    # Check Ollama connection
    print("\n[1/4] Checking Ollama connection...")
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            models = [m["name"] for m in response.json().get("models", [])]
            print(f"      Connected. Available models: {', '.join(models[:5])}")
            if MODEL not in str(models):
                print(f"      [WARN] Model '{MODEL}' may not be available")
        else:
            print("      [ERROR] Ollama not responding properly")
            return
    except Exception as e:
        print(f"      [ERROR] Cannot connect to Ollama: {e}")
        print("      [TIP] Make sure Ollama is running: ollama serve")
        return
    
    # Load posts
    print("\n[2/4] Loading posts...")
    try:
        with open(POSTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        posts = data.get("posts", [])
        print(f"      Loaded {len(posts)} posts")
    except FileNotFoundError:
        print(f"      [ERROR] {POSTS_FILE} not found!")
        return
    
    # Label posts
    print("\n[3/4] Labeling posts with AI...")
    print(f"      Using model: {MODEL}")
    print(f"      Available labels: {len(AVAILABLE_LABELS)}")
    print()
    
    labeled_count = 0
    for i, post in enumerate(posts[:20], 1):  # Limit to first 20 for demo
        content_preview = post.get("content", "")[:50] or post.get("url", "")[-30:]
        print(f"      [{i:2d}/{min(20, len(posts))}] {content_preview}...", end=" ")
        
        labels = label_post(post)
        post["ai_labels"] = labels
        
        if labels:
            labeled_count += 1
            print(f"→ {', '.join(labels)}")
        else:
            print("→ (no content)")
    
    # Save updated posts
    print("\n[4/4] Saving labeled posts...")
    data["ai_labeled_at"] = datetime.now().isoformat()
    data["posts"] = posts
    
    with open(POSTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"      Saved to {POSTS_FILE}")
    
    print(f"\n{'='*60}")
    print(f"LABELED {labeled_count} POSTS WITH AI")
    print(f"{'='*60}")
    
    # Show label distribution
    label_counts = {}
    for post in posts:
        for label in post.get("ai_labels", []):
            label_counts[label] = label_counts.get(label, 0) + 1
    
    if label_counts:
        print("\nLabel Distribution:")
        for label, count in sorted(label_counts.items(), key=lambda x: -x[1])[:10]:
            bar = "█" * min(20, count)
            print(f"  {label:20s} {bar} ({count})")


if __name__ == "__main__":
    main()
