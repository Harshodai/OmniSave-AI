"""
crud.py

This module encapsulates all Create, Read, Update, and Delete operations.
It adheres to the Single Responsibility Principle by handling ONLY database interactions.
"""

from typing import List, Dict, Optional, Any
import logging
from sqlalchemy.orm import Session
from sqlalchemy import text
from .database import SessionLocal

logger = logging.getLogger(__name__)

def get_db_session():
    return SessionLocal()

def bulk_upsert_posts(posts: List[Dict[str, Any]]) -> int:
    """
    Inserts or updates multiple posts in the database.
    POSTGRESQL version using INSERT ... ON CONFLICT
    """
    db = SessionLocal()
    try:
        # Postgres UPSERT syntax
        query = text("""
            INSERT INTO posts (url, author, content, image_url, file_url, timestamp, summary, tags)
            VALUES (:url, :author, :content, :image_url, :file_url, :timestamp, :summary, :tags)
            ON CONFLICT (url) DO UPDATE SET
                author = EXCLUDED.author,
                content = EXCLUDED.content,
                image_url = EXCLUDED.image_url,
                file_url = EXCLUDED.file_url,
                timestamp = EXCLUDED.timestamp,
                summary = COALESCE(posts.summary, EXCLUDED.summary),
                tags = COALESCE(posts.tags, EXCLUDED.tags)
        """)
        
        # Ensure older posts dicts have all keys
        for p in posts:
            p.setdefault('summary', None)
            p.setdefault('tags', None)
            
        db.execute(query, posts)
        db.commit()
        return len(posts)
    except Exception as e:
        logger.error(f"Error bulk inserting posts: {e}")
        db.rollback()
        return 0
    finally:
        db.close()

def get_unprocessed_posts() -> List[Dict]:
    """
    Retrieves posts that lack an AI summary.
    """
    db = SessionLocal()
    try:
        result = db.execute(text("SELECT url, content, image_url FROM posts WHERE summary IS NULL"))
        # Convert to dicts
        return [dict(row._mapping) for row in result]
    finally:
        db.close()

def update_post_summary(url: str, summary: str, tags: str) -> None:
    """
    Updates a post with its AI-generated summary and tags.
    """
    db = SessionLocal()
    try:
        db.execute(text("UPDATE posts SET summary = :summary, tags = :tags WHERE url = :url"),
                   {"summary": summary, "tags": tags, "url": url})
        db.commit()
    except Exception as e:
        logger.error(f"Error updating post {url}: {e}")
        db.rollback()
    finally:
        db.close()

def search_posts(query: str, limit: int = 5) -> List[Dict]:
    """
    Performs a simple text search.
    """
    db = SessionLocal()
    try:
        like_query = f"%{query}%"
        result = db.execute(text("""
            SELECT content, summary, tags, author, timestamp 
            FROM posts 
            WHERE content ILIKE :q OR tags ILIKE :q 
            LIMIT :limit
        """), {"q": like_query, "limit": limit})
        return [dict(row._mapping) for row in result]
    finally:
        db.close()

def get_all_posts(limit: int = 100) -> List[Dict]:
    """
    Retrieves a list of posts.
    """
    db = SessionLocal()
    try:
        # Assuming there is an id or created_at column? 
        # Using timestamp? Or just default sort.
        # Postgres might not have rowid. Use 'url' or 'timestamp' if available.
        # But 'posts' table schema needs to be verified.
        # Assuming table exists (create_tables calls database.create_tables)
        result = db.execute(text("SELECT * FROM posts LIMIT :limit"), {"limit": limit})
        return [dict(row._mapping) for row in result]
    finally:
        db.close()
