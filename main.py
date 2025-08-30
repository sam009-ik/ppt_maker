# main.py - FastAPI PowerPoint Generation Service
# Main entry point for the presentation generation service
# Features: Async processing, secure API key handling, file upload validation

import os
import asyncio
import logging
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
import uvicorn

# Import our custom modules
from services.text_processor import TextProcessor
from services.llm_client import LLMClient
from services.powerpoint_generator import PowerPointGenerator
from services.template_analyzer import TemplateAnalyzer
from utils.file_validator import FileValidator
from utils.security import SecurityManager
from utils.logger import setup_logger

from dotenv import load_dotenv
load_dotenv()
# Configure logging for debugging
logger = setup_logger(__name__)
logging.basicConfig(
    level=logging.INFO,  # or logging.DEBUG for even more detail
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s"
)

# Initialize FastAPI app with comprehensive metadata
app = FastAPI(
    title="PowerPoint Generation API",
    description="Convert bulk text to professional PowerPoint presentations using AI",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS for web frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global configuration constants
UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("outputs")
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB limit for template files
ALLOWED_EXTENSIONS = {".pptx", ".potx"}
PROCESSING_TIMEOUT = 300  # 5 minutes timeout for generation

# Ensure directories exist
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# In-memory storage for processing status (use Redis in production)
processing_status: Dict[str, Dict[str, Any]] = {}

# Pydantic models for request/response validation
class GenerationRequest(BaseModel):
    """Request model for presentation generation"""
    text_content: str = Field(..., min_length=100, description="Input text content (minimum 100 characters)")
    guidance: Optional[str] = Field(None, max_length=200, description="Optional guidance for tone/structure")
    llm_provider: str = Field(..., pattern="^(openai|anthropic|gemini)$", description="LLM provider choice")
    api_key: str = Field(..., min_length=10, description="User's LLM API key")
    
    class Config:
        schema_extra = {
            "example": {
                "text_content": "Your comprehensive text content here...",
                "guidance": "Turn into investor pitch deck",
                "llm_provider": "openai",
                "api_key": "your-secure-api-key"
            }
        }

class ProcessingStatus(BaseModel):
    """Response model for processing status"""
    task_id: str
    status: str  # "processing", "completed", "failed"
    progress: float  # 0.0 to 1.0
    current_step: str
    estimated_completion: Optional[datetime] = None
    error_message: Optional[str] = None

# Security dependency for API key validation (if needed for admin endpoints)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

async def validate_admin_key(api_key: Optional[str] = Depends(api_key_header)) -> bool:
    """Validate admin API key for protected endpoints"""
    admin_key = os.getenv("ADMIN_API_KEY")
    if admin_key and api_key == admin_key:
        return True
    return False

# Health check endpoint
@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint for monitoring"""
    logger.info("Health check requested")
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow(),
        "version": "1.0.0",
        "uptime": "operational"
    }

# Main generation endpoint
@app.post("/generate-presentation", response_model=Dict[str, str], tags=["Generation"])
async def generate_presentation(
    background_tasks: BackgroundTasks,
    text_content: str = Form(...),
    guidance: Optional[str] = Form(None),
    llm_provider: str = Form(...),
    api_key: str = Form(...),
    template_file: Optional[UploadFile] = File(None)  # Changed to File(None)
):
    logger.info(f"🚀 New presentation generation request received")
    logger.debug(f"Text length: {len(text_content)} characters")
    logger.debug(f"LLM provider: {llm_provider}")
    
    try:
        # Generate unique task ID for tracking
        task_id = str(uuid.uuid4())
        logger.info(f"📋 Generated task ID: {task_id}")
        
        # Validate input parameters
        if len(text_content.strip()) < 100:
            logger.error("❌ Text content too short")
            raise HTTPException(status_code=400, detail="Text content must be at least 100 characters")
        
        if llm_provider not in ["openai", "anthropic", "gemini"]:
            logger.error(f"❌ Invalid LLM provider: {llm_provider}")
            raise HTTPException(status_code=400, detail="Invalid LLM provider")
        
        # Handle template file - READ IT NOW before background task
        template_content = None
        template_filename = None
        
        if template_file and template_file.filename:
            logger.debug(f"Template file: {template_file.filename}")
            
            # Validate template file
            file_validator = FileValidator()
            validation_result = await file_validator.validate_powerpoint_file(template_file)
            if not validation_result["valid"]:
                logger.error(f"❌ Template file validation failed: {validation_result['error']}")
                raise HTTPException(status_code=400, detail=validation_result["error"])
            
            # Read template content NOW
            template_content = await template_file.read()
            template_filename = template_file.filename
            logger.debug(f"📁 Template content read: {len(template_content)} bytes")
        else:
            logger.debug("No template file provided, will use default styling")
        
        # Initialize processing status
        processing_status[task_id] = {
            "status": "processing",
            "progress": 0.0,
            "current_step": "Initializing...",
            "start_time": datetime.utcnow(),
            "estimated_completion": None,
            "error_message": None
        }
        
        logger.info(f"✅ Validation complete, starting background processing for task {task_id}")
        
        # Start background processing with template CONTENT, not file object
        background_tasks.add_task(
            process_presentation_generation,
            task_id=task_id,
            text_content=text_content,
            guidance=guidance,
            llm_provider=llm_provider,
            api_key=api_key,
            template_content=template_content,  # Pass content, not file
            template_filename=template_filename
        )
        
        return {
            "task_id": task_id,
            "status": "processing",
            "message": "Presentation generation started. Use task_id to track progress."
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Unexpected error in generate_presentation: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

# Status tracking endpoint
@app.get("/status/{task_id}", response_model=ProcessingStatus, tags=["Status"])
async def get_processing_status(task_id: str):
    """
    Get the current processing status of a generation task
    
    Args:
        task_id: The unique task identifier
        
    Returns:
        Current processing status and progress
    """
    logger.debug(f"📊 Status check requested for task: {task_id}")
    
    if task_id not in processing_status:
        logger.warning(f"❌ Task not found: {task_id}")
        raise HTTPException(status_code=404, detail="Task not found")
    
    status_data = processing_status[task_id]
    logger.debug(f"Status: {status_data['status']}, Progress: {status_data['progress']}")
    
    return ProcessingStatus(
        task_id=task_id,
        status=status_data["status"],
        progress=status_data["progress"],
        current_step=status_data["current_step"],
        estimated_completion=status_data.get("estimated_completion"),
        error_message=status_data.get("error_message")
    )

# Download endpoint
@app.get("/download/{task_id}", tags=["Download"])
async def download_presentation(task_id: str):
    """
    Download the generated PowerPoint presentation
    
    Args:
        task_id: The unique task identifier
        
    Returns:
        The generated PowerPoint file for download
    """
    logger.info(f"📥 Download requested for task: {task_id}")
    
    if task_id not in processing_status:
        logger.error(f"❌ Task not found: {task_id}")
        raise HTTPException(status_code=404, detail="Task not found")
    
    status_data = processing_status[task_id]
    
    if status_data["status"] != "completed":
        logger.warning(f"⏳ Task not completed: {task_id}, status: {status_data['status']}")
        raise HTTPException(status_code=400, detail=f"Task not completed. Status: {status_data['status']}")
    
    # Construct file path
    output_file = OUTPUT_DIR / f"{task_id}_presentation.pptx"
    
    if not output_file.exists():
        logger.error(f"❌ Generated file not found: {output_file}")
        raise HTTPException(status_code=404, detail="Generated file not found")
    
    logger.info(f"✅ Serving download for task: {task_id}")
    
    # Return file for download
    return FileResponse(
        path=str(output_file),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=f"generated_presentation_{task_id[:8]}.pptx",
        headers={"Content-Disposition": f"attachment; filename=generated_presentation_{task_id[:8]}.pptx"}
    )

# Background processing function
async def process_presentation_generation(
    task_id: str,
    text_content: str,
    guidance: Optional[str],
    llm_provider: str,
    api_key: str,
    template_content: Optional[bytes],  # Changed to bytes content
    template_filename: Optional[str]    # Added filename
):
    """
    Background task for processing presentation generation
    """
    logger.info(f"🔄 Starting background processing for task: {task_id}")
    
    try:
        template_path = None
        
        # Only process template if provided
        if template_content and template_filename:
            # Update status - Step 1: Save template
            await update_processing_status(task_id, 0.1, "Saving template file...")
            
            # Save template content to file
            template_path = UPLOAD_DIR / f"{task_id}_template.pptx"
            with open(template_path, "wb") as buffer:
                buffer.write(template_content)  # Write the content we read earlier
            
            logger.debug(f"📁 Template saved: {template_path}")
            
            # Update status - Step 2: Analyze template
            await update_processing_status(task_id, 0.2, "Analyzing template style and layout...")
            
            # Analyze template for styles, colors, layouts
            template_analyzer = TemplateAnalyzer()
            template_analysis = await template_analyzer.analyze_template(template_path)
        else:
            # No template provided - use default
            await update_processing_status(task_id, 0.2, "Using default presentation styling...")
            template_analysis = {
                'theme_colors': {},
                'theme_fonts': {},
                'layouts': [],
                'images': [],
                'master_properties': {},
                'slide_sizes': {},
                'background_info': {}
            }
        
        logger.debug(f"🎨 Template analysis complete")
        
        # Rest of the function remains the same...
        # Update status - Step 3: Process text with LLM
        await update_processing_status(task_id, 0.4, "Processing text with AI...")
        
        # Initialize LLM client with secure API key handling
        security_manager = SecurityManager()
        llm_client = LLMClient(
            provider=llm_provider,
            api_key=api_key
        )
        
        # Process text content
        text_processor = TextProcessor()
        slide_content = await text_processor.process_text_to_slides(
            text_content=text_content,
            guidance=guidance,
            llm_client=llm_client
        )
        
        logger.debug(f"📝 Text processing complete: {len(slide_content)} slides generated")
        
        # Update status - Step 4: Generate presentation
        await update_processing_status(task_id, 0.7, "Generating PowerPoint presentation...")
        
        # Generate final presentation
        ppt_generator = PowerPointGenerator()
        output_path = OUTPUT_DIR / f"{task_id}_presentation.pptx"
        
        await ppt_generator.generate_presentation(
            slide_content=slide_content,
            template_analysis=template_analysis,
            template_path=template_path,
            output_path=output_path
        )
        
        logger.info(f"✅ Presentation generated successfully: {output_path}")
        
        # Update status - Complete
        await update_processing_status(task_id, 1.0, "Generation completed successfully!")
        processing_status[task_id]["status"] = "completed"
        
        # Clean up temporary template file
        if template_path and template_path.exists():
            template_path.unlink()
            logger.debug(f"🧹 Cleaned up template file: {template_path}")
        
        # Clear API key from memory for security
        del api_key
        logger.debug("🔒 API key cleared from memory")
        
    except Exception as e:
        logger.error(f"❌ Error in background processing for task {task_id}: {str(e)}", exc_info=True)
        
        # Update status - Failed
        processing_status[task_id]["status"] = "failed"
        processing_status[task_id]["error_message"] = str(e)
        processing_status[task_id]["current_step"] = "Generation failed"
        
        # Clean up any temporary files
        if template_path and template_path.exists():
            template_path.unlink()

async def update_processing_status(task_id: str, progress: float, step: str):
    """Update processing status for a task"""
    if task_id in processing_status:
        processing_status[task_id]["progress"] = progress
        processing_status[task_id]["current_step"] = step
        logger.debug(f"📊 Updated status for {task_id}: {step} ({progress:.1%})")

# Cleanup endpoint for admin use
@app.delete("/admin/cleanup", tags=["Admin"])
async def cleanup_old_files(admin_authenticated: bool = Depends(validate_admin_key)):
    """Clean up old generated files (admin only)"""
    if not admin_authenticated:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    logger.info("🧹 Starting cleanup of old files")
    
    # Clean up files older than 24 hours
    cutoff_time = datetime.utcnow().timestamp() - (24 * 60 * 60)
    cleaned_count = 0
    
    for directory in [UPLOAD_DIR, OUTPUT_DIR]:
        for file_path in directory.glob("*"):
            if file_path.stat().st_mtime < cutoff_time:
                file_path.unlink()
                cleaned_count += 1
                logger.debug(f"🗑️ Cleaned up: {file_path}")
    
    logger.info(f"✅ Cleanup complete: {cleaned_count} files removed")
    return {"message": f"Cleaned up {cleaned_count} old files"}

# Main application runner
if __name__ == "__main__":
    logger.info("🚀 Starting PowerPoint Generation Service")
    
    # Get configuration from environment variables
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    reload = os.getenv("ENVIRONMENT", "development") == "development"
    
    logger.info(f"🌐 Server starting on {host}:{port}")
    
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        log_level="info"
    )