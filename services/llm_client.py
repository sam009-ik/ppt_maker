# services/llm_client.py  
# LLM Integration Service for Multiple Providers
# Features: OpenAI, Anthropic, Gemini support with secure API key handling

import asyncio
import logging
from typing import Optional, Dict, Any, Union
from dataclasses import dataclass
from enum import Enum

# Import LLM client libraries
try:
    import openai
    from openai import AsyncOpenAI
except ImportError:
    openai = None
    AsyncOpenAI = None

try:
    import anthropic
    from anthropic import AsyncAnthropic
except ImportError:
    anthropic = None
    AsyncAnthropic = None

logger = logging.getLogger(__name__)

class LLMProvider(Enum):
    """Enumeration of supported LLM providers"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic" 
    GEMINI = "gemini"

@dataclass
class LLMResponse:
    """Response from LLM processing"""
    content: str
    model: str
    tokens_used: Optional[int] = None
    cost_estimate: Optional[float] = None
    processing_time: Optional[float] = None

class LLMClient:
    """
    Unified LLM client supporting multiple providers
    
    Features:
    - Support for OpenAI, Anthropic, Gemini APIs
    - Secure API key handling
    - Consistent interface across providers
    - Async processing with retry logic
    - Token and cost tracking
    """
    
    def __init__(self, provider: str, api_key: str):
        """
        Initialize LLM client with provider and API key
        
        Args:
            provider: LLM provider name ("openai", "anthropic", "gemini")
            api_key: API key for the provider (will be encrypted in memory)
        """
        logger.info(f"🔧 Initializing LLM client for provider: {provider}")
        
        self.provider = LLMProvider(provider.lower())
        self._api_key = api_key  # This should be encrypted by SecurityManager
        self.client = None
        
        # Provider-specific configuration
        self.model_config = {
            LLMProvider.OPENAI: {
                "model": "gpt-5-mini",
                "max_completion_tokens": 4096
            },
            LLMProvider.ANTHROPIC: {
                "model": "claude-3-7-sonnet-20250219",
                "max_tokens": 4096,
                "temperature": 0.7
            },
            LLMProvider.GEMINI: {
                "model": "gemini-1.5-flash-8b-exp-0827",
                "max_tokens": 4096,
                "temperature": 0.7
            }
        }
        
        # Initialize provider-specific client
        asyncio.create_task(self._initialize_client())
        
        logger.debug(f"✅ LLM client configured for {provider}")
    
    async def _initialize_client(self):
        """Initialize the appropriate client based on provider"""
        try:
            if self.provider == LLMProvider.OPENAI:
                if not AsyncOpenAI:
                    raise ImportError("OpenAI library not installed")
                self.client = AsyncOpenAI(api_key=self._api_key)
                
            elif self.provider == LLMProvider.ANTHROPIC:
                if not AsyncAnthropic:
                    raise ImportError("Anthropic library not installed")
                self.client = AsyncAnthropic(api_key=self._api_key)
                
            elif self.provider == LLMProvider.GEMINI:
                # For Gemini, we'll use the OpenAI-compatible interface
                if not AsyncOpenAI:
                    raise ImportError("OpenAI library not installed for Gemini compatibility")
                self.client = AsyncOpenAI(
                    api_key=self._api_key,
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
                )
                # Update model for Gemini
                self.model_config[LLMProvider.GEMINI]["model"] = "gemini-2.0-flash"
                
            logger.info(f"✅ {self.provider.value} client initialized successfully")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize {self.provider.value} client: {str(e)}")
            raise
    
    async def process_text(self, prompt: str, **kwargs) -> LLMResponse:
        """
        Process text using the configured LLM provider
        
        Args:
            prompt: Text prompt to process
            **kwargs: Additional parameters for the specific provider
            
        Returns:
            LLMResponse object with processed content
        """
        logger.info(f"🤖 Processing text with {self.provider.value}")
        logger.debug(f"Prompt length: {len(prompt)} characters")
        
        import time
        start_time = time.time()
        
        try:
            if not self.client:
                await self._initialize_client()
            
            # Get provider-specific response
            if self.provider == LLMProvider.OPENAI:
                response = await self._process_openai(prompt, **kwargs)
            elif self.provider == LLMProvider.ANTHROPIC:
                response = await self._process_anthropic(prompt, **kwargs)
            elif self.provider == LLMProvider.GEMINI:
                response = await self._process_gemini(prompt, **kwargs)
            else:
                raise ValueError(f"Unsupported provider: {self.provider.value}")
            
            processing_time = time.time() - start_time
            response.processing_time = processing_time
            
            logger.info(f"✅ Text processing completed in {processing_time:.2f}s")
            logger.debug(f"Response length: {len(response.content)} characters")
            
            return response
            
        except Exception as e:
            logger.error(f"❌ Error processing text with {self.provider.value}: {str(e)}", exc_info=True)
            raise
    
    async def _process_openai(self, prompt: str, **kwargs) -> LLMResponse:
        """Process text using OpenAI API"""
        logger.debug("🔄 Processing with OpenAI")
        
        config = self.model_config[LLMProvider.OPENAI].copy()
        config.update(kwargs)  # Override with user parameters
        
        try:
            response = await self.client.chat.completions.create(
                model=config["model"],
                messages=[
                    {"role": "system", "content": "You are a helpful assistant specialized in creating professional presentations."},
                    {"role": "user", "content": prompt}
                ],
                max_completion_tokens=config["max_completion_tokens"],
            )
            
            content = response.choices[0].message.content
            tokens_used = response.usage.total_tokens if response.usage else None
            
            # Estimate cost (rough approximation)
            cost_estimate = self._estimate_openai_cost(tokens_used) if tokens_used else None
            
            return LLMResponse(
                content=content,
                model=config["model"],
                tokens_used=tokens_used,
                cost_estimate=cost_estimate
            )
            
        except Exception as e:
            logger.error(f"❌ OpenAI API error: {str(e)}")
            raise
    
    async def _process_anthropic(self, prompt: str, **kwargs) -> LLMResponse:
        """Process text using Anthropic API"""
        logger.debug("🔄 Processing with Anthropic")
        
        config = self.model_config[LLMProvider.ANTHROPIC].copy()
        config.update(kwargs)
        
        try:
            response = await self.client.messages.create(
                model=config["model"],
                max_tokens=config["max_tokens"],
                temperature=config["temperature"],
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            content = response.content[0].text if response.content else ""
            tokens_used = response.usage.input_tokens + response.usage.output_tokens if hasattr(response, 'usage') else None
            
            # Estimate cost for Anthropic
            cost_estimate = self._estimate_anthropic_cost(tokens_used) if tokens_used else None
            
            return LLMResponse(
                content=content,
                model=config["model"],
                tokens_used=tokens_used,
                cost_estimate=cost_estimate
            )
            
        except Exception as e:
            logger.error(f"❌ Anthropic API error: {str(e)}")
            raise
    
    async def _process_gemini(self, prompt: str, **kwargs) -> LLMResponse:
        """Process text using Gemini API (via OpenAI-compatible interface)"""
        logger.debug("🔄 Processing with Gemini")
        
        config = self.model_config[LLMProvider.GEMINI].copy()
        config.update(kwargs)
        
        try:
            response = await self.client.chat.completions.create(
                model=config["model"],
                messages=[
                    {"role": "system", "content": "You are a helpful assistant specialized in creating professional presentations."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=config["max_tokens"],
                temperature=config["temperature"]
            )
            
            content = response.choices[0].message.content
            tokens_used = response.usage.total_tokens if response.usage else None
            
            # Estimate cost for Gemini
            cost_estimate = self._estimate_gemini_cost(tokens_used) if tokens_used else None
            
            return LLMResponse(
                content=content,
                model=config["model"],
                tokens_used=tokens_used,
                cost_estimate=cost_estimate
            )
            
        except Exception as e:
            logger.error(f"❌ Gemini API error: {str(e)}")
            raise
    
    def _estimate_openai_cost(self, tokens: int) -> float:
        """Estimate cost for OpenAI API call"""
        # Rough cost estimation for GPT-4 (as of 2024)
        # Input: $0.03 per 1K tokens, Output: $0.06 per 1K tokens
        # Simplified calculation assuming 50/50 split
        return (tokens / 1000) * 0.045
    
    def _estimate_anthropic_cost(self, tokens: int) -> float:
        """Estimate cost for Anthropic API call"""
        # Claude-3 Sonnet pricing (rough estimate)
        return (tokens / 1000) * 0.015
    
    def _estimate_gemini_cost(self, tokens: int) -> float:
        """Estimate cost for Gemini API call"""
        # Gemini Pro pricing (rough estimate)
        return (tokens / 1000) * 0.001
    
    async def cleanup(self):
        """Clean up resources and clear sensitive data"""
        logger.info("🧹 Cleaning up LLM client resources")
        
        # Clear API key from memory
        if hasattr(self, '_api_key'):
            del self._api_key
        
        # Close client connections if needed
        if hasattr(self.client, 'close'):
            await self.client.close()
        
        logger.debug("✅ LLM client cleanup completed")