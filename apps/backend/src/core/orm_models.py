"""
SQLAlchemy ORM Models for OmniSave AI

This module defines the database tables for storing posts and labels in PostgreSQL.
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, ForeignKey, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

# Association table for many-to-many Post <-> Label relationship
post_labels = Table(
    'post_labels',
    Base.metadata,
    Column('post_id', Integer, ForeignKey('posts.id'), primary_key=True),
    Column('label_id', Integer, ForeignKey('labels.id'), primary_key=True)
)


class Post(Base):
    """
    Represents a saved LinkedIn post with its content and metadata.
    """
    __tablename__ = 'posts'

    id = Column(Integer, primary_key=True, index=True)
    url = Column(String(500), unique=True, nullable=False, index=True)
    urn = Column(String(100), unique=True, nullable=True)
    
    # Author info
    author = Column(String(255), nullable=True)
    author_subtitle = Column(String(500), nullable=True)
    author_avatar = Column(String(500), nullable=True)
    
    # Content
    title = Column(String(500), nullable=True)
    content = Column(Text, nullable=True)
    content_snippet = Column(Text, nullable=True)
    
    # Media
    image_url = Column(String(500), nullable=True)
    file_url = Column(String(500), nullable=True)
    
    # AI-generated fields
    summary = Column(Text, nullable=True)
    ai_labels_json = Column(JSON, nullable=True)  # Stores array of label strings
    
    # Timestamps
    timestamp = Column(String(100), nullable=True)  # Original post timestamp
    extracted_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
    
    # Relationships
    labels = relationship('Label', secondary=post_labels, back_populates='posts')


class Label(Base):
    """
    Represents a label/tag that can be assigned to posts.
    """
    __tablename__ = 'labels'

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    color = Column(String(20), nullable=True)  # Hex color for UI
    created_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    posts = relationship('Post', secondary=post_labels, back_populates='labels')
