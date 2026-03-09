"""
Test script to verify Local Image Search MCP installation and functionality.
"""

import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

def test_imports():
    """Test that all required packages can be imported."""
    print("Testing imports...")
    
    issues = []
    
    # Core dependencies
    try:
        import PIL
        print("✓ Pillow (PIL)")
    except ImportError as e:
        issues.append(f"✗ Pillow: {e}")
    
    try:
        import pytesseract
        print("✓ pytesseract")
        # Test if Tesseract is installed
        try:
            version = pytesseract.get_tesseract_version()
            print(f"  Tesseract version: {version}")
        except Exception as e:
            issues.append(f"✗ Tesseract not found: {e}")
    except ImportError as e:
        issues.append(f"✗ pytesseract: {e}")
    
    try:
        import imagehash
        print("✓ imagehash")
    except ImportError as e:
        issues.append(f"✗ imagehash: {e}")
    
    try:
        import transformers
        print("✓ transformers")
    except ImportError as e:
        issues.append(f"✗ transformers: {e}")
    
    try:
        import torch
        print("✓ torch")
        print(f"  PyTorch version: {torch.__version__}")
    except ImportError as e:
        issues.append(f"✗ torch: {e}")
    
    try:
        import sentence_transformers
        print("✓ sentence-transformers")
    except ImportError as e:
        issues.append(f"✗ sentence-transformers: {e}")
    
    try:
        import numpy
        print("✓ numpy")
    except ImportError as e:
        issues.append(f"✗ numpy: {e}")
    
    try:
        import faiss
        print("✓ faiss")
    except ImportError as e:
        issues.append(f"✗ faiss: {e}")
    
    try:
        import aiosqlite
        print("✓ aiosqlite")
    except ImportError as e:
        issues.append(f"✗ aiosqlite: {e}")
    
    try:
        import mcp
        print("✓ mcp")
    except ImportError as e:
        issues.append(f"✗ mcp: {e}")
    
    try:
        from sklearn.metrics.pairwise import cosine_similarity
        print("✓ scikit-learn")
    except ImportError as e:
        issues.append(f"✗ scikit-learn: {e}")
    
    print()
    
    if issues:
        print("❌ Import issues found:")
        for issue in issues:
            print(f"  {issue}")
        return False
    else:
        print("✅ All imports successful!")
        return True


def test_database():
    """Test database initialization."""
    print("\nTesting database initialization...")
    
    try:
        from database_schema import initialize_database_sync
        
        test_db = "./test_image_search.db"
        initialize_database_sync(test_db)
        
        if Path(test_db).exists():
            print("✓ Database created successfully")
            # Clean up
            Path(test_db).unlink()
            print("✓ Database cleaned up")
            print("✅ Database test passed!")
            return True
        else:
            print("✗ Database file not created")
            return False
            
    except Exception as e:
        print(f"❌ Database test failed: {e}")
        return False


def test_components():
    """Test that core components can be imported and initialized."""
    print("\nTesting core components...")
    
    try:
        from image_indexer import (
            DirectoryScanner,
            ImageAnalyzer,
            ImageStorage,
            ImageIndexer,
            AnalysisMode
        )
        print("✓ image_indexer modules imported")
        
        # Test scanner
        scanner = DirectoryScanner()
        print("✓ DirectoryScanner initialized")
        
        # Test analyzer
        analyzer = ImageAnalyzer(
            mode=AnalysisMode.LOCAL,
            ocr_enabled=False,  # Don't load models yet
            captioning_enabled=False,
            embedding_enabled=False
        )
        print("✓ ImageAnalyzer initialized")
        
        print("✅ Component test passed!")
        return True
        
    except Exception as e:
        print(f"❌ Component test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_mcp_server():
    """Test that MCP server can be imported."""
    print("\nTesting MCP server...")
    
    try:
        from image_mcp_server import ImageSearchServer
        print("✓ ImageSearchServer imported")
        print("✅ MCP server test passed!")
        return True
        
    except Exception as e:
        print(f"❌ MCP server test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def check_environment():
    """Check environment variables."""
    print("\nChecking environment...")
    
    from dotenv import load_dotenv
    load_dotenv()
    
    db_path = os.getenv("DATABASE_PATH", "./image_search.db")
    print(f"✓ DATABASE_PATH: {db_path}")
    
    mode = os.getenv("IMAGE_ANALYSIS_MODE", "local")
    print(f"✓ IMAGE_ANALYSIS_MODE: {mode}")
    
    workers = os.getenv("MAX_WORKERS", "4")
    print(f"✓ MAX_WORKERS: {workers}")
    
    print("✅ Environment check passed!")
    return True


def main():
    """Run all tests."""
    print("=" * 60)
    print("Local Image Search MCP Installation Test")
    print("=" * 60)
    print()
    
    results = []
    
    # Run tests
    results.append(("Imports", test_imports()))
    results.append(("Database", test_database()))
    results.append(("Components", test_components()))
    results.append(("MCP Server", test_mcp_server()))
    results.append(("Environment", check_environment()))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {name}")
    
    all_passed = all(passed for _, passed in results)
    
    print()
    if all_passed:
        print("🎉 All tests passed! Local Image Search MCP is ready to use.")
        print()
        print("Next steps:")
        print("1. Configure Claude Desktop (see README.md)")
        print("2. Restart Claude Desktop")
        print("3. Try: python cli.py scan /path/to/test/images")
        return 0
    else:
        print("⚠️  Some tests failed. Please fix the issues above.")
        print()
        print("Common fixes:")
        print("- Install missing packages: pip install -r requirements.txt")
        print("- Install Tesseract OCR (see README.md)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
