"""
检索服务 - 封装向量检索和混合检索逻辑

职责：
- 将查询文本向量化
- 从 Milvus 进行向量检索
- 可选：结合 Elasticsearch 进行混合检索
- 返回格式化的检索结果

分层设计：
- 上层（API）调用本服务的高级接口
- 本层委托给 EmbeddingService 和 VectorStoreService
- 不关心具体的数据库实现细节
"""

import logging
import asyncio
import time
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from app.services.embedding_service import EmbeddingService, create_embedding_service
from app.services.vector_store_service import VectorStoreService, create_vector_store_service
from app.services.elasticsearch_service import ElasticsearchService, create_elasticsearch_service

# 配置日志
logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """检索结果"""
    chunk_id: int
    document_id: int
    content: str
    score: float
    chunk_level: int
    metadata: Dict[str, Any]
    search_type: str  # "vector" | "text" | "hybrid"


@dataclass
class SearchQuery:
    """检索查询"""
    query_text: str
    top_k: int = 5
    document_ids: Optional[List[int]] = None
    search_type: str = "vector"  # "vector" | "text" | "hybrid"


@dataclass
class SearchMetrics:
    """检索性能指标"""
    total_time_ms: float = 0.0
    embedding_time_ms: float = 0.0
    vector_search_time_ms: float = 0.0
    text_search_time_ms: float = 0.0
    fusion_time_ms: float = 0.0
    vector_results_count: int = 0
    text_results_count: int = 0
    final_results_count: int = 0


