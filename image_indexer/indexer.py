"""
Main indexer orchestration module.
"""

import logging
import asyncio
from pathlib import Path
from typing import Optional, List
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .scanner import DirectoryScanner
from .analyzer import ImageAnalyzer, AnalysisMode
from .storage import ImageStorage
from .models import ImageMetadata

logger = logging.getLogger(__name__)


class ImageIndexer:
    """Main orchestrator for indexing images."""
    
    def __init__(
        self,
        storage: ImageStorage,
        analyzer: ImageAnalyzer,
        scanner: Optional[DirectoryScanner] = None,
        max_workers: int = 4,
        batch_size: int = 10
    ):
        """
        Initialize the indexer.
        
        Args:
            storage: ImageStorage instance
            analyzer: ImageAnalyzer instance
            scanner: Optional DirectoryScanner (creates default if None)
            max_workers: Maximum number of worker threads for analysis
            batch_size: Number of images to process in each batch
        """
        self.storage = storage
        self.analyzer = analyzer
        self.scanner = scanner or DirectoryScanner()
        self.max_workers = max_workers
        self.batch_size = batch_size
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
    
    async def scan_directory(
        self,
        directory: str,
        recursive: bool = True,
        force_reindex: bool = False
    ) -> dict:
        """
        Scan and index a directory.
        
        Args:
            directory: Path to directory to scan
            recursive: Whether to scan subdirectories
            force_reindex: Whether to reindex all files even if unchanged
            
        Returns:
            Dictionary with scan statistics
        """
        start_time = datetime.now()
        stats = {
            'directory': directory,
            'files_found': 0,
            'files_indexed': 0,
            'files_skipped': 0,
            'files_failed': 0,
            'errors': []
        }
        
        logger.info(f"Starting scan of {directory} (recursive={recursive})")
        
        # Add to indexed directories
        await self.storage.add_indexed_directory(directory, recursive)
        
        # Scan for images
        image_paths = list(self.scanner.scan(directory, recursive))
        stats['files_found'] = len(image_paths)
        
        logger.info(f"Found {len(image_paths)} images")
        
        # Process in batches
        for i in range(0, len(image_paths), self.batch_size):
            batch = image_paths[i:i + self.batch_size]
            batch_stats = await self._process_batch(batch, force_reindex)
            
            stats['files_indexed'] += batch_stats['indexed']
            stats['files_skipped'] += batch_stats['skipped']
            stats['files_failed'] += batch_stats['failed']
            stats['errors'].extend(batch_stats['errors'])
            
            logger.info(
                f"Processed {min(i + self.batch_size, len(image_paths))}/{len(image_paths)} images"
            )
        
        # Update directory statistics
        await self.storage.update_directory_image_count(directory)
        
        elapsed = (datetime.now() - start_time).total_seconds()
        stats['elapsed_seconds'] = elapsed
        
        logger.info(
            f"Scan complete: {stats['files_indexed']} indexed, "
            f"{stats['files_skipped']} skipped, {stats['files_failed']} failed "
            f"in {elapsed:.1f}s"
        )
        
        return stats
    
    async def _process_batch(
        self,
        image_paths: List[Path],
        force_reindex: bool
    ) -> dict:
        """Process a batch of images."""
        stats = {
            'indexed': 0,
            'skipped': 0,
            'failed': 0,
            'errors': []
        }
        
        # Run analysis in thread pool
        loop = asyncio.get_event_loop()
        tasks = []
        
        for path in image_paths:
            task = loop.run_in_executor(
                self._executor,
                self._process_single_image,
                path,
                force_reindex
            )
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Aggregate results
        for result in results:
            if isinstance(result, Exception):
                stats['failed'] += 1
                stats['errors'].append(str(result))
            elif result == 'indexed':
                stats['indexed'] += 1
            elif result == 'skipped':
                stats['skipped'] += 1
            else:
                stats['failed'] += 1
        
        return stats
    
    def _process_single_image(
        self,
        path: Path,
        force_reindex: bool
    ) -> str:
        """
        Process a single image (runs in thread pool).
        
        Returns:
            'indexed', 'skipped', or 'failed'
        """
        try:
            # Extract basic metadata
            metadata = ImageMetadata.from_path(path)
            
            # Compute file hash
            file_hash = self.analyzer.compute_file_hash(path)
            metadata.file_hash = file_hash
            
            # Check if needs reindexing (synchronous check)
            if not force_reindex:
                # We need to check this synchronously
                # Create async task for this
                needs_reindex = asyncio.run(
                    self.storage.needs_reindexing(str(path), file_hash)
                )
                if not needs_reindex:
                    logger.debug(f"Skipping unchanged file: {path}")
                    return 'skipped'
            
            # Analyze image
            logger.debug(f"Analyzing image: {path}")
            analysis = self.analyzer.analyze_image(path)
            
            # Update metadata from analysis
            metadata.width = analysis['width']
            metadata.height = analysis['height']
            metadata.mime_type = analysis['mime_type']
            metadata.perceptual_hash = analysis['perceptual_hash']
            
            # Store in database
            asyncio.run(self.storage.add_or_update_image(metadata, analysis))
            
            if analysis['success']:
                logger.debug(f"Successfully indexed: {path}")
                return 'indexed'
            else:
                logger.error(f"Analysis failed for {path}: {analysis.get('error')}")
                return 'failed'
                
        except Exception as e:
            logger.error(f"Failed to process {path}: {e}")
            return 'failed'
    
    async def reindex_changed_files(
        self,
        directory: Optional[str] = None
    ) -> dict:
        """
        Reindex files that have changed.
        
        Args:
            directory: Optional directory to limit reindexing to
            
        Returns:
            Dictionary with reindex statistics
        """
        logger.info("Starting reindex of changed files")
        
        # If directory specified, scan it
        if directory:
            return await self.scan_directory(directory, force_reindex=False)
        
        # Otherwise, rescan all indexed directories
        directories = await self.storage.get_indexed_directories()
        
        total_stats = {
            'directories_scanned': 0,
            'files_found': 0,
            'files_indexed': 0,
            'files_skipped': 0,
            'files_failed': 0,
            'errors': []
        }
        
        for dir_info in directories:
            dir_path = dir_info['path']
            recursive = dir_info['recursive']
            
            logger.info(f"Rescanning directory: {dir_path}")
            stats = await self.scan_directory(dir_path, recursive, force_reindex=False)
            
            total_stats['directories_scanned'] += 1
            total_stats['files_found'] += stats['files_found']
            total_stats['files_indexed'] += stats['files_indexed']
            total_stats['files_skipped'] += stats['files_skipped']
            total_stats['files_failed'] += stats['files_failed']
            total_stats['errors'].extend(stats['errors'])
        
        return total_stats
    
    def __del__(self) -> None:
        """Cleanup executor on deletion."""
        if hasattr(self, '_executor'):
            self._executor.shutdown(wait=False)
