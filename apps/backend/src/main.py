"""
main.py

The entry point for the OmniSave AI Backend API.
This file ties together the database, CRUD operations, AI services, and scraping.

Endpoints:
    - POST /api/v1/posts/ingest: Bulk ingest posts (from JSON/Extension if needed).
    - POST /api/v1/posts/fetch-latest: Trigger manual scraping (placeholder for cron).
    - GET  /api/v1/posts: Retrieve stored posts.
    - POST /api/v1/posts/process: Trigger AI processing on new posts.
    - POST /api/v1/chat: RAG-based AI assistant.
"""

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import logging
import uvicorn
import os
from contextlib import asynccontextmanager

from .core import database, crud
from . import models, services, scraper

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifecycle manager for the FastAPI app.
    Runs startup and shutdown logic.
    """
    logger.info("Starting up OmniSave AI Backend...")
    database.create_tables()
    yield
    logger.info("Shutting down...")

app = FastAPI(title="OmniSave AI API", version="0.2.0", lifespan=lifespan)

# Mount Static Files (Frontend)
# We expect the frontend build to be at /app/static inside the container
STATIC_DIR = os.getenv("STATIC_DIR", "/app/static")

if os.path.exists(STATIC_DIR):
    app.mount("/assets", StaticFiles(directory=f"{STATIC_DIR}/assets"), name="assets")
    
    @app.get("/")
    async def read_root():
        return FileResponse(f"{STATIC_DIR}/index.html")
        
    # Catch-all for React Router (SPA)
    @app.exception_handler(404)
    async def not_found_handler(request, exc):
        # Determine if it's an API call or a frontend route
        if request.url.path.startswith("/api"):
            return await http_exception_handler(request, exc)
        return FileResponse(f"{STATIC_DIR}/index.html")

# Serve the data file for frontend fetch
@app.get("/optimized_saved_posts.json")
async def get_posts_json():
    # In container, file is at /app/optimized_saved_posts.json
    # Check multiple possible locations
    paths_to_try = [
        "/app/optimized_saved_posts.json",  # Docker container
        "optimized_saved_posts.json",  # Local dev
        "tools/utils/optimized_saved_posts.json",  # Fallback
    ]
    for path in paths_to_try:
        if os.path.exists(path):
            return FileResponse(path)
    return {"posts": []}  # Fallback empty

from fastapi.exception_handlers import http_exception_handler


@app.post("/api/v1/posts/ingest", status_code=202)
def ingest_posts(payload: models.PostIngestPayload, background_tasks: BackgroundTasks):
    """
    Accepts a list of posts and queues them for storage.
    """
    # Convert Pydantic models to dicts
    posts_data = [post.model_dump() for post in payload.posts]
    background_tasks.add_task(crud.bulk_upsert_posts, posts_data)
    return {"message": f"Accepted {len(posts_data)} posts for ingestion."}

@app.post("/api/v1/posts/sync", status_code=202)
def sync_saved_posts(background_tasks: BackgroundTasks):
    """
    Triggers a background job to scrape the user's 'Saved Posts' from LinkedIn
    and ingest them into the database.
    """
    def _sync_job():
        logger.info("Starting Sync Job...")
        # New scraper returns full post data dictionaries
        posts = scraper.scrape_saved_posts(limit=50)
        logger.info(f"Sync Job found {len(posts)} posts to process.")
        
        for post_data in posts:
            try:
                # The new scraper already returns structured data
                crud.bulk_upsert_posts([post_data])
                logger.info(f"Synced post: {post_data.get('url', 'Unknown URL')}")
            except Exception as e:
                logger.error(f"Error processing synced post: {e}")
        
        logger.info("Sync Job Completed.")

    background_tasks.add_task(_sync_job)
    return {"message": "Sync started in background."}

@app.post("/api/v1/posts/fetch-content", status_code=202)
def fetch_content_for_posts(background_tasks: BackgroundTasks):
    """
    Background job to visit LinkedIn URLs and fetch full content/images
    for posts that have missing or truncated content.
    """
    def _fetch_job():
        # Get posts that need content fetching (e.g. short content or no image)
        # For simple logic, we get all posts and check if content len < 500
        # Real impl would filter in SQL
        all_posts = crud.get_all_posts(limit=1000)
        target_posts = [p for p in all_posts if len(p["content"] or "") < 800 or not p["image_url"]]
        
        logger.info(f"Fetch Content Job started. Found {len(target_posts)} candidates.")
        
        import time
        import random
        
        updated_count = 0
        for i, row in enumerate(target_posts):
            url = row["url"]
            if not url or "linkedin.com" not in url:
                continue
                
            try:
                logger.info(f"Fetching content for [{i+1}/{len(target_posts)}]: {url}")
                
                # Fetch full data
                post_data = scraper.fetch_post_content(url)
                
                if post_data:
                    # Update DB
                    crud.update_post_content(
                        url, 
                        content=post_data.get("content"),
                        image_url=post_data.get("image_url"),
                        author=post_data.get("author") # Update author if it was unknown
                    )
                    updated_count += 1
                    logger.info(f"Updated post: {url}")
                else:
                    logger.warning(f"Failed to fetch content for: {url}")
                
                # Gentle rate limiting
                time.sleep(random.uniform(2, 5))
                
            except Exception as e:
                logger.error(f"Error in fetch job for {url}: {e}")
        
        logger.info(f"Fetch Content Job Completed. Updated {updated_count} posts.")

    background_tasks.add_task(_fetch_job)
    return {"message": "Content fetching started in background."}

@app.get("/api/v1/posts", response_model=list[models.PostRead])
def read_posts(limit: int = 50):
    """
    Returns the latest posts.
    """
    rows = crud.get_all_posts(limit)
    return rows

@app.get("/api/v1/posts/export")
def export_posts():
    """
    Exports all posts as a JSON file.
    """
    import json
    from fastapi.responses import Response
    
    rows = crud.get_all_posts(limit=10000) # Get all
    # Convert rows to dicts if needed, though they are likely dict-like
    data = [dict(row) for row in rows]
    
    json_str = json.dumps(data, default=str, indent=2)
    
    return Response(
        content=json_str,
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=localmash_export.json"}
    )

@app.post("/api/v1/posts/process", status_code=202)
def process_posts(background_tasks: BackgroundTasks):
    """
    Triggers the AI service to generate summaries and tags for posts that lack them.
    Runs in background to prevent timeout.
    """
    def _ai_job():
        unprocessed = crud.get_unprocessed_posts()
        count = 0
        logger.info(f"AI Job started. Found {len(unprocessed)} posts to process.")
        
        for row in unprocessed:
            try:
                # Convert Row to dict access
                url = row["url"]
                content = row["content"]
                image = row["image_url"]
                
                logger.info(f"Processing post: {url}")
                ai_data = services.get_ai_summary_and_tags(content, image)
                
                if ai_data:
                    summary = ai_data.get("summary", "")
                    tags = ai_data.get("tags", "")
                    # Ensure tags are a string if list returned
                    if isinstance(tags, list):
                        tags = ", ".join(tags)
                        
                    crud.update_post_summary(url, summary, tags)
                    count += 1
            except Exception as e:
                logger.error(f"Error processing post {url}: {e}")
                
        logger.info(f"AI Job Completed. Processed {count} posts.")

    background_tasks.add_task(_ai_job)
    return {"message": "AI processing started in background."}

@app.post("/api/v1/chat")
def chat_with_assistant(req: models.ChatRequest):
    """
    RAG Endpoint: Answers questions based on stored posts.
    """
    # 1. Retrieve context
    context = crud.search_posts(req.query)
    
    # 2. Generate Answer
    answer = services.generate_rag_answer(req.query, context)
    
    return {"answer": answer, "context_used": len(context)}


# ===== LABELS API =====

@app.get("/api/v1/labels")
def get_labels():
    """
    Returns all available labels.
    """
    from .core.orm_models import Label
    from .core.database import SessionLocal
    
    db = SessionLocal()
    try:
        labels = db.query(Label).all()
        return {"labels": [{"id": l.id, "name": l.name, "color": l.color} for l in labels]}
    finally:
        db.close()


@app.post("/api/v1/labels")
def create_label(name: str, color: str = None):
    """
    Creates a new label.
    """
    from .core.orm_models import Label
    from .core.database import SessionLocal
    
    db = SessionLocal()
    try:
        existing = db.query(Label).filter(Label.name == name).first()
        if existing:
            return {"id": existing.id, "name": existing.name, "message": "Label already exists"}
        
        label = Label(name=name, color=color)
        db.add(label)
        db.commit()
        db.refresh(label)
        return {"id": label.id, "name": label.name, "color": label.color}
    finally:
        db.close()


@app.post("/api/v1/posts/{post_url:path}/labels")
def add_label_to_post(post_url: str, label_name: str):
    """
    Adds a label to a specific post.
    """
    from .core.orm_models import Post, Label
    from .core.database import SessionLocal
    
    db = SessionLocal()
    try:
        post = db.query(Post).filter(Post.url == post_url).first()
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        
        # Get or create label
        label = db.query(Label).filter(Label.name == label_name).first()
        if not label:
            label = Label(name=label_name)
            db.add(label)
            db.commit()
            db.refresh(label)
        
        # Add label to post
        if label not in post.labels:
            post.labels.append(label)
            db.commit()
        
        return {"message": f"Label '{label_name}' added to post", "post_url": post_url}
    finally:
        db.close()

