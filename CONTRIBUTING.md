# Contributing to Local Image Search MCP

Thank you for your interest in contributing to Local Image Search MCP! This document provides guidelines and instructions for contributing.

## Development Setup

1. **Fork and clone the repository:**
   ```bash
   git clone https://github.com/edujbarrios/local-image-search-mcp.git
   cd local-image-search-mcp
   ```

2. **Create a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: .\venv\Scripts\activate
   ```

3. **Install dependencies (including dev dependencies):**
   ```bash
   pip install -r requirements.txt
   pip install pytest pytest-asyncio black ruff mypy
   ```

4. **Install Tesseract OCR** (see main README)

## Code Style

We follow these conventions:

- **Python version**: 3.10+
- **Formatter**: Black with 100-character line length
- **Linter**: Ruff
- **Type hints**: Required for all functions
- **Docstrings**: Google-style docstrings for all public functions/classes

### Running formatters and linters:

```bash
# Format code
black .

# Lint code
ruff check .

# Type check
mypy image_indexer/ image_mcp_server/
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=image_indexer --cov=image_mcp_server
```

## Pull Request Process

1. **Create a feature branch:**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes:**
   - Write clear, concise commit messages
   - Add tests for new functionality
   - Update documentation as needed

3. **Ensure code quality:**
   ```bash
   black .
   ruff check .
   pytest
   ```

4. **Push and create PR:**
   ```bash
   git push origin feature/your-feature-name
   ```
   Then create a pull request on GitHub with a clear description.

## Areas for Contribution

### High Priority
- [ ] Tests for indexer and storage modules
- [ ] API mode implementation (OpenAI Vision)
- [ ] Performance optimizations for large image collections
- [ ] Better error messages and user feedback

### Medium Priority
- [ ] Support for video frame extraction
- [ ] PDF page rasterization
- [ ] Web UI for browsing indexed images
- [ ] Advanced metadata filters (date ranges, GPS, camera models)

### Documentation
- [ ] More example queries
- [ ] Troubleshooting guides
- [ ] Architecture deep-dive
- [ ] Tutorial videos

## Reporting Issues

When reporting issues, please include:

1. **Environment information:**
   - OS and version
   - Python version
   - Local Image Search MCP version

2. **Steps to reproduce**

3. **Expected vs actual behavior**

4. **Relevant logs** (check Claude Desktop logs or run CLI with verbose logging)

## Code of Conduct

- Be respectful and inclusive
- Focus on constructive feedback
- Help others learn and grow

## Questions?

Feel free to:
- Open a [GitHub Discussion](https://github.com/edujbarrios/local-image-search-mcp/discussions)
- Ask in pull request comments
- Open an issue with the "question" label

Thank you for making Local Image Search MCP better! 🎉
