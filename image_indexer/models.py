"""
Data models for image metadata and analysis results.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path


@dataclass
class ImageMetadata:
    """Metadata extracted from an image file."""
    
    file_path: str
    file_name: str
    directory: str
    extension: str
    mime_type: Optional[str] = None
    file_size: int = 0
    width: int = 0
    height: int = 0
    file_hash: str = ""
    perceptual_hash: Optional[str] = None
    created_at: Optional[datetime] = None
    modified_at: Optional[datetime] = None
    
    # EXIF data
    exif: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_path(cls, file_path: Path) -> "ImageMetadata":
        """Create ImageMetadata from a file path."""
        stat = file_path.stat()
        return cls(
            file_path=str(file_path.absolute()),
            file_name=file_path.name,
            directory=str(file_path.parent.absolute()),
            extension=file_path.suffix.lower(),
            file_size=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_ctime),
            modified_at=datetime.fromtimestamp(stat.st_mtime),
        )


@dataclass
class ImageAnalysis:
    """Results from analyzing an image's content."""
    
    image_id: Optional[int] = None
    
    # OCR results
    ocr_text: Optional[str] = None
    ocr_confidence: Optional[float] = None
    
    # Caption/description
    caption: Optional[str] = None
    caption_confidence: Optional[float] = None
    caption_model: Optional[str] = None
    
    # Tags/labels
    tags: List[str] = field(default_factory=list)
    tag_confidences: Dict[str, float] = field(default_factory=dict)
    
    # Embedding for semantic search
    embedding: Optional[Any] = None  # numpy array
    embedding_model: Optional[str] = None
    embedding_dimension: int = 0
    
    # Error tracking
    error: Optional[str] = None


@dataclass
class SearchResult:
    """A single image search result."""
    
    image_id: int
    file_path: str
    file_name: str
    score: float
    
    # Content
    caption: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    ocr_text: Optional[str] = None
    
    # Metadata
    width: int = 0
    height: int = 0
    modified_at: Optional[datetime] = None
    file_size: int = 0
    
    # Match explanation
    match_reason: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "image_id": self.image_id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "score": round(self.score, 4),
            "caption": self.caption,
            "tags": self.tags,
            "ocr_text": self.ocr_text[:200] if self.ocr_text else None,  # Truncate
            "width": self.width,
            "height": self.height,
            "modified_at": self.modified_at.isoformat() if self.modified_at else None,
            "file_size": self.file_size,
            "match_reason": self.match_reason,
        }
