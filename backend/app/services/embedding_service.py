"""
Embedding 服务 - 封装文本向量化逻辑

职责：
- 调用 Ollama 的 embedding 模型生成向量
- 提供批量向量化接口
- 管理连接和错误处理

分层设计：
- 上层（Pipeline）只调用接口，不关心具体实现
- 本层封装 Ollama API 调用细节
"""

import aiohttp
import asyncio
from typing import List, Optional
from dataclasses import dataclass
from app.core.config import get_settings

settings = get_settings()


@dataclass
class EmbeddingResult:
    """向量化结果"""
    text: str
    embedding: List[float]
    success: bool
    error: Optional[str] = None


class EmbeddingService:
    """
    Embedding 服务
    
    使用 Ollama 的 quentinz/bge-large-zh-v1.5 模型
    向量维度：1024
    """
    
    # 模型配置
    MODEL_NAME = "quentinz/bge-large-zh-v1.5:latest"
    VECTOR_DIM = 1024
    
    # Ollama API 配置
    OLLAMA_HOST = "http://localhost:11434"
    EMBEDDING_ENDPOINT = "/api/embeddings"
    
    # 批量处理配置
    BATCH_SIZE = 32  # 每批处理的文本数量
    MAX_CONCURRENT = 4  # 最大并发数
    
    def __init__(self, ollama_host: Optional[str] = None):
        self.ollama_host = ollama_host or self.OLLAMA_HOST
        self.embedding_url = f"{self.ollama_host}{self.EMBEDDING_ENDPOINT}"
    
    async def embed(self, text: str) -> EmbeddingResult:
        """
        单条文本向量化
        
        Args:
            text: 输入文本
            
        Returns:
            EmbeddingResult: 向量化结果
        """
        if not text or not text.strip():
            return EmbeddingResult(
                text=text,
                embedding=[],
                success=False,
                error="Empty text"
            )
        
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "model": self.MODEL_NAME,
                    "prompt": text.strip()
                }
                
                async with session.post(
                    self.embedding_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        return EmbeddingResult(
                            text=text,
                            embedding=[],
                            success=False,
                            error=f"HTTP {response.status}: {error_text}"
                        )
                    
                    data = await response.json()
                    embedding = data.get("embedding", [])
                    
                    if not embedding:
                        return EmbeddingResult(
                            text=text,
                            embedding=[],
                            success=False,
                            error="Empty embedding returned"
                        )
                    
                    return EmbeddingResult(
                        text=text,
                        embedding=embedding,
                        success=True
                    )
                    
        except asyncio.TimeoutError:
            return EmbeddingResult(
                text=text,
                embedding=[],
                success=False,
                error="Request timeout"
            )
        except Exception as e:
            return EmbeddingResult(
                text=text,
                embedding=[],
                success=False,
                error=str(e)
            )
    
    async def embed_batch(
        self, 
        texts: List[str],
        batch_size: Optional[int] = None
    ) -> List[EmbeddingResult]:
        """
        批量文本向量化
        
        Args:
            texts: 文本列表
            batch_size: 批次大小，默认使用配置值
            
        Returns:
            List[EmbeddingResult]: 向量化结果列表
        """
        if not texts:
            return []
        
        batch_size = batch_size or self.BATCH_SIZE
        semaphore = asyncio.Semaphore(self.MAX_CONCURRENT)
        
        async def embed_with_limit(text: str) -> EmbeddingResult:
            async with semaphore:
                return await self.embed(text)
        
        # 分批处理，控制并发
        results = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_results = await asyncio.gather(
                *[embed_with_limit(text) for text in batch]
            )
            results.extend(batch_results)
        
        return results
    
    async def embed_chunks(
        self, 
        chunks_data: List[dict]
    ) -> List[EmbeddingResult]:
        """
        为 Chunk 数据向量化
        
        Args:
            chunks_data: Chunk 数据列表，每项包含 content 字段
            
        Returns:
            List[EmbeddingResult]: 向量化结果
        """
        texts = [chunk.get("content", "") for chunk in chunks_data]
        return await self.embed_batch(texts)
    
    def get_vector_dim(self) -> int:
        """获取向量维度"""
        return self.VECTOR_DIM
    
    async def health_check(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.ollama_host}/api/tags",
                    timeout=aiohttp.ClientTimeout(total=5)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        models = data.get("models", [])
                        # 检查模型是否存在
                        for model in models:
                            if self.MODEL_NAME in model.get("name", ""):
                                return True
                        return False
                    return False
        except Exception:
            return False


# 工厂函数
def create_embedding_service(ollama_host: Optional[str] = None) -> EmbeddingService:
    """创建 EmbeddingService 实例"""
    return EmbeddingService(ollama_host)
