"""
Database schema for the image search index.

This module defines the SQLite schema for storing image metadata,
OCR text, captions, tags, and embeddings.
"""

import sqlite3
import aiosqlite
from typing import Optional
from pathlib import Path


SCHEMA_VERSION = 1

SCHEMA_SQL = """
-- Schema version tracking
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Main images table
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT UNIQUE NOT NULL,
    file_name TEXT NOT NULL,
    directory TEXT NOT NULL,
    extension TEXT NOT NULL,
    mime_type TEXT,
    file_size INTEGER,
    width INTEGER,
    height INTEGER,
    file_hash TEXT NOT NULL,
    perceptual_hash TEXT,
    created_at TIMESTAMP,
    modified_at TIMESTAMP,
    indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    indexing_status TEXT DEFAULT 'pending',
    indexing_error TEXT,
    UNIQUE(file_path)
);

-- EXIF metadata
CREATE TABLE IF NOT EXISTS exif_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    camera_make TEXT,
    camera_model TEXT,
    lens_model TEXT,
    focal_length REAL,
    aperture REAL,
    iso INTEGER,
    exposure_time TEXT,
    flash TEXT,
    orientation INTEGER,
    gps_latitude REAL,
    gps_longitude REAL,
    date_taken TIMESTAMP,
    software TEXT,
    raw_exif TEXT,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);

-- OCR extracted text
CREATE TABLE IF NOT EXISTS ocr_text (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    full_text TEXT,
    confidence REAL,
    extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);

-- Image captions and summaries
CREATE TABLE IF NOT EXISTS captions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    caption TEXT NOT NULL,
    model TEXT,
    confidence REAL,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);

-- Image tags/labels
CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    tag TEXT NOT NULL,
    confidence REAL,
    source TEXT,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);

-- Embeddings for semantic search
CREATE TABLE IF NOT EXISTS embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    model TEXT NOT NULL,
    embedding BLOB NOT NULL,
    dimension INTEGER NOT NULL,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);

-- Indexed directories tracking
CREATE TABLE IF NOT EXISTS indexed_directories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    recursive BOOLEAN DEFAULT 1,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_scan_at TIMESTAMP,
    image_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active'
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_images_path ON images(file_path);
CREATE INDEX IF NOT EXISTS idx_images_directory ON images(directory);
CREATE INDEX IF NOT EXISTS idx_images_hash ON images(file_hash);
CREATE INDEX IF NOT EXISTS idx_images_status ON images(indexing_status);
CREATE INDEX IF NOT EXISTS idx_images_modified ON images(modified_at);
CREATE INDEX IF NOT EXISTS idx_ocr_image_id ON ocr_text(image_id);
CREATE INDEX IF NOT EXISTS idx_captions_image_id ON captions(image_id);
CREATE INDEX IF NOT EXISTS idx_tags_image_id ON tags(image_id);
CREATE INDEX IF NOT EXISTS idx_tags_tag ON tags(tag);
CREATE INDEX IF NOT EXISTS idx_embeddings_image_id ON embeddings(image_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_model ON embeddings(model);
CREATE INDEX IF NOT EXISTS idx_directories_path ON indexed_directories(path);

-- Full-text search for OCR and captions
CREATE VIRTUAL TABLE IF NOT EXISTS ocr_fts USING fts5(
    image_id UNINDEXED,
    text,
    content=ocr_text,
    content_rowid=id
);

CREATE VIRTUAL TABLE IF NOT EXISTS caption_fts USING fts5(
    image_id UNINDEXED,
    text,
    content=captions,
    content_rowid=id
);

-- Triggers to keep FTS tables in sync
CREATE TRIGGER IF NOT EXISTS ocr_ai AFTER INSERT ON ocr_text BEGIN
    INSERT INTO ocr_fts(rowid, image_id, text)
    VALUES (new.id, new.image_id, new.full_text);
END;

CREATE TRIGGER IF NOT EXISTS ocr_ad AFTER DELETE ON ocr_text BEGIN
    DELETE FROM ocr_fts WHERE rowid = old.id;
END;

CREATE TRIGGER IF NOT EXISTS ocr_au AFTER UPDATE ON ocr_text BEGIN
    UPDATE ocr_fts SET text = new.full_text WHERE rowid = new.id;
END;

CREATE TRIGGER IF NOT EXISTS caption_ai AFTER INSERT ON captions BEGIN
    INSERT INTO caption_fts(rowid, image_id, text)
    VALUES (new.id, new.image_id, new.caption);
END;

CREATE TRIGGER IF NOT EXISTS caption_ad AFTER DELETE ON captions BEGIN
    DELETE FROM caption_fts WHERE rowid = old.id;
END;

CREATE TRIGGER IF NOT EXISTS caption_au AFTER UPDATE ON captions BEGIN
    UPDATE caption_fts SET text = new.caption WHERE rowid = new.id;
END;
"""


async def initialize_database(db_path: str) -> None:
    """Initialize the database schema."""
    async with aiosqlite.connect(db_path) as db:
        # Enable foreign keys
        await db.execute("PRAGMA foreign_keys = ON")
        
        # Execute schema
        await db.executescript(SCHEMA_SQL)
        
        # Insert or update schema version
        await db.execute(
            "INSERT OR IGNORE INTO schema_version (version) VALUES (?)",
            (SCHEMA_VERSION,)
        )
        
        await db.commit()


def initialize_database_sync(db_path: str) -> None:
    """Initialize the database schema (synchronous version)."""
    conn = sqlite3.connect(db_path)
    try:
        # Enable foreign keys
        conn.execute("PRAGMA foreign_keys = ON")
        
        # Execute schema
        conn.executescript(SCHEMA_SQL)
        
        # Insert or update schema version
        conn.execute(
            "INSERT OR IGNORE INTO schema_version (version) VALUES (?)",
            (SCHEMA_VERSION,)
        )
        
        conn.commit()
    finally:
        conn.close()
