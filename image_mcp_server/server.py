"""
MCP server for natural-language image search.
"""

import logging
import os
import asyncio
from pathlib import Path
from typing import Any, Optional
import sys

from mcp.server import Server
from mcp.types import Tool, TextContent, ImageContent, EmbeddedResource
import mcp.server.stdio

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from database_schema import initialize_database
from image_indexer import (
    ImageIndexer,
    ImageAnalyzer,
    ImageStorage,
    DirectoryScanner,
    AnalysisMode
)

logger = logging.getLogger(__name__)


class ImageSearchServer:
    """MCP server for image search functionality."""
    
    def __init__(self, db_path: str, analysis_mode: str = "local"):
        """
        Initialize the image search server.
        
        Args:
            db_path: Path to SQLite database
            analysis_mode: Mode for image analysis (local, api, or hybrid)
        """
        self.db_path = db_path
        self.storage = ImageStorage(db_path)
        
        # Parse analysis mode
        mode_map = {
            "local": AnalysisMode.LOCAL,
            "api": AnalysisMode.API,
            "hybrid": AnalysisMode.HYBRID
        }
        mode = mode_map.get(analysis_mode.lower(), AnalysisMode.LOCAL)
        
        self.analyzer = ImageAnalyzer(mode=mode)
        self.scanner = DirectoryScanner()
        self.indexer = ImageIndexer(
            storage=self.storage,
            analyzer=self.analyzer,
            scanner=self.scanner,
            max_workers=int(os.getenv("MAX_WORKERS", "4")),
            batch_size=int(os.getenv("BATCH_SIZE", "10"))
        )
        
        # Create MCP server
        self.server = Server("image-search")
        self._register_handlers()
        
        logger.info(f"ImageSearchServer initialized with database: {db_path}")
    
    def _register_handlers(self) -> None:
        """Register MCP tool handlers."""
        
        @self.server.list_tools()
        async def list_tools() -> list[Tool]:
            """List available tools."""
            return [
                Tool(
                    name="scan_directory",
                    description="Scan a local directory for images and index them for searching. "
                               "This will extract text (OCR), generate captions, tags, and embeddings "
                               "for each image found. Can scan recursively through subdirectories.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute path to the directory to scan"
                            },
                            "recursive": {
                                "type": "boolean",
                                "description": "Whether to scan subdirectories recursively",
                                "default": True
                            },
                            "force_reindex": {
                                "type": "boolean",
                                "description": "Force reindexing of all files even if unchanged",
                                "default": False
                            }
                        },
                        "required": ["path"]
                    }
                ),
                Tool(
                    name="search_images",
                    description="Search for images using natural language queries. Searches across "
                               "image captions, OCR text, and tags. Supports queries like 'find screenshots "
                               "with Python code', 'images with dogs', 'receipts or invoices', etc.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Natural language search query"
                            },
                            "path": {
                                "type": "string",
                                "description": "Optional path prefix to filter results to a specific directory"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of results to return",
                                "default": 20,
                                "minimum": 1,
                                "maximum": 100
                            }
                        },
                        "required": ["query"]
                    }
                ),
                Tool(
                    name="get_image_details",
                    description="Get detailed information about a specific image, including its caption, "
                               "OCR text, tags, EXIF metadata, and file information.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute path to the image file"
                            }
                        },
                        "required": ["path"]
                    }
                ),
                Tool(
                    name="find_similar_images",
                    description="Find images visually similar to a given image using semantic embeddings. "
                               "Returns images with similar content, style, or subject matter.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute path to the reference image"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of similar images to return",
                                "default": 10,
                                "minimum": 1,
                                "maximum": 50
                            }
                        },
                        "required": ["path"]
                    }
                ),
                Tool(
                    name="reindex_changed_files",
                    description="Reindex files that have been modified since last indexing. "
                               "Checks file hashes to detect changes. Can target a specific directory "
                               "or reindex all previously indexed directories.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Optional directory path to limit reindexing to. "
                                             "If not provided, reindexes all indexed directories."
                            }
                        }
                    }
                ),
                Tool(
                    name="list_indexed_directories",
                    description="List all directories that have been indexed for searching, "
                               "along with their statistics (number of images, last scan time, etc.).",
                    inputSchema={
                        "type": "object",
                        "properties": {}
                    }
                ),
                Tool(
                    name="remove_indexed_directory",
                    description="Remove a directory from the indexed list. Note: this does not delete "
                               "the indexed data, it just marks the directory as inactive.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute path to the directory to remove"
                            }
                        },
                        "required": ["path"]
                    }
                ),
                Tool(
                    name="get_statistics",
                    description="Get overall statistics about the image index, including total images, "
                               "indexed count, images with OCR/captions/embeddings, etc.",
                    inputSchema={
                        "type": "object",
                        "properties": {}
                    }
                ),
            ]
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Any) -> list[TextContent]:
            """Handle tool calls."""
            try:
                if name == "scan_directory":
                    return await self._handle_scan_directory(arguments)
                elif name == "search_images":
                    return await self._handle_search_images(arguments)
                elif name == "get_image_details":
                    return await self._handle_get_image_details(arguments)
                elif name == "find_similar_images":
                    return await self._handle_find_similar_images(arguments)
                elif name == "reindex_changed_files":
                    return await self._handle_reindex_changed_files(arguments)
                elif name == "list_indexed_directories":
                    return await self._handle_list_indexed_directories(arguments)
                elif name == "remove_indexed_directory":
                    return await self._handle_remove_indexed_directory(arguments)
                elif name == "get_statistics":
                    return await self._handle_get_statistics(arguments)
                else:
                    return [TextContent(type="text", text=f"Unknown tool: {name}")]
            except Exception as e:
                logger.error(f"Error handling tool {name}: {e}", exc_info=True)
                return [TextContent(type="text", text=f"Error: {str(e)}")]
    
    async def _handle_scan_directory(self, arguments: dict) -> list[TextContent]:
        """Handle scan_directory tool call."""
        path = arguments["path"]
        recursive = arguments.get("recursive", True)
        force_reindex = arguments.get("force_reindex", False)
        
        # Validate path
        if not Path(path).exists():
            return [TextContent(
                type="text",
                text=f"Error: Directory does not exist: {path}"
            )]
        
        # Perform scan
        stats = await self.indexer.scan_directory(path, recursive, force_reindex)
        
        # Format response
        response = f"""Successfully scanned directory: {path}

**Statistics:**
- Files found: {stats['files_found']}
- Files indexed: {stats['files_indexed']}
- Files skipped (unchanged): {stats['files_skipped']}
- Files failed: {stats['files_failed']}
- Time elapsed: {stats['elapsed_seconds']:.1f} seconds

"""
        
        if stats['errors']:
            response += f"\n**Errors ({len(stats['errors'])}):**\n"
            for error in stats['errors'][:5]:  # Show first 5 errors
                response += f"- {error}\n"
            if len(stats['errors']) > 5:
                response += f"... and {len(stats['errors']) - 5} more errors\n"
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_search_images(self, arguments: dict) -> list[TextContent]:
        """Handle search_images tool call."""
        query = arguments["query"]
        path_filter = arguments.get("path")
        limit = arguments.get("limit", 20)
        
        # Perform text search
        results = await self.storage.search_images(query, path_filter, limit)
        
        if not results:
            return [TextContent(
                type="text",
                text=f"No images found matching query: '{query}'"
            )]
        
        # Format results
        response = f"Found {len(results)} image(s) matching '{query}':\n\n"
        
        for i, result in enumerate(results, 1):
            response += f"**{i}. {result.file_name}** (score: {result.score:.3f})\n"
            response += f"   Path: {result.file_path}\n"
            
            if result.caption:
                response += f"   Caption: {result.caption}\n"
            
            if result.tags:
                response += f"   Tags: {', '.join(result.tags)}\n"
            
            if result.ocr_text:
                # Truncate OCR text
                ocr_preview = result.ocr_text[:150]
                if len(result.ocr_text) > 150:
                    ocr_preview += "..."
                response += f"   Text: {ocr_preview}\n"
            
            response += f"   Size: {result.width}x{result.height}, {result.file_size} bytes\n"
            response += "\n"
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_get_image_details(self, arguments: dict) -> list[TextContent]:
        """Handle get_image_details tool call."""
        path = arguments["path"]
        
        details = await self.storage.get_image_details(path)
        
        if not details:
            return [TextContent(
                type="text",
                text=f"Image not found in index: {path}\n"
                     "You may need to scan the directory first."
            )]
        
        # Format response
        response = f"**Image Details: {details['file_name']}**\n\n"
        response += f"**File Information:**\n"
        response += f"- Path: {details['file_path']}\n"
        response += f"- Size: {details['width']}x{details['height']} pixels\n"
        response += f"- File size: {details['file_size']} bytes\n"
        response += f"- Type: {details['mime_type']}\n"
        response += f"- Modified: {details['modified_at']}\n"
        response += f"- Indexing status: {details['indexing_status']}\n\n"
        
        if details.get('caption'):
            cap_info = details['caption']
            response += f"**Caption:**\n{cap_info['caption']}\n"
            if cap_info.get('confidence'):
                response += f"(confidence: {cap_info['confidence']:.2f})\n"
            response += "\n"
        
        if details.get('tags'):
            tags = [tag['tag'] for tag in details['tags']]
            response += f"**Tags:** {', '.join(tags)}\n\n"
        
        if details.get('ocr_text'):
            ocr_info = details['ocr_text']
            response += f"**OCR Text:**\n{ocr_info['full_text']}\n"
            if ocr_info.get('confidence'):
                response += f"(confidence: {ocr_info['confidence']:.2f})\n"
            response += "\n"
        
        if details.get('exif'):
            response += f"**EXIF Data:**\n"
            exif = details['exif']
            for key, value in list(exif.items())[:10]:  # Show first 10 fields
                response += f"- {key}: {value}\n"
            if len(exif) > 10:
                response += f"... and {len(exif) - 10} more fields\n"
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_find_similar_images(self, arguments: dict) -> list[TextContent]:
        """Handle find_similar_images tool call."""
        path = arguments["path"]
        limit = arguments.get("limit", 10)
        
        # Check if image exists in index
        image_details = await self.storage.get_image_by_path(path)
        if not image_details:
            return [TextContent(
                type="text",
                text=f"Image not found in index: {path}\n"
                     "You may need to scan the directory first."
            )]
        
        # Get the image's embedding
        image_id = image_details['id']
        import numpy as np
        import aiosqlite
        
        async with aiosqlite.connect(self.storage.db_path) as db:
            cursor = await db.execute(
                "SELECT embedding, dimension FROM embeddings WHERE image_id = ?",
                (image_id,)
            )
            row = await cursor.fetchone()
            
            if not row:
                return [TextContent(
                    type="text",
                    text=f"No embedding found for image: {path}\n"
                         "The image may not have been fully indexed."
                )]
            
            embedding_bytes, dimension = row
            query_embedding = np.frombuffer(embedding_bytes, dtype=np.float32)
        
        # Find similar images
        results = await self.storage.find_similar_by_embedding(
            query_embedding,
            limit=limit + 1  # +1 because the query image itself will be in results
        )
        
        # Filter out the query image itself
        results = [r for r in results if r.file_path != path][:limit]
        
        if not results:
            return [TextContent(
                type="text",
                text=f"No similar images found for: {path}"
            )]
        
        # Format response
        response = f"Found {len(results)} image(s) similar to '{Path(path).name}':\n\n"
        
        for i, result in enumerate(results, 1):
            response += f"**{i}. {result.file_name}** (similarity: {result.score:.3f})\n"
            response += f"   Path: {result.file_path}\n"
            
            if result.caption:
                response += f"   Caption: {result.caption}\n"
            
            if result.tags:
                response += f"   Tags: {', '.join(result.tags)}\n"
            
            response += "\n"
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_reindex_changed_files(self, arguments: dict) -> list[TextContent]:
        """Handle reindex_changed_files tool call."""
        path = arguments.get("path")
        
        stats = await self.indexer.reindex_changed_files(path)
        
        # Format response
        if path:
            response = f"Reindexed directory: {path}\n\n"
        else:
            response = f"Reindexed all directories\n\n"
            response += f"Directories scanned: {stats.get('directories_scanned', 1)}\n"
        
        response += f"""**Statistics:**
- Files found: {stats['files_found']}
- Files reindexed: {stats['files_indexed']}
- Files skipped (unchanged): {stats['files_skipped']}
- Files failed: {stats['files_failed']}
"""
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_list_indexed_directories(self, arguments: dict) -> list[TextContent]:
        """Handle list_indexed_directories tool call."""
        directories = await self.storage.get_indexed_directories()
        
        if not directories:
            return [TextContent(
                type="text",
                text="No directories have been indexed yet.\n"
                     "Use scan_directory to index a directory."
            )]
        
        response = f"**Indexed Directories ({len(directories)}):**\n\n"
        
        for dir_info in directories:
            response += f"📁 **{dir_info['path']}**\n"
            response += f"   - Images: {dir_info['image_count']}\n"
            response += f"   - Recursive: {bool(dir_info['recursive'])}\n"
            response += f"   - Added: {dir_info['added_at']}\n"
            response += f"   - Last scan: {dir_info['last_scan_at']}\n"
            response += "\n"
        
        return [TextContent(type="text", text=response)]
    
    async def _handle_remove_indexed_directory(self, arguments: dict) -> list[TextContent]:
        """Handle remove_indexed_directory tool call."""
        path = arguments["path"]
        
        success = await self.storage.remove_indexed_directory(path)
        
        if success:
            return [TextContent(
                type="text",
                text=f"Successfully removed directory from index: {path}\n"
                     "Note: Indexed image data has been preserved."
            )]
        else:
            return [TextContent(
                type="text",
                text=f"Directory not found in index: {path}"
            )]
    
    async def _handle_get_statistics(self, arguments: dict) -> list[TextContent]:
        """Handle get_statistics tool call."""
        stats = await self.storage.get_statistics()
        
        response = "**Image Search Index Statistics:**\n\n"
        response += f"- Total images: {stats['total_images']}\n"
        response += f"- Successfully indexed: {stats['indexed_images']}\n"
        response += f"- Failed indexing: {stats['failed_images']}\n"
        response += f"- Images with OCR text: {stats['images_with_ocr']}\n"
        response += f"- Images with captions: {stats['images_with_captions']}\n"
        response += f"- Images with embeddings: {stats['images_with_embeddings']}\n"
        response += f"- Indexed directories: {stats['indexed_directories']}\n"
        
        return [TextContent(type="text", text=response)]
    
    async def run(self) -> None:
        """Run the MCP server."""
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )


async def main():
    """Main entry point for the MCP server."""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    # Get configuration
    db_path = os.getenv("DATABASE_PATH", "./image_search.db")
    analysis_mode = os.getenv("IMAGE_ANALYSIS_MODE", "local")
    
    # Initialize database
    await initialize_database(db_path)
    
    # Create and run server
    server = ImageSearchServer(db_path, analysis_mode)
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
