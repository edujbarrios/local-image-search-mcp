"""
Directory scanner for discovering image files.
"""

import logging
from pathlib import Path
from typing import Iterator, Set, Optional
import mimetypes

logger = logging.getLogger(__name__)


# Supported image formats
SUPPORTED_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tiff', '.tif',
    '.heic', '.heif', '.avif'
}

SUPPORTED_MIMETYPES = {
    'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp',
    'image/tiff', 'image/heic', 'image/heif', 'image/avif'
}


class DirectoryScanner:
    """Scans directories for image files."""
    
    def __init__(
        self,
        supported_extensions: Optional[Set[str]] = None,
        max_file_size: Optional[int] = None
    ):
        """
        Initialize the directory scanner.
        
        Args:
            supported_extensions: Set of file extensions to scan (e.g., {'.jpg', '.png'})
            max_file_size: Maximum file size in bytes (None for no limit)
        """
        self.supported_extensions = supported_extensions or SUPPORTED_EXTENSIONS
        self.max_file_size = max_file_size
        mimetypes.init()
    
    def scan(
        self,
        directory: str,
        recursive: bool = True,
        skip_hidden: bool = True
    ) -> Iterator[Path]:
        """
        Scan a directory for image files.
        
        Args:
            directory: Path to directory to scan
            recursive: Whether to scan subdirectories recursively
            skip_hidden: Whether to skip hidden files/directories
            
        Yields:
            Path objects for discovered image files
        """
        root_path = Path(directory).resolve()
        
        if not root_path.exists():
            logger.error(f"Directory does not exist: {directory}")
            return
        
        if not root_path.is_dir():
            logger.error(f"Path is not a directory: {directory}")
            return
        
        logger.info(f"Scanning directory: {root_path} (recursive={recursive})")
        
        try:
            pattern = "**/*" if recursive else "*"
            for file_path in root_path.glob(pattern):
                # Skip directories
                if not file_path.is_file():
                    continue
                
                # Skip hidden files
                if skip_hidden and file_path.name.startswith('.'):
                    continue
                
                # Check if hidden directory in path
                if skip_hidden and any(part.startswith('.') for part in file_path.parts):
                    continue
                
                # Check extension
                if file_path.suffix.lower() not in self.supported_extensions:
                    continue
                
                # Check file size
                if self.max_file_size:
                    try:
                        if file_path.stat().st_size > self.max_file_size:
                            logger.debug(f"Skipping large file: {file_path}")
                            continue
                    except OSError as e:
                        logger.warning(f"Cannot stat file {file_path}: {e}")
                        continue
                
                # Verify it's actually an image by checking mimetype
                mime_type, _ = mimetypes.guess_type(str(file_path))
                if mime_type and mime_type.startswith('image/'):
                    yield file_path
                elif file_path.suffix.lower() in self.supported_extensions:
                    # Trust extension if mimetype detection fails
                    yield file_path
                    
        except PermissionError as e:
            logger.error(f"Permission denied scanning {root_path}: {e}")
        except Exception as e:
            logger.error(f"Error scanning directory {root_path}: {e}")
    
    def count_images(self, directory: str, recursive: bool = True) -> int:
        """
        Count the number of images in a directory.
        
        Args:
            directory: Path to directory to scan
            recursive: Whether to scan subdirectories recursively
            
        Returns:
            Number of image files found
        """
        return sum(1 for _ in self.scan(directory, recursive))
