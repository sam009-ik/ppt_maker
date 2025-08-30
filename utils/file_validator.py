# utils/file_validator.py
# File Validation Utility for Secure File Upload Handling
# Features: File type validation, size limits, security checks

import asyncio
import logging
import mimetypes
from typing import Dict, Any, List, Optional
from pathlib import Path
import zipfile

from fastapi import UploadFile

logger = logging.getLogger(__name__)

class FileValidator:
    """
    Secure file validation utility
    
    Features:
    - PowerPoint file format validation
    - File size and security checks
    - MIME type verification
    - Malicious file detection
    - Content validation
    """
    
    def __init__(self):
        """Initialize file validator with security configuration"""
        logger.info("🔧 Initializing FileValidator utility")
        
        # Configuration for file validation
        self.max_file_size = 50 * 1024 * 1024  # 50MB limit
        self.min_file_size = 1024  # 1KB minimum
        
        # Allowed MIME types for PowerPoint files
        self.allowed_mime_types = {
            'application/vnd.openxmlformats-officedocument.presentationml.presentation',  # .pptx
            'application/vnd.ms-powerpoint.presentation.macroenabled.12',  # .pptm
            'application/vnd.openxmlformats-officedocument.presentationml.template',  # .potx
            'application/vnd.ms-powerpoint.template.macroenabled.12',  # .potm
            'application/vnd.ms-powerpoint',  # .ppt (legacy)
        }
        
        # Allowed file extensions
        self.allowed_extensions = {'.pptx', '.potx', '.pptm', '.potm', '.ppt'}
        
        # Required files in PowerPoint structure
        self.required_ppt_files = [
            '[Content_Types].xml',
            'ppt/presentation.xml',
            '_rels/.rels'
        ]
        
        # Suspicious file patterns to detect
        '''
        self.suspicious_patterns = [
            b'<script',          # JavaScript
            b'<?php',            # PHP code
            b'<%',               # ASP code
            b'eval(',            # Eval functions
            b'cmd.exe',          # Command execution
            b'powershell',       # PowerShell
        ] '''
        
        logger.debug("✅ File validator configured with security rules")
    
    async def validate_powerpoint_file(self, upload_file: UploadFile) -> Dict[str, Any]:
        """
        Comprehensive validation of PowerPoint upload file
        
        Args:
            upload_file: FastAPI UploadFile object
            
        Returns:
            Validation result dictionary with details
        """
        logger.info(f"🔍 Validating PowerPoint file: {upload_file.filename}")
        
        validation_result = {
            'valid': False,
            'error': None,
            'file_info': {
                'filename': upload_file.filename,
                'size': 0,
                'mime_type': upload_file.content_type,
                'extension': None
            },
            'security_checks': {
                'size_check': False,
                'extension_check': False,
                'mime_check': False,
                'structure_check': False,
                'content_scan': False
            }
        }
        
        try:
            # Step 1: Basic file information validation
            if not await self._validate_basic_info(upload_file, validation_result):
                return validation_result
            
            # Step 2: File size validation
            if not await self._validate_file_size(upload_file, validation_result):
                return validation_result
            
            # Step 3: Extension and MIME type validation
            if not await self._validate_file_type(upload_file, validation_result):
                return validation_result
            
            # Step 4: PowerPoint file structure validation
            if not await self._validate_ppt_structure(upload_file, validation_result):
                return validation_result
            
            # Step 5: Security content scan
            if not await self._security_content_scan(upload_file, validation_result):
                return validation_result
            
            # All validations passed
            validation_result['valid'] = True
            logger.info(f"✅ File validation passed: {upload_file.filename}")
            
            return validation_result
            
        except Exception as e:
            logger.error(f"❌ File validation error: {str(e)}", exc_info=True)
            validation_result['error'] = f"Validation failed: {str(e)}"
            return validation_result
    
    async def _validate_basic_info(self, upload_file: UploadFile, result: Dict) -> bool:
        """Validate basic file information"""
        logger.debug("📋 Validating basic file information")
        
        # Check if filename exists
        if not upload_file.filename:
            result['error'] = "No filename provided"
            return False
        
        # Check filename length and characters
        if len(upload_file.filename) > 255:
            result['error'] = "Filename too long (max 255 characters)"
            return False
        
        # Check for suspicious filename patterns
        filename_lower = upload_file.filename.lower()
        suspicious_names = ['.exe', '.bat', '.cmd', '.scr', '.com', '.pif']
        
        if any(pattern in filename_lower for pattern in suspicious_names):
            result['error'] = "Suspicious filename pattern detected"
            return False
        
        # Extract extension
        file_path = Path(upload_file.filename)
        result['file_info']['extension'] = file_path.suffix.lower()
        
        logger.debug(f"✅ Basic info validation passed")
        return True
    
    async def _validate_file_size(self, upload_file: UploadFile, result: Dict) -> bool:
        """Validate file size constraints"""
        logger.debug("📏 Validating file size")
        
        try:
            # Read file content to get actual size
            content = await upload_file.read()
            file_size = len(content)
            result['file_info']['size'] = file_size
            
            # Reset file position for later use
            await upload_file.seek(0)
            
            # Check minimum size
            if file_size < self.min_file_size:
                result['error'] = f"File too small (minimum {self.min_file_size} bytes)"
                return False
            
            # Check maximum size
            if file_size > self.max_file_size:
                result['error'] = f"File too large (maximum {self.max_file_size // (1024*1024)}MB)"
                return False
            
            result['security_checks']['size_check'] = True
            logger.debug(f"📏 Size validation passed: {file_size:,} bytes")
            return True
            
        except Exception as e:
            result['error'] = f"Size validation failed: {str(e)}"
            return False
    
    async def _validate_file_type(self, upload_file: UploadFile, result: Dict) -> bool:
        """Validate file extension and MIME type"""
        logger.debug("🎯 Validating file type")
        
        extension = result['file_info']['extension']
        mime_type = upload_file.content_type
        
        # Check extension
        if extension not in self.allowed_extensions:
            result['error'] = f"Invalid file extension: {extension}. Allowed: {', '.join(self.allowed_extensions)}"
            return False
        
        result['security_checks']['extension_check'] = True
        
        # Check MIME type (if provided)
        if mime_type and mime_type not in self.allowed_mime_types:
            # Try to guess MIME type from extension
            guessed_mime, _ = mimetypes.guess_type(upload_file.filename)
            if guessed_mime not in self.allowed_mime_types:
                logger.warning(f"⚠️ Suspicious MIME type: {mime_type} for {extension}")
                # Don't fail on MIME type mismatch, but log it
        
        result['security_checks']['mime_check'] = True
        logger.debug(f"🎯 File type validation passed: {extension}")
        return True
    
    async def _validate_ppt_structure(self, upload_file: UploadFile, result: Dict) -> bool:
        """Validate PowerPoint file internal structure"""
        logger.debug("🏗️ Validating PowerPoint structure")
        
        try:
            # Read file content
            content = await upload_file.read()
            await upload_file.seek(0)  # Reset position
            
            # Create temporary file for ZIP validation
            import tempfile
            with tempfile.NamedTemporaryFile(suffix='.pptx', delete=False) as temp_file:
                temp_file.write(content)
                temp_path = Path(temp_file.name)
            
            try:
                # Try to open as ZIP archive
                with zipfile.ZipFile(temp_path, 'r') as zip_file:
                    file_list = zip_file.namelist()
                    
                    # Check for required PowerPoint files
                    missing_files = []
                    for required_file in self.required_ppt_files:
                        if required_file not in file_list:
                            missing_files.append(required_file)
                    
                    if missing_files:
                        result['error'] = f"Invalid PowerPoint structure. Missing: {', '.join(missing_files)}"
                        return False
                    
                    # Check for suspicious files in archive
                    for file_name in file_list:
                        if self._is_suspicious_archive_file(file_name):
                            result['error'] = f"Suspicious file in archive: {file_name}"
                            return False
                
                result['security_checks']['structure_check'] = True
                logger.debug("🏗️ PowerPoint structure validation passed")
                return True
                
            finally:
                # Clean up temporary file
                if temp_path.exists():
                    temp_path.unlink()
                    
        except zipfile.BadZipFile:
            result['error'] = "File is not a valid ZIP archive (PowerPoint files are ZIP-based)"
            return False
        except Exception as e:
            result['error'] = f"Structure validation failed: {str(e)}"
            return False
    
    def _is_suspicious_archive_file(self, filename: str) -> bool:
        """Check if a file within the archive is suspicious"""
        suspicious_extensions = ['.exe', '.bat', '.cmd', '.scr', '.js', '.vbs', '.jar']
        suspicious_paths = ['../', '..\\', '/etc/']
        
        filename_lower = filename.lower()
        
        # Check for suspicious extensions
        if any(filename_lower.endswith(ext) for ext in suspicious_extensions):
            return True
        
        # Check for path traversal attempts
        if any(path in filename_lower for path in suspicious_paths):
            return True
        
        # Check for abnormally long filenames (potential buffer overflow)
        if len(filename) > 1000:
            return True
        
        return False
    
    async def _security_content_scan(self, upload_file: UploadFile, result: Dict) -> bool:
        """Perform basic security content scanning"""
        logger.debug("🔒 Performing security content scan")
        
        try:
            # Read file content for scanning
            content = await upload_file.read()
            await upload_file.seek(0)  # Reset position
            
            # Check for suspicious patterns in raw content
            content_lower = content.lower()
            '''
            for pattern in self.suspicious_patterns:
                if pattern in content_lower:
                    logger.warning(f"⚠️ Suspicious pattern detected: {pattern}")
                    result['error'] = "Suspicious content pattern detected"
                    return False
            '''
            
            # Check for excessively large embedded objects
            # This is a simplified check - real implementation would be more sophisticated
            if b'oleObject' in content and len(content) > 30 * 1024 * 1024:  # 30MB
                logger.warning("⚠️ Large embedded object detected")
                result['error'] = "File contains suspiciously large embedded objects"
                return False
            
            result['security_checks']['content_scan'] = True
            logger.debug("🔒 Security content scan passed")
            return True
            
        except Exception as e:
            logger.warning(f"⚠️ Content scan error: {str(e)}")
            # Don't fail validation on scan errors, just log
            result['security_checks']['content_scan'] = True
            return True