class SearchService:
    """
    检索服务
    
    支持三种检索模式：
    1. vector: 纯向量检索（默认）
    2. text: 纯文本检索（Elasticsearch）
    3. hybrid: 混合检索（向量 + 文本，RRF融合）
    """
    
    # RRF 融合常数
    RRF_K = 60
    
    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStoreService] = None,
        es_service: Optional[ElasticsearchService] = None
    ):
        self.embedding_service = embedding_service or create_embedding_service()
        self.vector_store = vector_store or create_vector_store_service()
        self.es_service = es_service or create_elasticsearch_service()
        logger.debug("SearchService 初始化完成")
    
    async def search(self, query: SearchQuery) -> tuple[List[SearchResult], SearchMetrics]:
        """
        执行检索（异步接口）
        
        Args:
            query: 检索查询
            
        Returns:
            tuple[List[SearchResult], SearchMetrics]: 检索结果列表和性能指标
        """
        start_time = time.perf_counter()
        metrics = SearchMetrics()
        
        logger.info(
            f"[检索开始] type={query.search_type}, "
            f"query='{query.query_text[:100]}{'...' if len(query.query_text) > 100 else ''}', "
            f"top_k={query.top_k}, document_ids={query.document_ids}"
        )
        
        try:
            if query.search_type == "vector":
                results = await self._vector_search(query, metrics)
            elif query.search_type == "text":
                results = await self._text_search(query, metrics)
            elif query.search_type == "hybrid":
                results = await self._hybrid_search(query, metrics)
            else:
                logger.error(f"[检索错误] 未知的检索类型: {query.search_type}")
                raise ValueError(f"Unknown search type: {query.search_type}")
            
            metrics.total_time_ms = (time.perf_counter() - start_time) * 1000
            metrics.final_results_count = len(results)
            
            logger.info(
                f"[检索完成] type={query.search_type}, "
                f"返回 {len(results)} 个结果, "
                f"总耗时 {metrics.total_time_ms:.2f}ms, "
                f"向量化 {metrics.embedding_time_ms:.2f}ms, "
                f"向量检索 {metrics.vector_search_time_ms:.2f}ms, "
                f"文本检索 {metrics.text_search_time_ms:.2f}ms"
            )
            
            return results, metrics
            
        except Exception as e:
            metrics.total_time_ms = (time.perf_counter() - start_time) * 1000
            logger.exception(f"[检索异常] type={query.search_type}, 耗时 {metrics.total_time_ms:.2f}ms, 错误: {e}")
            raise
    
    async def _vector_search(self, query: SearchQuery, metrics: SearchMetrics) -> List[SearchResult]:
        """
        向量检索（异步）
        
        流程：
        1. 异步将查询文本向量化
        2. 从 Milvus 检索相似向量
        3. 转换为统一格式返回
        """
        logger.debug(f"[向量检索] 开始处理查询: '{query.query_text[:50]}...'")
        
        # 1. 异步将查询文本向量化
        embed_start = time.perf_counter()
        logger.debug("[向量检索] 步骤1: 调用 EmbeddingService 进行向量化")
        
        embedding_result = await self.embedding_service.embed(query.query_text)
        metrics.embedding_time_ms = (time.perf_counter() - embed_start) * 1000
        
        if not embedding_result.success:
            logger.error(f"[向量检索] 向量化失败: {embedding_result.error}")
            return []
        
        query_vector = embedding_result.embedding
        logger.debug(f"[向量检索] 向量化完成, 维度={len(query_vector)}, 耗时={metrics.embedding_time_ms:.2f}ms")
        
        # 2. 从 Milvus 检索（使用线程池包装同步操作）
        search_start = time.perf_counter()
        logger.debug(f"[向量检索] 步骤2: 调用 Milvus 检索, top_k={query.top_k}")
        
        loop = asyncio.get_event_loop()
        milvus_results = await loop.run_in_executor(
            None,
            lambda: self.vector_store.search(
                query_vector=query_vector,
                top_k=query.top_k,
                document_ids=query.document_ids
            )
        )
        
        metrics.vector_search_time_ms = (time.perf_counter() - search_start) * 1000
        metrics.vector_results_count = len(milvus_results)
        
        logger.info(
            f"[向量检索] Milvus 返回 {len(milvus_results)} 个结果, "
            f"检索耗时 {metrics.vector_search_time_ms:.2f}ms"
        )
        
        # 3. 转换为统一格式
        logger.debug("[向量检索] 步骤3: 转换结果格式")
        results = []
        for i, r in enumerate(milvus_results):
            # VectorStoreService.SearchResult 直接有 chunk_level 字段
            results.append(SearchResult(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                content=r.content,
                score=r.distance,  # Milvus 返回的是 distance
                chunk_level=r.chunk_level,
                metadata={},
                search_type="vector"
            ))
            logger.debug(f"[向量检索] 结果[{i}]: chunk_id={r.chunk_id}, score={r.distance:.4f}")
        
        return results
    
    async def _text_search(self, query: SearchQuery, metrics: SearchMetrics) -> List[SearchResult]:
        """
        文本检索（Elasticsearch）（异步）
        
        使用线程池包装 ES 的同步操作
        """
        logger.debug(f"[文本检索] 开始处理查询: '{query.query_text[:50]}...'")
        
        search_start = time.perf_counter()
        logger.debug(f"[文本检索] 调用 Elasticsearch, top_k={query.top_k}")
        
        loop = asyncio.get_event_loop()
        es_results = await loop.run_in_executor(
            None,
            lambda: self.es_service.search(
                query_text=query.query_text,
                top_k=query.top_k,
                document_ids=query.document_ids
            )
        )
        
        metrics.text_search_time_ms = (time.perf_counter() - search_start) * 1000
        metrics.text_results_count = len(es_results)
        
        logger.info(
            f"[文本检索] ES 返回 {len(es_results)} 个结果, "
            f"检索耗时 {metrics.text_search_time_ms:.2f}ms"
        )
        
        results = []
        for i, r in enumerate(es_results):
            results.append(SearchResult(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                content=r.content,
                score=r.score,
                chunk_level=r.chunk_level,
                metadata={},
                search_type="text"
            ))
            logger.debug(f"[文本检索] 结果[{i}]: chunk_id={r.chunk_id}, score={r.score:.4f}")
        
        return results
    
    async def _hybrid_search(self, query: SearchQuery, metrics: SearchMetrics) -> List[SearchResult]:
        """
        混合检索（向量 + 文本）（异步）
        
        使用 RRF (Reciprocal Rank Fusion) 融合两种检索结果
        """
        logger.info("[混合检索] 开始并发执行向量和文本检索")
        hybrid_start = time.perf_counter()
        
        # 并发执行两种检索
        vector_task = self._vector_search(query, metrics)
        text_task = self._text_search(query, metrics)
        
        logger.debug("[混合检索] 等待向量检索和文本检索完成...")
        vector_results, text_results = await asyncio.gather(
            vector_task, 
            text_task,
            return_exceptions=True
        )
        
        # 处理可能的异常
        if isinstance(vector_results, Exception):
            logger.error(f"[混合检索] 向量检索失败: {vector_results}")
            vector_results = []
        if isinstance(text_results, Exception):
            logger.error(f"[混合检索] 文本检索失败: {text_results}")
            text_results = []
        
        logger.info(
            f"[混合检索] 检索完成: 向量={len(vector_results)} 个, "
            f"文本={len(text_results)} 个"
        )
        
        # RRF 融合
        fusion_start = time.perf_counter()
        logger.debug("[混合检索] 开始 RRF 融合计算")
        
        scores = {}
        
        # 处理向量检索结果
        logger.debug(f"[混合检索] RRF 处理向量结果 (k={self.RRF_K})")
        for rank, r in enumerate(vector_results):
            key = (r.chunk_id, r.document_id)
            if key not in scores:
                scores[key] = {"score": 0, "result": r}
            rrf_score = 1 / (self.RRF_K + rank + 1)
            scores[key]["score"] += rrf_score
            logger.debug(f"[混合检索] 向量结果 rank={rank}, rrf_score={rrf_score:.6f}, key={key}")
        
        # 处理文本检索结果
        logger.debug(f"[混合检索] RRF 处理文本结果 (k={self.RRF_K})")
        for rank, r in enumerate(text_results):
            key = (r.chunk_id, r.document_id)
            if key not in scores:
                scores[key] = {"score": 0, "result": r}
            rrf_score = 1 / (self.RRF_K + rank + 1)
            scores[key]["score"] += rrf_score
            logger.debug(f"[混合检索] 文本结果 rank={rank}, rrf_score={rrf_score:.6f}, key={key}")
        
        # 排序并返回
        sorted_results = sorted(scores.values(), key=lambda x: x["score"], reverse=True)
        
        metrics.fusion_time_ms = (time.perf_counter() - fusion_start) * 1000
        logger.info(
            f"[混合检索] RRF 融合完成: 共 {len(scores)} 个唯一结果, "
            f"融合耗时 {metrics.fusion_time_ms:.2f}ms"
        )
        
        results = []
        for i, item in enumerate(sorted_results[:query.top_k]):
            r = item["result"]
            results.append(SearchResult(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                content=r.content,
                score=item["score"],
                chunk_level=r.chunk_level,
                metadata=r.metadata,
                search_type="hybrid"
            ))
            logger.debug(f"[混合检索] 最终结果[{i}]: chunk_id={r.chunk_id}, final_score={item['score']:.6f}")
        
        return results


# 工厂函数
def create_search_service() -> SearchService:
    """创建 SearchService 实例"""
    return SearchService()
