"""
Storage layer for persisting image metadata and analysis results.
"""

import logging
import json
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path
import numpy as np

import aiosqlite

from .models import ImageMetadata, ImageAnalysis, SearchResult

logger = logging.getLogger(__name__)


class ImageStorage:
    """Handles persistence of image data to SQLite database."""
    
    def __init__(self, db_path: str):
        """
        Initialize storage.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
    
    async def add_or_update_image(
        self,
        metadata: ImageMetadata,
        analysis: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Add or update an image in the database.
        
        Args:
            metadata: Image metadata
            analysis: Optional analysis results
            
        Returns:
            Image ID
        """
        async with aiosqlite.connect(self.db_path) as db:
            # Insert or update main image record
            cursor = await db.execute(
                """
                INSERT INTO images (
                    file_path, file_name, directory, extension, mime_type,
                    file_size, width, height, file_hash, perceptual_hash,
                    created_at, modified_at, indexing_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    file_name = excluded.file_name,
                    file_size = excluded.file_size,
                    width = excluded.width,
                    height = excluded.height,
                    file_hash = excluded.file_hash,
                    perceptual_hash = excluded.perceptual_hash,
                    modified_at = excluded.modified_at,
                    last_scanned_at = CURRENT_TIMESTAMP
                """,
                (
                    metadata.file_path,
                    metadata.file_name,
                    metadata.directory,
                    metadata.extension,
                    metadata.mime_type,
                    metadata.file_size,
                    metadata.width,
                    metadata.height,
                    metadata.file_hash,
                    metadata.perceptual_hash,
                    metadata.created_at,
                    metadata.modified_at,
                    'pending'
                )
            )
            
            # Get image ID
            cursor = await db.execute(
                "SELECT id FROM images WHERE file_path = ?",
                (metadata.file_path,)
            )
            row = await cursor.fetchone()
            image_id = row[0]
            
            # Store analysis results if provided
            if analysis:
                await self._store_analysis(db, image_id, analysis)
                
                # Update indexing status
                status = 'completed' if analysis.get('success') else 'failed'
                error = analysis.get('error')
                await db.execute(
                    "UPDATE images SET indexing_status = ?, indexing_error = ? WHERE id = ?",
                    (status, error, image_id)
                )
            
            await db.commit()
            return image_id
    
    async def _store_analysis(
        self,
        db: aiosqlite.Connection,
        image_id: int,
        analysis: Dict[str, Any]
    ) -> None:
        """Store analysis results for an image."""
        
        # Store EXIF data
        if analysis.get('exif'):
            await db.execute(
                """
                INSERT OR REPLACE INTO exif_data (image_id, raw_exif)
                VALUES (?, ?)
                """,
                (image_id, json.dumps(analysis['exif']))
            )
        
        # Store OCR text
        if analysis.get('ocr_text'):
            await db.execute(
                """
                INSERT OR REPLACE INTO ocr_text (image_id, full_text, confidence)
                VALUES (?, ?, ?)
                """,
                (image_id, analysis['ocr_text'], analysis.get('ocr_confidence'))
            )
        
        # Store caption
        if analysis.get('caption'):
            await db.execute(
                """
                INSERT OR REPLACE INTO captions (image_id, caption, model, confidence)
                VALUES (?, ?, ?, ?)
                """,
                (
                    image_id,
                    analysis['caption'],
                    analysis.get('caption_model'),
                    analysis.get('caption_confidence')
                )
            )
        
        # Store tags
        if analysis.get('tags'):
            # Delete old tags
            await db.execute("DELETE FROM tags WHERE image_id = ?", (image_id,))
            # Insert new tags
            for tag in analysis['tags']:
                await db.execute(
                    "INSERT INTO tags (image_id, tag, source) VALUES (?, ?, ?)",
                    (image_id, tag, 'caption')
                )
        
        # Store embedding
        if analysis.get('embedding') is not None:
            embedding_bytes = analysis['embedding'].tobytes()
            await db.execute(
                """
                INSERT OR REPLACE INTO embeddings (
                    image_id, model, embedding, dimension
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    image_id,
                    analysis.get('embedding_model'),
                    embedding_bytes,
                    analysis.get('embedding_dimension')
                )
            )
    
    async def get_image_by_path(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Get image record by file path."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM images WHERE file_path = ?",
                (file_path,)
            )
            row = await cursor.fetchone()
            if row:
                return dict(row)
        return None
    
    async def get_image_details(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Get complete image details including analysis results."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            # Get base image data
            cursor = await db.execute(
                "SELECT * FROM images WHERE file_path = ?",
                (file_path,)
            )
            image_row = await cursor.fetchone()
            if not image_row:
                return None
            
            result = dict(image_row)
            image_id = result['id']
            
            # Get OCR text
            cursor = await db.execute(
                "SELECT full_text, confidence FROM ocr_text WHERE image_id = ?",
                (image_id,)
            )
            ocr_row = await cursor.fetchone()
            if ocr_row:
                result['ocr_text'] = dict(ocr_row)
            
            # Get caption
            cursor = await db.execute(
                "SELECT caption, model, confidence FROM captions WHERE image_id = ?",
                (image_id,)
            )
            caption_row = await cursor.fetchone()
            if caption_row:
                result['caption'] = dict(caption_row)
            
            # Get tags
            cursor = await db.execute(
                "SELECT tag, confidence FROM tags WHERE image_id = ?",
                (image_id,)
            )
            tags = await cursor.fetchall()
            result['tags'] = [dict(row) for row in tags]
            
            # Get EXIF
            cursor = await db.execute(
                "SELECT raw_exif FROM exif_data WHERE image_id = ?",
                (image_id,)
            )
            exif_row = await cursor.fetchone()
            if exif_row and exif_row['raw_exif']:
                result['exif'] = json.loads(exif_row['raw_exif'])
            
            return result
    
    async def needs_reindexing(self, file_path: str, file_hash: str) -> bool:
        """Check if a file needs to be reindexed based on hash."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT file_hash, indexing_status FROM images WHERE file_path = ?",
                (file_path,)
            )
            row = await cursor.fetchone()
            if not row:
                return True  # New file
            
            stored_hash, status = row
            # Reindex if hash changed or previous indexing failed
            return stored_hash != file_hash or status == 'failed'
    
    async def add_indexed_directory(
        self,
        path: str,
        recursive: bool = True
    ) -> None:
        """Add a directory to the indexed directories list."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO indexed_directories (path, recursive, last_scan_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (path, recursive)
            )
            await db.commit()
    
    async def get_indexed_directories(self) -> List[Dict[str, Any]]:
        """Get list of indexed directories."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, path, recursive, added_at, last_scan_at, image_count, status
                FROM indexed_directories
                WHERE status = 'active'
                ORDER BY path
                """
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def remove_indexed_directory(self, path: str) -> bool:
        """Remove a directory from the indexed list."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "UPDATE indexed_directories SET status = 'removed' WHERE path = ?",
                (path,)
            )
            await db.commit()
            return cursor.rowcount > 0
    
    async def update_directory_image_count(self, path: str) -> None:
        """Update the image count for a directory."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM images WHERE directory LIKE ? || '%'",
                (path,)
            )
            count = (await cursor.fetchone())[0]
            
            await db.execute(
                "UPDATE indexed_directories SET image_count = ? WHERE path = ?",
                (count, path)
            )
            await db.commit()
    
    async def search_images(
        self,
        query: str,
        path_filter: Optional[str] = None,
        limit: int = 20
    ) -> List[SearchResult]:
        """
        Search for images using text search on OCR and captions.
        
        Args:
            query: Search query
            path_filter: Optional path prefix to filter results
            limit: Maximum number of results
            
        Returns:
            List of search results
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            # Search in both OCR and captions using FTS
            search_query = f"""
                SELECT 
                    i.id,
                    i.file_path,
                    i.file_name,
                    i.width,
                    i.height,
                    i.modified_at,
                    i.file_size,
                    c.caption,
                    o.full_text as ocr_text,
                    MAX(
                        COALESCE(ocr_fts.rank, 0) + COALESCE(caption_fts.rank, 0)
                    ) as score
                FROM images i
                LEFT JOIN ocr_text o ON i.id = o.image_id
                LEFT JOIN captions c ON i.id = c.image_id
                LEFT JOIN ocr_fts ON o.id = ocr_fts.rowid
                LEFT JOIN caption_fts ON c.id = caption_fts.rowid
                WHERE (
                    ocr_fts MATCH ? OR caption_fts MATCH ?
                )
            """
            
            params = [query, query]
            
            if path_filter:
                search_query += " AND i.directory LIKE ?"
                params.append(f"{path_filter}%")
            
            search_query += """
                GROUP BY i.id
                ORDER BY score DESC
                LIMIT ?
            """
            params.append(limit)
            
            cursor = await db.execute(search_query, params)
            rows = await cursor.fetchall()
            
            results = []
            for row in rows:
                row_dict = dict(row)
                
                # Get tags
                tag_cursor = await db.execute(
                    "SELECT tag FROM tags WHERE image_id = ?",
                    (row_dict['id'],)
                )
                tags = [t[0] for t in await tag_cursor.fetchall()]
                
                result = SearchResult(
                    image_id=row_dict['id'],
                    file_path=row_dict['file_path'],
                    file_name=row_dict['file_name'],
                    score=abs(float(row_dict['score'])),  # FTS ranks are negative
                    caption=row_dict.get('caption'),
                    tags=tags,
                    ocr_text=row_dict.get('ocr_text'),
                    width=row_dict['width'],
                    height=row_dict['height'],
                    modified_at=datetime.fromisoformat(row_dict['modified_at']) if row_dict.get('modified_at') else None,
                    file_size=row_dict['file_size'],
                    match_reason="text match"
                )
                results.append(result)
            
            return results
    
    async def get_all_embeddings(self, model: str = "clip-ViT-B-32") -> Tuple[List[int], np.ndarray]:
        """
        Get all embeddings for a specific model.
        
        Returns:
            Tuple of (image_ids, embeddings_matrix)
        """
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT image_id, embedding, dimension FROM embeddings WHERE model = ?",
                (model,)
            )
            rows = await cursor.fetchall()
            
            if not rows:
                return [], np.array([])
            
            image_ids = []
            embeddings = []
            
            for row in rows:
                image_id, embedding_bytes, dimension = row
                embedding = np.frombuffer(embedding_bytes, dtype=np.float32)
                image_ids.append(image_id)
                embeddings.append(embedding)
            
            return image_ids, np.array(embeddings)
    
    async def find_similar_by_embedding(
        self,
        query_embedding: np.ndarray,
        limit: int = 10,
        model: str = "clip-ViT-B-32"
    ) -> List[SearchResult]:
        """
        Find similar images using embedding similarity.
        
        Args:
            query_embedding: Query embedding vector
            limit: Maximum number of results
            model: Embedding model name
            
        Returns:
            List of search results
        """
        # Get all embeddings
        image_ids, embeddings = await self.get_all_embeddings(model)
        
        if len(image_ids) == 0:
            return []
        
        # Compute cosine similarity
        from sklearn.metrics.pairwise import cosine_similarity
        similarities = cosine_similarity([query_embedding], embeddings)[0]
        
        # Get top results
        top_indices = np.argsort(similarities)[::-1][:limit]
        top_image_ids = [image_ids[i] for i in top_indices]
        top_scores = [similarities[i] for i in top_indices]
        
        # Fetch image details
        results = []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            for image_id, score in zip(top_image_ids, top_scores):
                cursor = await db.execute(
                    """
                    SELECT i.*, c.caption, o.full_text as ocr_text
                    FROM images i
                    LEFT JOIN captions c ON i.id = c.image_id
                    LEFT JOIN ocr_text o ON i.id = o.image_id
                    WHERE i.id = ?
                    """,
                    (image_id,)
                )
                row = await cursor.fetchone()
                if row:
                    row_dict = dict(row)
                    
                    # Get tags
                    tag_cursor = await db.execute(
                        "SELECT tag FROM tags WHERE image_id = ?",
                        (image_id,)
                    )
                    tags = [t[0] for t in await tag_cursor.fetchall()]
                    
                    result = SearchResult(
                        image_id=row_dict['id'],
                        file_path=row_dict['file_path'],
                        file_name=row_dict['file_name'],
                        score=float(score),
                        caption=row_dict.get('caption'),
                        tags=tags,
                        ocr_text=row_dict.get('ocr_text'),
                        width=row_dict['width'],
                        height=row_dict['height'],
                        modified_at=datetime.fromisoformat(row_dict['modified_at']) if row_dict.get('modified_at') else None,
                        file_size=row_dict['file_size'],
                        match_reason="semantic similarity"
                    )
                    results.append(result)
        
        return results
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get database statistics."""
        async with aiosqlite.connect(self.db_path) as db:
            stats = {}
            
            # Total images
            cursor = await db.execute("SELECT COUNT(*) FROM images")
            stats['total_images'] = (await cursor.fetchone())[0]
            
            # Indexed images
            cursor = await db.execute(
                "SELECT COUNT(*) FROM images WHERE indexing_status = 'completed'"
            )
            stats['indexed_images'] = (await cursor.fetchone())[0]
            
            # Failed images
            cursor = await db.execute(
                "SELECT COUNT(*) FROM images WHERE indexing_status = 'failed'"
            )
            stats['failed_images'] = (await cursor.fetchone())[0]
            
            # Images with OCR
            cursor = await db.execute("SELECT COUNT(*) FROM ocr_text")
            stats['images_with_ocr'] = (await cursor.fetchone())[0]
            
            # Images with captions
            cursor = await db.execute("SELECT COUNT(*) FROM captions")
            stats['images_with_captions'] = (await cursor.fetchone())[0]
            
            # Images with embeddings
            cursor = await db.execute("SELECT COUNT(DISTINCT image_id) FROM embeddings")
            stats['images_with_embeddings'] = (await cursor.fetchone())[0]
            
            # Indexed directories
            cursor = await db.execute(
                "SELECT COUNT(*) FROM indexed_directories WHERE status = 'active'"
            )
            stats['indexed_directories'] = (await cursor.fetchone())[0]
            
            return stats
