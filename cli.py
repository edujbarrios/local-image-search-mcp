"""
Command-line interface for testing and managing the image index.
"""

import asyncio
import argparse
import logging
from pathlib import Path
import sys
from dotenv import load_dotenv
import os

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from database_schema import initialize_database
from image_indexer import (
    ImageIndexer,
    ImageAnalyzer,
    ImageStorage,
    DirectoryScanner,
    AnalysisMode
)


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Local Image Search MCP CLI - Manage and search local image index"
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Init command
    subparsers.add_parser('init', help='Initialize database')
    
    # Scan command
    scan_parser = subparsers.add_parser('scan', help='Scan a directory')
    scan_parser.add_argument('path', help='Directory path to scan')
    scan_parser.add_argument('-r', '--recursive', action='store_true', 
                           default=True, help='Scan recursively (default: True)')
    scan_parser.add_argument('-f', '--force', action='store_true',
                           help='Force reindex all files')
    
    # Search command
    search_parser = subparsers.add_parser('search', help='Search for images')
    search_parser.add_argument('query', help='Search query')
    search_parser.add_argument('-l', '--limit', type=int, default=10,
                             help='Maximum results (default: 10)')
    search_parser.add_argument('-p', '--path', help='Filter by path prefix')
    
    # Details command
    details_parser = subparsers.add_parser('details', help='Get image details')
    details_parser.add_argument('path', help='Image file path')
    
    # Similar command
    similar_parser = subparsers.add_parser('similar', help='Find similar images')
    similar_parser.add_argument('path', help='Reference image path')
    similar_parser.add_argument('-l', '--limit', type=int, default=5,
                              help='Maximum results (default: 5)')
    
    # List command
    subparsers.add_parser('list', help='List indexed directories')
    
    # Stats command
    subparsers.add_parser('stats', help='Show index statistics')
    
    # Reindex command
    reindex_parser = subparsers.add_parser('reindex', help='Reindex changed files')
    reindex_parser.add_argument('-p', '--path', help='Directory to reindex (default: all)')
    
    args = parser.parse_args()
    
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Load environment
    load_dotenv()
    db_path = os.getenv("DATABASE_PATH", "./image_search.db")
    analysis_mode = os.getenv("IMAGE_ANALYSIS_MODE", "local")
    
    # Initialize database
    await initialize_database(db_path)
    
    # Create components
    storage = ImageStorage(db_path)
    mode_map = {
        "local": AnalysisMode.LOCAL,
        "api": AnalysisMode.API,
        "hybrid": AnalysisMode.HYBRID
    }
    analyzer = ImageAnalyzer(mode=mode_map.get(analysis_mode, AnalysisMode.LOCAL))
    indexer = ImageIndexer(storage, analyzer)
    
    # Execute command
    if args.command == 'init':
        print(f"✓ Database initialized: {db_path}")
    
    elif args.command == 'scan':
        print(f"Scanning directory: {args.path}")
        stats = await indexer.scan_directory(
            args.path,
            recursive=args.recursive,
            force_reindex=args.force
        )
        print(f"\n✓ Scan complete!")
        print(f"  Files found: {stats['files_found']}")
        print(f"  Files indexed: {stats['files_indexed']}")
        print(f"  Files skipped: {stats['files_skipped']}")
        print(f"  Files failed: {stats['files_failed']}")
        print(f"  Time: {stats['elapsed_seconds']:.1f}s")
    
    elif args.command == 'search':
        print(f"Searching for: {args.query}\n")
        results = await storage.search_images(
            args.query,
            path_filter=args.path,
            limit=args.limit
        )
        
        if not results:
            print("No results found.")
        else:
            print(f"Found {len(results)} result(s):\n")
            for i, result in enumerate(results, 1):
                print(f"{i}. {result.file_name} (score: {result.score:.3f})")
                print(f"   Path: {result.file_path}")
                if result.caption:
                    print(f"   Caption: {result.caption}")
                if result.ocr_text:
                    print(f"   Text: {result.ocr_text[:100]}...")
                print()
    
    elif args.command == 'details':
        details = await storage.get_image_details(args.path)
        if not details:
            print(f"Image not found: {args.path}")
        else:
            print(f"\n📷 {details['file_name']}\n")
            print(f"Path: {details['file_path']}")
            print(f"Size: {details['width']}x{details['height']}")
            print(f"Modified: {details['modified_at']}")
            print(f"Status: {details['indexing_status']}")
            
            if details.get('caption'):
                print(f"\nCaption: {details['caption']['caption']}")
            
            if details.get('tags'):
                tags = [t['tag'] for t in details['tags']]
                print(f"Tags: {', '.join(tags)}")
            
            if details.get('ocr_text'):
                print(f"\nOCR Text:\n{details['ocr_text']['full_text']}")
    
    elif args.command == 'similar':
        import numpy as np
        
        # Get image details
        image_details = await storage.get_image_by_path(args.path)
        if not image_details:
            print(f"Image not found: {args.path}")
            return
        
        # Get embedding
        import aiosqlite
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(
                "SELECT embedding FROM embeddings WHERE image_id = ?",
                (image_details['id'],)
            )
            row = await cursor.fetchone()
            if not row:
                print(f"No embedding found for: {args.path}")
                return
            
            query_embedding = np.frombuffer(row[0], dtype=np.float32)
        
        # Find similar
        results = await storage.find_similar_by_embedding(
            query_embedding,
            limit=args.limit + 1
        )
        
        # Filter out query image
        results = [r for r in results if r.file_path != args.path][:args.limit]
        
        if not results:
            print("No similar images found.")
        else:
            print(f"\nFound {len(results)} similar image(s):\n")
            for i, result in enumerate(results, 1):
                print(f"{i}. {result.file_name} (similarity: {result.score:.3f})")
                print(f"   Path: {result.file_path}")
                if result.caption:
                    print(f"   Caption: {result.caption}")
                print()
    
    elif args.command == 'list':
        directories = await storage.get_indexed_directories()
        if not directories:
            print("No directories indexed yet.")
        else:
            print(f"\nIndexed directories ({len(directories)}):\n")
            for dir_info in directories:
                print(f"📁 {dir_info['path']}")
                print(f"   Images: {dir_info['image_count']}")
                print(f"   Recursive: {dir_info['recursive']}")
                print(f"   Last scan: {dir_info['last_scan_at']}")
                print()
    
    elif args.command == 'stats':
        stats = await storage.get_statistics()
        print("\n📊 Index Statistics:\n")
        print(f"Total images: {stats['total_images']}")
        print(f"Indexed: {stats['indexed_images']}")
        print(f"Failed: {stats['failed_images']}")
        print(f"With OCR: {stats['images_with_ocr']}")
        print(f"With captions: {stats['images_with_captions']}")
        print(f"With embeddings: {stats['images_with_embeddings']}")
        print(f"Indexed directories: {stats['indexed_directories']}")
    
    elif args.command == 'reindex':
        print("Reindexing changed files...")
        stats = await indexer.reindex_changed_files(args.path)
        print(f"\n✓ Reindex complete!")
        if args.path:
            print(f"  Directory: {args.path}")
        else:
            print(f"  Directories: {stats.get('directories_scanned', 0)}")
        print(f"  Files found: {stats['files_found']}")
        print(f"  Files reindexed: {stats['files_indexed']}")
        print(f"  Files skipped: {stats['files_skipped']}")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())
