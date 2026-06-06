"""
检索 API 路由

提供：
- POST /api/search - 执行检索
- GET /api/search/types - 获取支持的检索类型
"""

import asyncio
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.search_service import SearchService, SearchQuery, create_search_service


router = APIRouter()


class SearchRequest(BaseModel):
    """检索请求"""
    query: str
    top_k: int = 5
    document_ids: Optional[List[int]] = None
    search_type: str = "vector"  # "vector" | "text" | "hybrid"


class SearchResultItem(BaseModel):
    """检索结果项"""
    chunk_id: int
    document_id: int
    content: str
    score: float
    chunk_level: int
    metadata: dict
    search_type: str


class SearchMetricsItem(BaseModel):
    """检索性能指标"""
    total_time_ms: float
    embedding_time_ms: float
    vector_search_time_ms: float
    text_search_time_ms: float
    fusion_time_ms: float
    vector_results_count: int
    text_results_count: int
    final_results_count: int


class SearchResponse(BaseModel):
    """检索响应"""
    query: str
    total: int
    results: List[SearchResultItem]
    search_type: str
    metrics: SearchMetricsItem


@router.post("", response_model=SearchResponse)
async def search_documents(
    request: SearchRequest,
    db: Session = Depends(get_db)
):
    """
    执行文档检索
    
    支持三种检索模式：
    - vector: 向量检索（默认）
    - text: 全文检索
    - hybrid: 混合检索
    """
    try:
        search_service = create_search_service()
        
        query = SearchQuery(
            query_text=request.query,
            top_k=request.top_k,
            document_ids=request.document_ids,
            search_type=request.search_type
        )
        
        results, metrics = await search_service.search(query)
        
        return SearchResponse(
            query=request.query,
            total=len(results),
            results=[
                SearchResultItem(
                    chunk_id=r.chunk_id,
                    document_id=r.document_id,
                    content=r.content,
                    score=r.score,
                    chunk_level=r.chunk_level,
                    metadata=r.metadata,
                    search_type=r.search_type
                )
                for r in results
            ],
            search_type=request.search_type,
            metrics=SearchMetricsItem(
                total_time_ms=metrics.total_time_ms,
                embedding_time_ms=metrics.embedding_time_ms,
                vector_search_time_ms=metrics.vector_search_time_ms,
                text_search_time_ms=metrics.text_search_time_ms,
                fusion_time_ms=metrics.fusion_time_ms,
                vector_results_count=metrics.vector_results_count,
                text_results_count=metrics.text_results_count,
                final_results_count=metrics.final_results_count
            )
        )
        
    except Exception as e:
        raise HTTPException(500, f"检索失败: {str(e)}")


@router.get("/types")
def get_search_types():
    """获取支持的检索类型"""
    return {
        "types": [
            {"id": "vector", "name": "向量检索", "description": "基于语义相似度的检索"},
            {"id": "text", "name": "全文检索", "description": "基于关键词的检索"},
            {"id": "hybrid", "name": "混合检索", "description": "结合向量和全文检索"}
        ]
    }
