# services/text_processor.py
# Text Processing Service for Breaking Down Content into Slides
# Features: Content analysis, intelligent slide splitting, semantic chunking

import re
import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

from torch import chunk

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)  # or logging.DEBUG if you want lots of info

@dataclass
class SlideContent:
    """Data class representing content for a single slide"""
    title: str
    content: List[str]  # List of bullet points or content blocks
    slide_type: str  # "title", "content", "section", "conclusion"
    order: int
    notes: Optional[str] = None

class TextProcessor:
    """
    Intelligent text processing service that converts bulk text into slide content
    
    Features:
    - Semantic text chunking
    - Automatic slide type detection
    - Content optimization for presentation format
    - Integration with LLM services for enhanced processing
    """
    
    def __init__(self):
        """Initialize text processor with configuration"""
        logger.info("🔧 Initializing TextProcessor service")
        
        # Configuration for text processing
        self.min_slide_content_length = 50
        self.max_slide_content_length = 800
        self.max_bullets_per_slide = 6
        self.title_keywords = [
            "introduction", "overview", "conclusion", "summary", 
            "agenda", "objectives", "goals", "recommendations"
        ]
        
        # Patterns for different content types
        self.header_patterns = [
            r'^#{1,6}\s+(.+)$',  # Markdown headers
            r'^(.+)\n[=-]{3,}$',  # Underlined headers
            r'^(\d+\.\s+.+)$',   # Numbered sections
            r'^([A-Z][^.!?]*[:.])$'  # All caps or sentence ending with colon
        ]
        
        self.bullet_patterns = [
            r'^\s*[-*+]\s+(.+)$',  # Markdown bullets
            r'^\s*\d+\.\s+(.+)$',  # Numbered lists
            r'^\s*[•·]\s+(.+)$',   # Unicode bullets
            r'^\s*→\s+(.+)$'       # Arrow bullets
        ]
        
        logger.debug(f"📝 Configured processing patterns and limits")
    
    async def process_text_to_slides(
        self,
        text_content: str,
        guidance: Optional[str] = None,
        llm_client=None
    ) -> List[SlideContent]:
        """
        Main method to process text content into slide format
        
        Args:
            text_content: Raw text input from user
            guidance: Optional guidance for processing style
            llm_client: Optional LLM client for enhanced processing
            
        Returns:
            List of SlideContent objects ready for presentation generation
        """
        logger.info("🔄 Starting text-to-slides processing")
        logger.debug(f"Input length: {len(text_content)} characters")
        logger.debug(f"Guidance: {guidance}")
        
        try:
            # Step 1: Clean and normalize text
            cleaned_text = await self._clean_text(text_content)
            logger.debug(f"✨ Text cleaned: {len(cleaned_text)} characters")
            
            # Step 2: Detect structure and chunk text
            chunks = await self._chunk_text_by_structure(cleaned_text)
            logger.debug(f"📊 Text chunked into {len(chunks)} sections")
            for chunk in chunks:
                logger.info(f"CHUNK: Title='{chunk['title']}', Content={chunk['content']}")

            # Step 3: Use LLM for intelligent processing if available
            if llm_client:
                logger.info("🤖 Using LLM for enhanced content processing")
                enhanced_chunks = await self._enhance_with_llm(chunks, guidance, llm_client)
                chunks = enhanced_chunks or chunks
            
            # Step 4: Convert chunks to slide content
            slides = await self._chunks_to_slides(chunks, guidance)
            logger.info(f"✅ Generated {len(slides)} slides from text content")
            
            # Step 5: Optimize slide content
            optimized_slides = await self._optimize_slides(slides)
            
            return optimized_slides
            
        except Exception as e:
            logger.error(f"❌ Error in text processing: {str(e)}", exc_info=True)
            # Return basic fallback processing
            return await self._fallback_processing(text_content)
    
    async def _clean_text(self, text: str) -> str:
        """Clean and normalize input text"""
        logger.debug("🧹 Cleaning text content")
        
        # Remove excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'\s{2,}', ' ', text)
        
        # Fix common formatting issues
        text = re.sub(r'([.!?])([A-Z])', r'\1 \2', text)  # Add space after punctuation
        text = re.sub(r'([a-z])([A-Z])', r'\1. \2', text)  # Add period between sentences
        
        # Normalize quotes and dashes
        text = text.replace('"', '"').replace('"', '"')
        text = text.replace('–', '-').replace('—', '-')
        
        return text.strip()
    
    async def _chunk_text_by_structure(self, text: str) -> List[Dict[str, Any]]:
        logger.debug("📐 Analyzing text structure for chunking")
        lines = text.split('\n')
        chunks = []
        current_chunk = {"title": "", "content": [], "type": "content"}

        for line in lines:
            line = line.strip()
            if not line:
                continue

            if await self._is_header_line(line):
                if current_chunk["content"] or current_chunk["title"]:
                    chunks.append(current_chunk.copy())
                current_chunk = {
                    "title": line.strip('#- ='),
                    "content": [],
                    "type": await self._determine_content_type(line),
                }
            elif await self._is_bullet_point(line):
                bullet_text = await self._extract_bullet_text(line)
                current_chunk["content"].append(bullet_text)
            else:
                # **Instead of just appending the whole para, break it up**
                # Split large paragraphs into sentences and create a new chunk every ~5 sentences.
                sentences = await self._split_into_sentences(line)
                for i in range(0, len(sentences), 5):
                    if not sentences[i:i+5]:
                        continue
                    chunk_title = sentences[i][:50] + "..." if len(sentences[i]) > 50 else sentences[i]
                    chunks.append({
                        "title": chunk_title,
                        "content": sentences[i:i+5],
                        "type": "content"
                    })

        if current_chunk["content"] or current_chunk["title"]:
            chunks.append(current_chunk)

        logger.debug(f"📋 Created {len(chunks)} text chunks")
        return chunks

    
    async def _is_header_line(self, line: str) -> bool:
        """Check if a line represents a header"""
        for pattern in self.header_patterns:
            if re.match(pattern, line, re.MULTILINE):
                return True
        
        # Additional heuristics
        if (len(line) < 100 and 
            line.isupper() and 
            not line.endswith('.') and 
            len(line.split()) <= 8):
            return True
        
        return False
    
    async def _is_bullet_point(self, line: str) -> bool:
        """Check if a line represents a bullet point"""
        for pattern in self.bullet_patterns:
            if re.match(pattern, line):
                return True
        return False
    
    async def _extract_bullet_text(self, line: str) -> str:
        """Extract clean text from bullet point line"""
        for pattern in self.bullet_patterns:
            match = re.match(pattern, line)
            if match:
                return match.group(1).strip()
        return line.strip()
    
    async def _determine_content_type(self, header: str) -> str:
        """Determine the type of content based on header"""
        header_lower = header.lower()
        
        if any(keyword in header_lower for keyword in ["introduction", "intro", "overview", "agenda"]):
            return "intro"
        elif any(keyword in header_lower for keyword in ["conclusion", "summary", "wrap", "next steps"]):
            return "conclusion"
        elif any(keyword in header_lower for keyword in ["section", "chapter", "part"]):
            return "section"
        else:
            return "content"
    
    async def _split_into_sentences(self, text: str) -> List[str]:
        """Split long text into sentences"""
        # Simple sentence splitting
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    async def _enhance_with_llm(
        self,
        chunks: List[Dict[str, Any]],
        guidance: Optional[str],
        llm_client
    ) -> List[Dict[str, Any]]:
        """Use LLM to enhance content processing"""
        logger.info("🤖 Enhancing content with LLM processing")
        
        try:
            # Create prompt for LLM
            prompt = await self._create_llm_prompt(chunks, guidance)
            logger.info(f"LLM PROMPT SENT:\n{prompt}")
            # Get LLM response
            response = await llm_client.process_text(prompt)
            
            # Parse LLM response into enhanced chunks
            enhanced_chunks = await self._parse_llm_response(response.content)
            
            logger.debug(f"🔄 LLM enhanced {len(chunks)} chunks to {len(enhanced_chunks)} slides")
            return enhanced_chunks
            
        except Exception as e:
            logger.warning(f"⚠️ LLM enhancement failed, using fallback: {str(e)}")
            return None
    
    async def _create_llm_prompt(self, chunks: List[Dict[str, Any]], guidance: Optional[str]) -> str:
        content_summary = "\n\n".join([
            f"Section: {chunk['title']}\n"
            + "\n".join("- " + item for item in chunk['content'])
            for chunk in chunks if chunk['content']  # <-- Only use chunks with real content!
        ])
        guidance_text = f"\nPresentation style guidance: {guidance}" if guidance else ""
        prompt = f"""
        You are an expert presentation designer. The following are sections and bullet content for a PowerPoint:

        Content details:
        {content_summary}

        {guidance_text}

        Instructions:
        1. For each section, create a slide with the exact title and ALL associated bullet points/content included below it.
        2. No slide should have only a title—every slide must have at least 2 bullet points based on the content provided.
        3. If any section is lengthy, split into multiple slides as needed to cover all material.
        4. Always output slides as a JSON array of objects.
        """
        return prompt

    
    async def _parse_llm_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM response into structured chunks"""
        try:
            # This would parse the actual LLM JSON response
            # For now, return basic structure
            import json
            
            # Try to extract JSON from response
            json_start = response.find('[')
            json_end = response.rfind(']') + 1
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end]
                parsed_data = json.loads(json_str)
                return parsed_data
            
        except Exception as e:
            logger.warning(f"Failed to parse LLM response: {str(e)}")
        
        return None
    
    async def _chunks_to_slides(
        self,
        chunks: List[Dict[str, Any]],
        guidance: Optional[str]
    ) -> List[SlideContent]:
        """Convert text chunks into SlideContent objects"""
        logger.debug("🔄 Converting chunks to slide content")
        
        slides = []
        
        # Add title slide if needed
        if guidance and not any(chunk.get("type") == "intro" for chunk in chunks):
            title_slide = SlideContent(
                title=self._generate_presentation_title(guidance),
                content=[guidance] if guidance else ["Presentation Overview"],
                slide_type="title",
                order=0
            )
            slides.append(title_slide)
        
        # Process each chunk
        for i, chunk in enumerate(chunks):
            slide_order = len(slides)
            
            # Determine slide type
            slide_type = chunk.get("type", "content")
            
            # Create slide content
            slide = SlideContent(
                title=chunk.get("title", f"Slide {slide_order + 1}"),
                content=chunk.get("content", [])[:self.max_bullets_per_slide],
                slide_type=slide_type,
                order=slide_order,
                notes=f"Generated from chunk {i+1}"
            )
            
            slides.append(slide)
        
        # Add conclusion slide if needed
        if not any(slide.slide_type == "conclusion" for slide in slides):
            conclusion_slide = SlideContent(
                title="Conclusion",
                content=["Thank you for your attention", "Questions and Discussion"],
                slide_type="conclusion",
                order=len(slides)
            )
            slides.append(conclusion_slide)
        
        logger.info(f"📊 Created {len(slides)} slides with proper structure")
        return slides
    
    def _generate_presentation_title(self, guidance: str) -> str:
        """Generate a presentation title based on guidance"""
        if not guidance:
            return "Presentation"
        
        # Extract key themes from guidance
        if "investor" in guidance.lower():
            return "Investment Opportunity"
        elif "training" in guidance.lower():
            return "Training Presentation"
        elif "sales" in guidance.lower():
            return "Sales Presentation"
        elif "research" in guidance.lower():
            return "Research Summary"
        else:
            return "Presentation Overview"
    
    async def _optimize_slides(self, slides: List[SlideContent]) -> List[SlideContent]:
        """Optimize slide content for better presentation"""
        logger.debug("⚡ Optimizing slide content")
        
        optimized_slides = []
        
        for slide in slides:
            # Optimize content length
            optimized_content = []
            for item in slide.content:
                if len(item) > 150:  # Too long for bullet point
                    # Split long content
                    sentences = item.split('. ')
                    optimized_content.extend(sentences[:2])  # Take first 2 sentences
                else:
                    optimized_content.append(item)
            
            # Limit bullets per slide
            if len(optimized_content) > self.max_bullets_per_slide:
                optimized_content = optimized_content[:self.max_bullets_per_slide]
            
            # Create optimized slide
            optimized_slide = SlideContent(
                title=slide.title,
                content=optimized_content,
                slide_type=slide.slide_type,
                order=slide.order,
                notes=slide.notes
            )
            
            optimized_slides.append(optimized_slide)
        
        logger.debug(f"✨ Optimized {len(slides)} slides")
        return optimized_slides
    
    async def _fallback_processing(self, text_content: str) -> List[SlideContent]:
        """Fallback processing when advanced methods fail"""
        logger.info("🔄 Using fallback text processing method")
        
        # Simple paragraph-based splitting
        paragraphs = text_content.split('\n\n')
        slides = []
        
        # Title slide
        title_slide = SlideContent(
            title="Presentation Overview",
            content=["Generated from provided content"],
            slide_type="title",
            order=0
        )
        slides.append(title_slide)
        
        # Content slides
        for i, paragraph in enumerate(paragraphs[:10]):  # Limit to 10 slides
            if paragraph.strip():
                sentences = paragraph.split('. ')[:4]  # Max 4 sentences per slide
                
                slide = SlideContent(
                    title=f"Key Point {i+1}",
                    content=[s.strip() + ('.' if not s.endswith('.') else '') for s in sentences if s.strip()],
                    slide_type="content",
                    order=len(slides)
                )
                slides.append(slide)
        
        logger.info(f"📊 Fallback processing created {len(slides)} slides")
        return slides