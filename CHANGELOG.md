# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2025-01-XX

### Added
- Initial release of Local Image Search MCP
- Core MCP server with 8 tools for image search and management
- Image indexer with OCR, captioning, and semantic embeddings
- Support for JPEG, PNG, WebP, HEIC, GIF, BMP, TIFF formats
- SQLite database with FTS5 full-text search
- Local ML models (BLIP, CLIP, Tesseract OCR)
- Hybrid search combining semantic similarity and text matching
- Visual similarity search using perceptual hashing
- Incremental indexing with change detection
- Command-line interface for testing
- Comprehensive documentation (README, ARCHITECTURE, CONTRIBUTING)
- Configuration examples for macOS, Windows, Linux
- Privacy warning about API mode vs local mode

### Security
- Added privacy notice warning about API mode exposing images to cloud services
- Recommended local mode as default for maximum privacy

[Unreleased]: https://github.com/edujbarrios/local-image-search-mcp/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/edujbarrios/local-image-search-mcp/releases/tag/v0.1.0
