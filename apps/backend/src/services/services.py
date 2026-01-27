"""
services.py

This module handles business logic related to AI processing.
It calls the local Ollama instance to generate summaries and answer questions (RAG).
"""

import requests
import json
import logging
import os
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# The Docker service name for host access is typically 'host.docker.internal' on Windows/Mac,
# but 'ollama' if running in the same docker-compose network.
# We default to 'ollama' since we are in docker-compose.
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "ollama")
OLLAMA_API_URL = f"http://{OLLAMA_HOST}:11434/api/generate"

def get_ai_summary_and_tags(content: str, image_url: str = None) -> Dict[str, str]:
    """
    Analyzes post content using a multimodal LLM (like LLaVA) or Llama 3.2 to generate a summary and tags.
    """
    
    # Construct a prompt that forces JSON output
    media_msg = f" Also analyze the image at {image_url}." if image_url else ""
    prompt = (
        f"You are a helpful assistant. Analyze this LinkedIn post.{media_msg}\n"
        f"Content: {content}\n\n"
        "Return strictly a JSON object with two keys:\n"
        "- 'summary': A concise 1-sentence summary.\n"
        "- 'tags': A comma-separated string of 3-5 relevant tags (e.g., 'AI, Coding').\n"
        "Do not output markdown code blocks. Just the raw JSON."
    )

    try:
        # Default to llama3.2 which is efficient for text
        model = "llava" if image_url else "llama3.2"
        
        payload = {
            "model": model, 
            "prompt": prompt,
            "stream": False,
            "format": "json" # Ollama supports JSON mode which is safer
        }
        
        logger.info(f"Sending request to Ollama ({model}) at {OLLAMA_API_URL}...")
        response = requests.post(OLLAMA_API_URL, json=payload, timeout=60)
        response.raise_for_status()
        
        result_json = response.json()
        ai_response_text = result_json.get("response", "{}")
        
        # Parse the JSON string returned by the LLM
        # Even with format='json', we verify it parses correctly
        data = json.loads(ai_response_text)
        return data
        
    except requests.RequestException as e:
        logger.error(f"Ollama API request failed: {e}")
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse model output as JSON: {e}")
        logger.debug(f"Raw output: {ai_response_text}")
    except Exception as e:
        logger.error(f"Unexpected error in AI service: {e}")

    return {}

def generate_rag_answer(query: str, context_posts: list) -> str:
    """
    Generates an answer to the user's query using the retrieved context (RAG).
    
    Args:
        query (str): The user's question.
        context_posts (list): List of dict/Row objects containing relevant post info.
    
    Returns:
        str: The AI's answer.
    """
    if not context_posts:
        return "I couldn't find any relevant posts in your bookmarks to answer that."

    # Format context
    context_str = "\n\n".join([
        f"Post (Author: {p['author']}, Date: {p['timestamp']}):\nSummary: {p['summary']}\nContent Snippet: {p['content'][:200]}..."
        for p in context_posts
    ])

    prompt = (
        f"Answer the user's question based ONLY on the following context from their saved LinkedIn posts.\n"
        f"If the answer is not in the context, say so.\n\n"
        f"Context:\n{context_str}\n\n"
        f"User Question: {query}"
    )

    try:
        response = requests.post(OLLAMA_API_URL, json={
            "model": "llama3", # Text-only model is fine here
            "prompt": prompt,
            "stream": False
        }, timeout=60)
        
        if response.status_code == 200:
            return response.json().get("response", "No response from model.")
        
    except Exception as e:
        logger.error(f"RAG Generation failed: {e}")
        
    return "Sorry, I encountered an error while processing your request."
