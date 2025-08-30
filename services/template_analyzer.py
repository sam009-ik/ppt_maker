# services/template_analyzer.py
# PowerPoint Template Analysis Service
# Features: Style extraction, color theme analysis, layout detection

import asyncio
import logging
import zipfile
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from xml.etree import ElementTree as ET
import re

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)  # or logging.DEBUG if you want lots of info

class TemplateAnalyzer:
    """
    PowerPoint template analysis service
    
    Features:
    - Extract theme colors from template
    - Analyze slide layouts and their properties
    - Detect reusable images and assets
    - Extract font themes and typography
    - Identify master slide properties
    """
    
    def __init__(self):
        """Initialize template analyzer"""
        logger.info("🔧 Initializing TemplateAnalyzer service")
        
        # XML namespaces for PowerPoint files
        self.namespaces = {
            'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
            'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
            'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
        }
        
        # Color scheme mapping
        self.color_scheme_map = {
            'dk1': 'dark1',      # Dark 1 (usually black)
            'lt1': 'light1',     # Light 1 (usually white)
            'dk2': 'dark2',      # Dark 2 (dark accent)
            'lt2': 'light2',     # Light 2 (light accent)
            'accent1': 'primary',   # Primary brand color
            'accent2': 'secondary', # Secondary brand color
            'accent3': 'accent1',   # Accent color 1
            'accent4': 'accent2',   # Accent color 2
            'accent5': 'accent3',   # Accent color 3
            'accent6': 'accent4',   # Accent color 4
            'hlink': 'hyperlink',   # Hyperlink color
            'folHlink': 'followed_hyperlink'  # Followed hyperlink
        }
        
        logger.debug("✅ Template analyzer initialized")
    
    async def analyze_template(self, template_path: Path) -> Dict[str, Any]:
        """
        Analyze PowerPoint template for styles, colors, and layouts
        
        Args:
            template_path: Path to template file
            
        Returns:
            Dictionary containing analysis results
        """
        logger.info(f"🔍 Analyzing PowerPoint template: {template_path}")
        
        try:
            # Initialize analysis results
            analysis = {
                'theme_colors': {},
                'theme_fonts': {},
                'layouts': [],
                'images': [],
                'master_properties': {},
                'slide_sizes': {},
                'background_info': {},
                'error': None
            }
            
            # Load presentation for high-level analysis
            prs = Presentation(str(template_path))
            logger.debug(f"📂 Loaded template with {len(prs.slide_layouts)} layouts")
            
            # Analyze layouts
            analysis['layouts'] = await self._analyze_layouts(prs)
            
            # Analyze slide master properties
            analysis['master_properties'] = await self._analyze_slide_master(prs)
            
            # Get slide dimensions
            analysis['slide_sizes'] = {
                'width': prs.slide_width,
                'height': prs.slide_height
            }
            
            # Extract theme colors from XML
            theme_colors = await self._extract_theme_colors_xml(template_path)
            if theme_colors:
                analysis['theme_colors'] = theme_colors
            
            # Extract theme fonts
            theme_fonts = await self._extract_theme_fonts_xml(template_path)
            if theme_fonts:
                analysis['theme_fonts'] = theme_fonts
            
            # Find reusable images
            images = await self._extract_template_images(template_path)
            analysis['images'] = images
            
            # Analyze backgrounds
            analysis['background_info'] = await self._analyze_backgrounds(prs)
            
            logger.info(f"✅ Template analysis completed successfully")
            logger.debug(f"📊 Found: {len(analysis['theme_colors'])} colors, {len(analysis['layouts'])} layouts, {len(analysis['images'])} images")
            
            return analysis
            
        except Exception as e:
            logger.error(f"❌ Template analysis failed: {str(e)}", exc_info=True)
            return {
                'theme_colors': {},
                'theme_fonts': {},
                'layouts': [],
                'images': [],
                'master_properties': {},
                'slide_sizes': {},
                'background_info': {},
                'error': str(e)
            }
    
    async def _analyze_layouts(self, prs: Presentation) -> List[Dict[str, Any]]:
        """Analyze available slide layouts"""
        logger.debug("🔍 Analyzing slide layouts")
        
        layouts_info = []
        
        try:
            for i, layout in enumerate(prs.slide_layouts):
                layout_info = {
                    'index': i,
                    'name': layout.name,
                    'placeholders': [],
                    'type': 'unknown'
                }
                
                # Analyze placeholders in this layout
                for j, placeholder in enumerate(layout.placeholders):
                    try:
                        placeholder_info = {
                            'index': j,
                            'type': placeholder.placeholder_format.type,
                            'name': getattr(placeholder, 'name', f'Placeholder {j}'),
                            'position': {
                                'left': placeholder.left,
                                'top': placeholder.top,
                                'width': placeholder.width,
                                'height': placeholder.height
                            }
                        }
                        layout_info['placeholders'].append(placeholder_info)
                    except Exception as e:
                        logger.debug(f"Could not analyze placeholder {j}: {str(e)}")
                
                # Determine layout type based on name and placeholders
                layout_info['type'] = self._determine_layout_type(layout.name, layout_info['placeholders'])
                
                layouts_info.append(layout_info)
            
            logger.debug(f"📐 Analyzed {len(layouts_info)} layouts")
            return layouts_info
            
        except Exception as e:
            logger.warning(f"⚠️ Layout analysis issue: {str(e)}")
            return []
    
    def _determine_layout_type(self, layout_name: str, placeholders: List[Dict]) -> str:
        """Determine layout type from name and placeholders"""
        name_lower = layout_name.lower()
        
        if 'title' in name_lower and 'slide' in name_lower:
            return 'title'
        elif 'title' in name_lower and 'content' in name_lower:
            return 'title_content'
        elif 'section' in name_lower or 'header' in name_lower:
            return 'section'
        elif 'blank' in name_lower:
            return 'blank'
        elif 'comparison' in name_lower or 'two' in name_lower:
            return 'comparison'
        elif len(placeholders) == 1:
            return 'title_only'
        elif len(placeholders) >= 2:
            return 'title_content'
        else:
            return 'unknown'
    
    async def _analyze_slide_master(self, prs: Presentation) -> Dict[str, Any]:
        """Analyze slide master properties"""
        logger.debug("🎨 Analyzing slide master properties")
        
        master_info = {
            'masters_count': 0,
            'default_fonts': {},
            'default_colors': {},
            'background_style': 'unknown'
        }
        
        try:
            if hasattr(prs, 'slide_masters') and prs.slide_masters:
                master_info['masters_count'] = len(prs.slide_masters)
                
                # Analyze first slide master
                master = prs.slide_masters[0]
                
                # Try to get background information
                if hasattr(master, 'background'):
                    master_info['background_style'] = 'solid'  # Simplified
                
            logger.debug(f"🎭 Master analysis: {master_info['masters_count']} masters found")
            return master_info
            
        except Exception as e:
            logger.warning(f"⚠️ Slide master analysis issue: {str(e)}")
            return master_info
    
    async def _extract_theme_colors_xml(self, template_path: Path) -> Dict[str, Tuple[int, int, int]]:
        """Extract theme colors by parsing XML directly"""
        logger.debug("🌈 Extracting theme colors from XML")
        
        colors = {}
        
        try:
            # Open PowerPoint file as ZIP
            with zipfile.ZipFile(template_path, 'r') as zip_file:
                # Look for theme files
                theme_files = [f for f in zip_file.namelist() if 'theme/theme' in f and f.endswith('.xml')]
                
                if not theme_files:
                    logger.debug("No theme files found in template")
                    return {}
                
                # Parse first theme file
                theme_xml = zip_file.read(theme_files[0])
                root = ET.fromstring(theme_xml)
                
                # Find color scheme
                color_scheme = root.find('.//a:clrScheme', self.namespaces)
                
                if color_scheme is not None:
                    # Extract each color
                    for color_elem in color_scheme:
                        color_name = color_elem.tag.split('}')[-1]  # Remove namespace
                        
                        # Find RGB color value
                        rgb_elem = color_elem.find('.//a:srgbClr', self.namespaces)
                        if rgb_elem is not None:
                            rgb_val = rgb_elem.get('val')
                            if rgb_val and len(rgb_val) == 6:
                                # Convert hex to RGB tuple
                                r = int(rgb_val[0:2], 16)
                                g = int(rgb_val[2:4], 16) 
                                b = int(rgb_val[4:6], 16)
                                
                                # Map to semantic name
                                semantic_name = self.color_scheme_map.get(color_name, color_name)
                                colors[semantic_name] = (r, g, b)
                
                logger.debug(f"🎨 Extracted {len(colors)} theme colors")
                return colors
                
        except Exception as e:
            logger.warning(f"⚠️ Theme color extraction failed: {str(e)}")
            return {}
    
    async def _extract_theme_fonts_xml(self, template_path: Path) -> Dict[str, str]:
        """Extract theme fonts from XML"""
        logger.debug("🔤 Extracting theme fonts")
        
        fonts = {}
        
        try:
            with zipfile.ZipFile(template_path, 'r') as zip_file:
                theme_files = [f for f in zip_file.namelist() if 'theme/theme' in f and f.endswith('.xml')]
                
                if theme_files:
                    theme_xml = zip_file.read(theme_files[0])
                    root = ET.fromstring(theme_xml)
                    
                    # Find font scheme
                    font_scheme = root.find('.//a:fontScheme', self.namespaces)
                    
                    if font_scheme is not None:
                        # Extract major font (headings)
                        major_font = font_scheme.find('.//a:majorFont/a:latin', self.namespaces)
                        if major_font is not None:
                            fonts['heading'] = major_font.get('typeface', 'Calibri')
                        
                        # Extract minor font (body text)
                        minor_font = font_scheme.find('.//a:minorFont/a:latin', self.namespaces)
                        if minor_font is not None:
                            fonts['body'] = minor_font.get('typeface', 'Calibri')
                
                logger.debug(f"🔠 Extracted fonts: {fonts}")
                return fonts
                
        except Exception as e:
            logger.warning(f"⚠️ Font extraction failed: {str(e)}")
            return {}
    
    async def _extract_template_images(self, template_path: Path) -> List[Dict[str, Any]]:
        """Extract information about images in template"""
        logger.debug("🖼️ Analyzing template images")
        
        images = []
        
        try:
            with zipfile.ZipFile(template_path, 'r') as zip_file:
                # Find image files
                media_files = [f for f in zip_file.namelist() if 'ppt/media/' in f]
                
                for media_file in media_files:
                    if any(media_file.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']):
                        image_info = {
                            'path': media_file,
                            'name': Path(media_file).name,
                            'size': zip_file.getinfo(media_file).file_size,
                            'type': Path(media_file).suffix.lower()
                        }
                        images.append(image_info)
                
                logger.debug(f"🖼️ Found {len(images)} template images")
                return images
                
        except Exception as e:
            logger.warning(f"⚠️ Image extraction failed: {str(e)}")
            return []
    
    async def _analyze_backgrounds(self, prs: Presentation) -> Dict[str, Any]:
        """Analyze background information"""
        logger.debug("🎭 Analyzing slide backgrounds")
        
        background_info = {
            'type': 'unknown',
            'has_images': False,
            'colors_used': [],
            'patterns': []
        }
        
        try:
            # This is a simplified analysis
            # Real implementation would parse background XML
            if hasattr(prs, 'slide_masters') and prs.slide_masters:
                background_info['type'] = 'master_based'
            
            logger.debug(f"🎨 Background analysis: {background_info['type']}")
            return background_info
            
        except Exception as e:
            logger.warning(f"⚠️ Background analysis issue: {str(e)}")
            return background_info
    
    def is_template_valid(self, template_path: Path) -> bool:
        """Quick validation check for template file"""
        try:
            if not template_path.exists():
                return False
            
            # Check if it's a valid ZIP file (PowerPoint files are ZIP archives)
            with zipfile.ZipFile(template_path, 'r') as zip_file:
                # Check for essential PowerPoint structure
                required_files = ['[Content_Types].xml', 'ppt/presentation.xml']
                for required_file in required_files:
                    if required_file not in zip_file.namelist():
                        return False
            
            return True
            
        except Exception:
            return False