"""
Image analyzer for extracting text, captions, tags, and embeddings.
"""

import logging
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any
import hashlib
import io

from PIL import Image
import imagehash
import numpy as np

logger = logging.getLogger(__name__)


class AnalysisMode(Enum):
    """Mode for image analysis."""
    LOCAL = "local"  # Use local models only
    API = "api"      # Use API services (e.g., OpenAI)
    HYBRID = "hybrid"  # Use local for some, API for others


class ImageAnalyzer:
    """Analyzes images to extract content and generate embeddings."""
    
    def __init__(
        self,
        mode: AnalysisMode = AnalysisMode.LOCAL,
        ocr_enabled: bool = True,
        captioning_enabled: bool = True,
        embedding_enabled: bool = True
    ):
        """
        Initialize the image analyzer.
        
        Args:
            mode: Analysis mode (local, api, or hybrid)
            ocr_enabled: Whether to perform OCR
            captioning_enabled: Whether to generate captions
            embedding_enabled: Whether to generate embeddings
        """
        self.mode = mode
        self.ocr_enabled = ocr_enabled
        self.captioning_enabled = captioning_enabled
        self.embedding_enabled = embedding_enabled
        
        # Lazy-loaded models
        self._ocr_reader = None
        self._caption_model = None
        self._caption_processor = None
        self._embedding_model = None
        
        logger.info(f"ImageAnalyzer initialized in {mode.value} mode")
    
    def compute_file_hash(self, file_path: Path) -> str:
        """Compute SHA256 hash of file for change detection."""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    
    def compute_perceptual_hash(self, image: Image.Image) -> str:
        """Compute perceptual hash for near-duplicate detection."""
        try:
            return str(imagehash.phash(image))
        except Exception as e:
            logger.warning(f"Failed to compute perceptual hash: {e}")
            return ""
    
    def extract_exif(self, image: Image.Image) -> Dict[str, Any]:
        """Extract EXIF metadata from image."""
        exif_data = {}
        try:
            exif = image.getexif()
            if exif:
                from PIL.ExifTags import TAGS
                for tag_id, value in exif.items():
                    tag = TAGS.get(tag_id, tag_id)
                    exif_data[tag] = value
        except Exception as e:
            logger.warning(f"Failed to extract EXIF: {e}")
        return exif_data
    
    def extract_ocr_text(self, image: Image.Image) -> tuple[Optional[str], Optional[float]]:
        """
        Extract text from image using OCR.
        
        Returns:
            Tuple of (text, confidence)
        """
        if not self.ocr_enabled:
            return None, None
        
        try:
            import pytesseract
            
            # Convert to RGB if necessary
            if image.mode not in ('RGB', 'L'):
                image = image.convert('RGB')
            
            # Perform OCR
            data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
            
            # Extract text and confidence
            texts = []
            confidences = []
            for i, text in enumerate(data['text']):
                if text.strip():
                    texts.append(text)
                    conf = data['conf'][i]
                    if conf != -1:
                        confidences.append(float(conf))
            
            if texts:
                full_text = ' '.join(texts)
                avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
                return full_text, avg_confidence / 100.0  # Normalize to 0-1
            
        except ImportError:
            logger.warning("pytesseract not available, skipping OCR")
        except Exception as e:
            logger.error(f"OCR failed: {e}")
        
        return None, None
    
    def generate_caption(self, image: Image.Image) -> tuple[Optional[str], Optional[float], Optional[str]]:
        """
        Generate a descriptive caption for the image.
        
        Returns:
            Tuple of (caption, confidence, model_name)
        """
        if not self.captioning_enabled:
            return None, None, None
        
        try:
            if self.mode in (AnalysisMode.LOCAL, AnalysisMode.HYBRID):
                return self._generate_caption_local(image)
            elif self.mode == AnalysisMode.API:
                return self._generate_caption_api(image)
        except Exception as e:
            logger.error(f"Caption generation failed: {e}")
        
        return None, None, None
    
    def _generate_caption_local(self, image: Image.Image) -> tuple[Optional[str], Optional[float], Optional[str]]:
        """Generate caption using local BLIP model."""
        try:
            from transformers import BlipProcessor, BlipForConditionalGeneration
            
            # Lazy load model
            if self._caption_model is None:
                logger.info("Loading BLIP captioning model...")
                self._caption_processor = BlipProcessor.from_pretrained(
                    "Salesforce/blip-image-captioning-base"
                )
                self._caption_model = BlipForConditionalGeneration.from_pretrained(
                    "Salesforce/blip-image-captioning-base"
                )
            
            # Convert to RGB
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Generate caption
            inputs = self._caption_processor(image, return_tensors="pt")
            outputs = self._caption_model.generate(**inputs, max_length=50)
            caption = self._caption_processor.decode(outputs[0], skip_special_tokens=True)
            
            return caption, 0.85, "blip-base"
            
        except ImportError:
            logger.warning("transformers not available, skipping caption generation")
        except Exception as e:
            logger.error(f"Local caption generation failed: {e}")
        
        return None, None, None
    
    def _generate_caption_api(self, image: Image.Image) -> tuple[Optional[str], Optional[float], Optional[str]]:
        """Generate caption using API (e.g., OpenAI Vision)."""
        # Placeholder for API-based captioning
        logger.warning("API captioning not yet implemented")
        return None, None, None
    
    def extract_tags(self, image: Image.Image, caption: Optional[str] = None) -> List[str]:
        """
        Extract tags/labels from the image.
        
        Args:
            image: PIL Image
            caption: Optional caption to extract keywords from
            
        Returns:
            List of tags
        """
        tags = []
        
        # Extract simple tags from caption
        if caption:
            # Simple keyword extraction
            words = caption.lower().split()
            # Filter for nouns and meaningful words (very basic)
            keywords = [
                w for w in words 
                if len(w) > 3 and w not in {'with', 'that', 'this', 'from', 'have', 'been'}
            ]
            tags.extend(keywords[:5])  # Limit to top 5
        
        # Could add CLIP-based zero-shot classification here
        # For now, return caption-based tags
        return tags
    
    def generate_embedding(self, image: Image.Image, text: Optional[str] = None) -> tuple[Optional[np.ndarray], Optional[str], int]:
        """
        Generate embedding vector for semantic search.
        
        Args:
            image: PIL Image
            text: Optional text to include in embedding (caption + OCR)
            
        Returns:
            Tuple of (embedding, model_name, dimension)
        """
        if not self.embedding_enabled:
            return None, None, 0
        
        try:
            if self.mode in (AnalysisMode.LOCAL, AnalysisMode.HYBRID):
                return self._generate_embedding_local(image, text)
            elif self.mode == AnalysisMode.API:
                return self._generate_embedding_api(image, text)
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
        
        return None, None, 0
    
    def _generate_embedding_local(self, image: Image.Image, text: Optional[str] = None) -> tuple[Optional[np.ndarray], Optional[str], int]:
        """Generate embedding using local CLIP model."""
        try:
            from sentence_transformers import SentenceTransformer
            
            # Lazy load model
            if self._embedding_model is None:
                logger.info("Loading CLIP embedding model...")
                self._embedding_model = SentenceTransformer('clip-ViT-B-32')
            
            # Convert to RGB
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Generate image embedding
            embedding = self._embedding_model.encode(image)
            
            # If we have text, we could blend image and text embeddings
            # For simplicity, using image embedding only
            
            return embedding, "clip-ViT-B-32", len(embedding)
            
        except ImportError:
            logger.warning("sentence-transformers not available, skipping embedding generation")
        except Exception as e:
            logger.error(f"Local embedding generation failed: {e}")
        
        return None, None, 0
    
    def _generate_embedding_api(self, image: Image.Image, text: Optional[str] = None) -> tuple[Optional[np.ndarray], Optional[str], int]:
        """Generate embedding using API."""
        # Placeholder for API-based embeddings
        logger.warning("API embedding not yet implemented")
        return None, None, 0
    
    def analyze_image(self, file_path: Path) -> Dict[str, Any]:
        """
        Perform complete analysis of an image.
        
        Args:
            file_path: Path to image file
            
        Returns:
            Dictionary containing all analysis results
        """
        result = {
            'success': False,
            'error': None,
            'file_hash': None,
            'perceptual_hash': None,
            'width': 0,
            'height': 0,
            'mime_type': None,
            'exif': {},
            'ocr_text': None,
            'ocr_confidence': None,
            'caption': None,
            'caption_confidence': None,
            'caption_model': None,
            'tags': [],
            'embedding': None,
            'embedding_model': None,
            'embedding_dimension': 0,
        }
        
        try:
            # Compute file hash
            result['file_hash'] = self.compute_file_hash(file_path)
            
            # Open image
            with Image.open(file_path) as img:
                # Basic metadata
                result['width'] = img.width
                result['height'] = img.height
                result['mime_type'] = Image.MIME.get(img.format, f"image/{img.format.lower()}")
                
                # Compute perceptual hash
                result['perceptual_hash'] = self.compute_perceptual_hash(img)
                
                # Extract EXIF
                result['exif'] = self.extract_exif(img)
                
                # Copy image to avoid issues with animated formats
                img_copy = img.copy()
                if img_copy.mode == 'P':
                    img_copy = img_copy.convert('RGB')
            
            # OCR
            ocr_text, ocr_conf = self.extract_ocr_text(img_copy)
            result['ocr_text'] = ocr_text
            result['ocr_confidence'] = ocr_conf
            
            # Caption
            caption, cap_conf, cap_model = self.generate_caption(img_copy)
            result['caption'] = caption
            result['caption_confidence'] = cap_conf
            result['caption_model'] = cap_model
            
            # Tags
            result['tags'] = self.extract_tags(img_copy, caption)
            
            # Embedding
            # Combine caption and OCR text for richer embedding
            combined_text = ' '.join(filter(None, [caption, ocr_text]))
            embedding, emb_model, emb_dim = self.generate_embedding(img_copy, combined_text)
            result['embedding'] = embedding
            result['embedding_model'] = emb_model
            result['embedding_dimension'] = emb_dim
            
            result['success'] = True
            
        except Exception as e:
            logger.error(f"Failed to analyze image {file_path}: {e}")
            result['error'] = str(e)
        
        return result
