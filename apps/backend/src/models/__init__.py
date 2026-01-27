"""
models.py

This module defines the Pydantic models used for data validation and serialization
across the API. It ensures that data entering the system (ingestion) and leaving
the system (API responses) adheres to a strict schema.
"""

from typing import List, Optional
from pydantic import BaseModel, HttpUrl, Field

class PostBase(BaseModel):
    """
    Shared properties for a Post.
    """
    url: str = Field(..., description="Unique URL of the LinkedIn post.")
    author: Optional[str] = Field(None, description="Name of the post author.")
    content: Optional[str] = Field(None, description="Text content of the post.")
    image_url: Optional[str] = Field(None, description="URL of the main image, if any.")
    file_url: Optional[str] = Field(None, description="URL of an attached file, if any.")
    timestamp: Optional[str] = Field(None, description="Time the post was published.")

class PostCreate(PostBase):
    """
    Schema for creating/ingesting a new post.
    """
    pass

class PostRead(PostBase):
    """
    Schema for reading a post from the database, including AI-generated fields.
    """
    summary: Optional[str] = Field(None, description="AI-generated summary of the post.")
    tags: Optional[str] = Field(None, description="AI-generated tags (JSON string or comma-separated).")

    class Config:
        from_attributes = True  # Allows mapping from SQLite Row objects

class PostIngestPayload(BaseModel):
    """
    Payload schema for the bulk ingestion endpoint.
    """
    posts: List[PostCreate]

class ChatRequest(BaseModel):
    """
    Payload schema for the AI Assistant chat endpoint.
    """
    query: str = Field(..., description="User's question to the AI.")
