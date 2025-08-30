# services/powerpoint_generator.py
# PowerPoint Generation Service using python-pptx
# Features: Template-based generation, style preservation, layout management

import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import tempfile
import shutil

# PowerPoint manipulation libraries
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

from services.text_processor import SlideContent

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)  # or logging.DEBUG if you want lots of info

class PowerPointGenerator:
    """
    PowerPoint presentation generation service
    
    Features:
    - Template-based presentation generation
    - Style and theme preservation from templates
    - Intelligent layout selection
    - Image and asset reuse from templates
    - Professional formatting and typography
    """
    
    def __init__(self):
        """Initialize PowerPoint generator with configuration"""
        logger.info("🔧 Initializing PowerPointGenerator service")
        
        # Configuration for presentation generation
        self.default_font_size = 18
        self.title_font_size = 32
        self.bullet_indent = Inches(0.5)
        self.line_spacing = 1.2
        
        # Default colors (fallback if template analysis fails)
        self.default_colors = {
            'primary': RGBColor(45, 123, 187),      # Professional blue
            'secondary': RGBColor(64, 64, 64),      # Dark gray
            'accent': RGBColor(230, 126, 34),       # Orange accent
            'text': RGBColor(33, 33, 33),           # Near black
            'background': RGBColor(255, 255, 255)   # White
        }
        
        # Slide type to layout mapping preferences
        self.layout_preferences = {
            'title': [0, 5],           # Title slide layouts
            'intro': [1, 2],           # Title and content layouts  
            'content': [1, 2, 3, 4],   # Content layouts
            'section': [5, 6],         # Section header layouts
            'conclusion': [1, 2]        # Conclusion layouts
        }
        
        logger.debug("✅ PowerPoint generator configured")
    
    async def generate_presentation(
        self,
        slide_content: List[SlideContent],
        template_analysis: Dict[str, Any],
        template_path: Optional[Path],
        output_path: Path
    ) -> Path:
        """
        Generate PowerPoint presentation from slide content and template
        
        Args:
            slide_content: List of SlideContent objects
            template_analysis: Analysis results from template
            template_path: Path to template file
            output_path: Path for output presentation
            
        Returns:
            Path to generated presentation
        """
        logger.info(f"🎨 Generating PowerPoint presentation")
        logger.debug(f"📊 Processing {len(slide_content)} slides")
        logger.debug(f"📁 Template: {template_path}")
        logger.debug(f"💾 Output: {output_path}")
        
        try:
            # Load template presentation
            if template_path:
                prs = Presentation(str(template_path))
                logger.debug(f"📂 Template loaded: {len(prs.slide_layouts)} layouts available")
            else:
                prs = Presentation()  # Start from a blank presentation if no template.
                logger.debug("📂 No template provided, using blank presentation")
            
            # Clear existing slides (keep layouts and master)
            slide_count = len(prs.slides)
            for i in range(slide_count - 1, -1, -1):
                r_id = prs.slides._sldIdLst[i].rId
                prs.part.drop_rel(r_id)
                del prs.slides._sldIdLst[i]
            
            logger.debug("🧹 Cleared existing template slides")
            
            # Generate slides from content
            for slide_data in slide_content:
                await self._create_slide(prs, slide_data, template_analysis)
            
            # Apply template-specific enhancements
            await self._apply_template_enhancements(prs, template_analysis)
            
            # Save presentation
            prs.save(str(output_path))
            logger.info(f"✅ Presentation saved successfully: {output_path}")
            
            return output_path
            
        except Exception as e:
            logger.error(f"❌ Error generating presentation: {str(e)}", exc_info=True)
            raise
    
    async def _create_slide(
        self,
        prs: Presentation,
        slide_data: SlideContent,
        template_analysis: Dict[str, Any]
    ):
        """Create a single slide from slide content"""
        logger.debug(f"🔄 Creating slide: {slide_data.title} (type: {slide_data.slide_type})")
        
        try:
            # Select appropriate layout
            layout_idx = await self._select_layout(prs, slide_data.slide_type, template_analysis)
            layout = prs.slide_layouts[layout_idx]
            
            # Add slide with selected layout
            slide = prs.slides.add_slide(layout)
            
            # Set slide title
            if hasattr(slide, 'shapes') and slide.shapes.title:
                slide.shapes.title.text = slide_data.title
                await self._format_title(slide.shapes.title, template_analysis)
            
            # Add content based on slide type
            if slide_data.slide_type == "title":
                await self._format_title_slide(slide, slide_data, template_analysis)
            else:
                await self._format_content_slide(slide, slide_data, template_analysis)
            
            # Add speaker notes if available
            if slide_data.notes:
                notes_slide = slide.notes_slide
                notes_slide.notes_text_frame.text = slide_data.notes
            
            logger.debug(f"✅ Slide created: {slide_data.title}")
            
        except Exception as e:
            logger.error(f"❌ Error creating slide '{slide_data.title}': {str(e)}", exc_info=True)
            # Continue with next slide rather than failing completely
    
    async def _select_layout(
        self,
        prs: Presentation,
        slide_type: str,
        template_analysis: Dict[str, Any]
    ) -> int:
        """Select the best layout for a slide type"""
        
        available_layouts = len(prs.slide_layouts)
        logger.debug(f"🎯 Selecting layout for type '{slide_type}' from {available_layouts} options")
        
        # Get preferred layouts for this slide type
        preferred_layouts = self.layout_preferences.get(slide_type, [1])  # Default to layout 1
        
        # Find first available preferred layout
        for layout_idx in preferred_layouts:
            if layout_idx < available_layouts:
                logger.debug(f"📐 Selected layout {layout_idx} for {slide_type}")
                return layout_idx
        
        # Fallback to available layouts
        if slide_type == "title" and available_layouts > 0:
            return 0  # First layout is usually title
        elif available_layouts > 1:
            return 1  # Second layout is usually title + content
        else:
            return 0  # Use whatever is available
    
    async def _format_title_slide(
        self,
        slide,
        slide_data: SlideContent,
        template_analysis: Dict[str, Any]
    ):
        """Format a title slide with special styling"""
        logger.debug(f"🎨 Formatting title slide: {slide_data.title}")
        
        try:
            # Set subtitle if placeholder exists
            if hasattr(slide, 'placeholders') and len(slide.placeholders) > 1:
                subtitle_placeholder = slide.placeholders[1]
                if slide_data.content:
                    subtitle_placeholder.text = " | ".join(slide_data.content)
                else:
                    subtitle_placeholder.text = "Generated Presentation"
                
                # Format subtitle
                if subtitle_placeholder.text_frame:
                    await self._apply_text_formatting(
                        subtitle_placeholder.text_frame,
                        font_size=20,
                        template_analysis=template_analysis
                    )
            
        except Exception as e:
            logger.warning(f"⚠️ Title slide formatting issue: {str(e)}")
    
    async def _format_content_slide(
        self,
        slide,
        slide_data: SlideContent,
        template_analysis: Dict[str, Any]
    ):
        """Format a content slide with bullet points"""
        logger.debug(f"📝 Formatting content slide: {slide_data.title}")
        
        try:
            # Find content placeholder
            content_placeholder = None
            for placeholder in slide.placeholders:
                if placeholder.placeholder_format.type == 7:  # Content placeholder
                    content_placeholder = placeholder
                    break
            
            # If no content placeholder, use the second placeholder
            if not content_placeholder and len(slide.placeholders) > 1:
                content_placeholder = slide.placeholders[1]
            
            if content_placeholder and slide_data.content:
                # Clear existing content
                content_placeholder.text = ""
                
                # Add bullet points
                text_frame = content_placeholder.text_frame
                text_frame.clear()  # Clear any existing paragraphs
                
                for i, bullet_text in enumerate(slide_data.content):
                    if i == 0:
                        # Use first paragraph
                        p = text_frame.paragraphs[0]
                    else:
                        # Add new paragraph
                        p = text_frame.add_paragraph()
                    
                    p.text = bullet_text
                    p.level = 0  # Top-level bullet
                    
                    # Format bullet point
                    await self._format_bullet_point(p, template_analysis)
                
                # Apply overall text frame formatting
                await self._apply_text_formatting(text_frame, template_analysis=template_analysis)
            
        except Exception as e:
            logger.warning(f"⚠️ Content slide formatting issue: {str(e)}")
    
    async def _format_title(self, title_shape, template_analysis: Dict[str, Any]):
        """Format slide title with template styling"""
        if not title_shape or not title_shape.text_frame:
            return
        
        try:
            text_frame = title_shape.text_frame
            
            # Apply title-specific formatting
            for paragraph in text_frame.paragraphs:
                if paragraph.runs:
                    for run in paragraph.runs:
                        font = run.font
                        font.size = Pt(self.title_font_size)
                        font.bold = True
                        
                        # Apply theme colors if available
                        theme_colors = template_analysis.get('theme_colors', {})
                        if 'primary' in theme_colors:
                            font.color.rgb = RGBColor(*theme_colors['primary'])
                        else:
                            font.color.rgb = self.default_colors['primary']
            
        except Exception as e:
            logger.warning(f"⚠️ Title formatting issue: {str(e)}")
    
    async def _format_bullet_point(self, paragraph, template_analysis: Dict[str, Any]):
        """Format individual bullet point"""
        try:
            # Set bullet point properties
            paragraph.space_after = Pt(6)
            
            # Format text runs
            if paragraph.runs:
                for run in paragraph.runs:
                    font = run.font
                    font.size = Pt(self.default_font_size)
                    
                    # Apply theme colors
                    theme_colors = template_analysis.get('theme_colors', {})
                    if 'text' in theme_colors:
                        font.color.rgb = RGBColor(*theme_colors['text'])
                    else:
                        font.color.rgb = self.default_colors['text']
        
        except Exception as e:
            logger.warning(f"⚠️ Bullet formatting issue: {str(e)}")
    
    async def _apply_text_formatting(
        self,
        text_frame,
        font_size: Optional[int] = None,
        template_analysis: Optional[Dict[str, Any]] = None
    ):
        """Apply consistent text formatting"""
        if not text_frame:
            return
        
        try:
            # Set text frame properties
            text_frame.margin_left = Inches(0.1)
            text_frame.margin_top = Inches(0.1)
            text_frame.word_wrap = True
            
            # Apply paragraph formatting
            for paragraph in text_frame.paragraphs:
                paragraph.space_after = Pt(12)
                paragraph.line_spacing = self.line_spacing
                
        except Exception as e:
            logger.warning(f"⚠️ Text formatting issue: {str(e)}")
    
    async def _apply_template_enhancements(
        self,
        prs: Presentation,
        template_analysis: Dict[str, Any]
    ):
        """Apply template-specific enhancements to the presentation"""
        logger.debug("🎨 Applying template enhancements")
        
        try:
            # Apply theme colors if available
            theme_colors = template_analysis.get('theme_colors', {})
            if theme_colors:
                logger.debug(f"🌈 Applying {len(theme_colors)} theme colors")
            
            # Apply fonts if available
            theme_fonts = template_analysis.get('theme_fonts', {})
            if theme_fonts:
                logger.debug(f"🔤 Template fonts available: {list(theme_fonts.keys())}")
            
            # Reuse template images if available
            template_images = template_analysis.get('images', [])
            if template_images:
                logger.debug(f"🖼️ Template has {len(template_images)} reusable images")
                # Could implement image reuse logic here
            
        except Exception as e:
            logger.warning(f"⚠️ Template enhancement issue: {str(e)}")
    
    async def validate_template(self, template_path: Path) -> Dict[str, Any]:
        """Validate that template file is usable"""
        logger.debug(f"✅ Validating template: {template_path}")
        
        try:
            if template_path:
                prs = Presentation(str(template_path))
            
                validation_result = {
                    'valid': True,
                    'layouts_count': len(prs.slide_layouts),
                    'slides_count': len(prs.slides),
                    'has_master': hasattr(prs, 'slide_masters'),
                    'error': None
                }
            
                logger.debug(f"📊 Template validation: {validation_result}")
                return validation_result
            else:
                return {
                    'valid': True,
                    'layouts_count': 9,     # default blank pptx layouts count (can be changed)
                    'slides_count': 0,
                    'has_master': True,
                    'error': None
                }
            
        except Exception as e:
            logger.error(f"❌ Template validation failed: {str(e)}")
            return {
                'valid': False,
                'error': str(e),
                'layouts_count': 0,
                'slides_count': 0,
                'has_master': False
            }