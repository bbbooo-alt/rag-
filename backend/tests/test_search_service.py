"""
SearchService 单元测试

测试覆盖：
1. 向量检索
2. 文本检索
3. 混合检索（RRF融合）
4. 异常处理
5. 性能指标收集
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, MagicMock
from typing import List

from app.services.search_service import (
    SearchService,
    SearchQuery,
    SearchResult,
    SearchMetrics,
    create_search_service
)


class TestSearchService:
    """SearchService 测试类"""
    
    @pytest.fixture
    def mock_embedding_service(self):
        """模拟 EmbeddingService"""
        service = Mock()
        service.embed = AsyncMock()
        return service
    
    @pytest.fixture
    def mock_vector_store(self):
        """模拟 VectorStoreService"""
        service = Mock()
        service.search_vectors = Mock()
        return service
    
    @pytest.fixture
    def mock_es_service(self):
        """模拟 ElasticsearchService"""
        service = Mock()
        service.search = Mock()
        return service
    
    @pytest.fixture
    def search_service(self, mock_embedding_service, mock_vector_store, mock_es_service):
        """创建带 mock 依赖的 SearchService"""
        return SearchService(
            embedding_service=mock_embedding_service,
            vector_store=mock_vector_store,
            es_service=mock_es_service
        )
    
    @pytest.fixture
    def sample_vector_results(self):
        """示例向量检索结果 - 模拟 VectorStoreService.SearchResult"""
        return [
            Mock(
                chunk_id=1,
                document_id=101,
                content="向量结果1",
                distance=0.95,
                chunk_level=0
            ),
            Mock(
                chunk_id=2,
                document_id=101,
                content="向量结果2",
                distance=0.85,
                chunk_level=1
            ),
            Mock(
                chunk_id=3,
                document_id=102,
                content="向量结果3",
                distance=0.75,
                chunk_level=0
            )
        ]
    
    @pytest.fixture
    def sample_es_results(self):
        """示例 ES 检索结果"""
        from app.services.elasticsearch_service import SearchResult as ESSearchResult
        return [
            ESSearchResult(
                es_id="es_2",
                chunk_id=2,
                document_id=101,
                content="文本结果1",
                score=0.90,
                highlight=None,
                chunk_level=1
            ),
            ESSearchResult(
                es_id="es_4",
                chunk_id=4,
                document_id=103,
                content="文本结果2",
                score=0.80,
                highlight=None,
                chunk_level=0
            ),
            ESSearchResult(
                es_id="es_1",
                chunk_id=1,
                document_id=101,
                content="文本结果3",
                score=0.70,
                highlight=None,
                chunk_level=0
            )
        ]
    
    @pytest.fixture
    def mock_embedding_result(self):
        """模拟向量化结果"""
        result = Mock()
        result.success = True
        result.embedding = [0.1] * 1024  # 1024维向量
        result.error = None
        return result
    
    class TestVectorSearch:
        """向量检索测试"""
        
        @pytest.mark.asyncio
        async def test_vector_search_success(
            self, search_service, mock_embedding_service, mock_vector_store,
            sample_vector_results, mock_embedding_result
        ):
            """测试向量检索成功"""
            # 配置 mock
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = sample_vector_results
            
            # 执行检索
            query = SearchQuery(query_text="测试查询", search_type="vector", top_k=3)
            results, metrics = await search_service.search(query)
            
            # 验证
            assert len(results) == 3
            assert metrics.vector_results_count == 3
            assert metrics.embedding_time_ms > 0
            assert metrics.vector_search_time_ms > 0
            assert results[0].chunk_id == 1
            assert results[0].score == 0.95
            assert results[0].search_type == "vector"
            
            # 验证调用
            mock_embedding_service.embed.assert_called_once_with("测试查询")
            mock_vector_store.search.assert_called_once()
        
        @pytest.mark.asyncio
        async def test_vector_search_embedding_failure(
            self, search_service, mock_embedding_service
        ):
            """测试向量化失败"""
            # 配置 mock - 向量化失败
            mock_embedding_result = Mock()
            mock_embedding_result.success = False
            mock_embedding_result.error = "模型加载失败"
            mock_embedding_service.embed.return_value = mock_embedding_result
            
            # 执行检索
            query = SearchQuery(query_text="测试查询", search_type="vector")
            results, metrics = await search_service.search(query)
            
            # 验证返回空结果
            assert len(results) == 0
            assert metrics.vector_results_count == 0
        
        @pytest.mark.asyncio
        async def test_vector_search_with_document_filter(
            self, search_service, mock_embedding_service, mock_vector_store,
            sample_vector_results, mock_embedding_result
        ):
            """测试带文档过滤的向量检索"""
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = sample_vector_results
            
            # 执行带过滤的检索
            query = SearchQuery(
                query_text="测试查询",
                search_type="vector",
                document_ids=[101, 102],
                top_k=5
            )
            results, metrics = await search_service.search(query)
            
            # 验证调用参数
            call_kwargs = mock_vector_store.search.call_args[1]
            assert call_kwargs["document_ids"] == [101, 102]
            assert call_kwargs["top_k"] == 5
        
        @pytest.mark.asyncio
        async def test_vector_search_chunk_level_from_result(
            self, search_service, mock_embedding_service, mock_vector_store,
            mock_embedding_result
        ):
            """测试从 VectorStore 结果获取 chunk_level"""
            # 配置带不同 chunk_level 的结果
            mock_vector_store.search.return_value = [
                Mock(
                    chunk_id=1,
                    document_id=101,
                    content="内容1",
                    distance=0.9,
                    chunk_level=2
                ),
                Mock(
                    chunk_id=2,
                    document_id=102,
                    content="内容2",
                    distance=0.8,
                    chunk_level=0
                )
            ]
            mock_embedding_service.embed.return_value = mock_embedding_result
            
            query = SearchQuery(query_text="测试", search_type="vector")
            results, _ = await search_service.search(query)
            
            # 验证 chunk_level 正确提取
            assert results[0].chunk_level == 2
            assert results[1].chunk_level == 0
    
    class TestTextSearch:
        """文本检索测试"""
        
        @pytest.mark.asyncio
        async def test_text_search_success(
            self, search_service, mock_es_service, sample_es_results
        ):
            """测试文本检索成功"""
            mock_es_service.search.return_value = sample_es_results
            
            query = SearchQuery(query_text="测试查询", search_type="text", top_k=3)
            results, metrics = await search_service.search(query)
            
            # 验证
            assert len(results) == 3
            assert metrics.text_results_count == 3
            assert metrics.text_search_time_ms > 0
            assert results[0].search_type == "text"
            
            # 验证调用
            mock_es_service.search.assert_called_once_with(
                query_text="测试查询",
                top_k=3,
                document_ids=None
            )
        
        @pytest.mark.asyncio
        async def test_text_search_empty_results(
            self, search_service, mock_es_service
        ):
            """测试文本检索无结果"""
            mock_es_service.search.return_value = []
            
            query = SearchQuery(query_text="不存在的内容", search_type="text")
            results, metrics = await search_service.search(query)
            
            assert len(results) == 0
            assert metrics.text_results_count == 0
    
    class TestHybridSearch:
        """混合检索测试"""
        
        @pytest.mark.asyncio
        async def test_hybrid_search_rrf_fusion(
            self, search_service, mock_embedding_service, mock_vector_store,
            mock_es_service, sample_vector_results, sample_es_results,
            mock_embedding_result
        ):
            """测试 RRF 融合算法"""
            # 配置 mock
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = sample_vector_results
            mock_es_service.search.return_value = sample_es_results
            
            # 执行混合检索
            query = SearchQuery(query_text="测试查询", search_type="hybrid", top_k=5)
            results, metrics = await search_service.search(query)
            
            # 验证结果
            assert len(results) <= 5
            assert metrics.vector_results_count == 3
            assert metrics.text_results_count == 3
            assert metrics.fusion_time_ms > 0
            
            # 验证所有结果都是 hybrid 类型
            for r in results:
                assert r.search_type == "hybrid"
            
            # 验证 RRF 分数计算（chunk_id=2 在两种检索中都出现，应该排名更高）
            chunk_2_result = next((r for r in results if r.chunk_id == 2), None)
            if chunk_2_result:
                # chunk_id=2 在向量检索中 rank=1，在文本检索中 rank=0
                # RRF score = 1/(60+1+1) + 1/(60+0+1) = 1/62 + 1/61 ≈ 0.0325
                expected_score = 1/62 + 1/61
                assert abs(chunk_2_result.score - expected_score) < 0.0001
        
        @pytest.mark.asyncio
        async def test_hybrid_search_vector_failure(
            self, search_service, mock_embedding_service, mock_es_service,
            sample_es_results
        ):
            """测试混合检索时向量检索失败"""
            # 配置 mock - 向量化失败
            mock_embedding_result = Mock()
            mock_embedding_result.success = False
            mock_embedding_result.error = "服务不可用"
            mock_embedding_service.embed.return_value = mock_embedding_result
            
            mock_es_service.search.return_value = sample_es_results
            
            query = SearchQuery(query_text="测试", search_type="hybrid")
            results, metrics = await search_service.search(query)
            
            # 应该只返回文本检索结果
            assert len(results) == 3
            assert metrics.vector_results_count == 0
            assert metrics.text_results_count == 3
        
        @pytest.mark.asyncio
        async def test_hybrid_search_both_failure(
            self, search_service, mock_embedding_service, mock_es_service
        ):
            """测试混合检索时两者都失败"""
            mock_embedding_result = Mock()
            mock_embedding_result.success = False
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_es_service.search.return_value = []
            
            query = SearchQuery(query_text="测试", search_type="hybrid")
            results, metrics = await search_service.search(query)
            
            assert len(results) == 0
    
    class TestEdgeCases:
        """边界情况测试"""
        
        @pytest.mark.asyncio
        async def test_unknown_search_type(self, search_service):
            """测试未知的检索类型"""
            query = SearchQuery(query_text="测试", search_type="unknown")
            
            with pytest.raises(ValueError, match="Unknown search type"):
                await search_service.search(query)
        
        @pytest.mark.asyncio
        async def test_empty_query(self, search_service, mock_embedding_service,
                                   mock_vector_store, mock_embedding_result):
            """测试空查询"""
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = []
            
            query = SearchQuery(query_text="", search_type="vector")
            results, metrics = await search_service.search(query)
            
            assert len(results) == 0
        
        @pytest.mark.asyncio
        async def test_long_query(self, search_service, mock_embedding_service,
                                  mock_vector_store, mock_embedding_result):
            """测试长查询（日志截断）"""
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = []
            
            long_query = "这是一个非常长的查询文本" * 50
            query = SearchQuery(query_text=long_query, search_type="vector")
            results, _ = await search_service.search(query)
            
            # 验证正常执行，不抛出异常
            assert len(results) == 0
        
        @pytest.mark.asyncio
        async def test_top_k_zero(self, search_service, mock_embedding_service,
                                  mock_vector_store, sample_vector_results,
                                  mock_embedding_result):
            """测试 top_k=0 - 实际行为是返回所有结果（Milvus不限制），但会被slice"""
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = sample_vector_results
            
            query = SearchQuery(query_text="测试", search_type="vector", top_k=0)
            results, _ = await search_service.search(query)
            
            # top_k=0 时，Milvus 返回所有结果，但不会被限制
            # 实际行为取决于 vector_store.search 的实现
            assert len(results) == len(sample_vector_results)
    
    class TestMetrics:
        """性能指标测试"""
        
        @pytest.mark.asyncio
        async def test_metrics_collected(
            self, search_service, mock_embedding_service, mock_vector_store,
            mock_es_service, sample_vector_results, sample_es_results,
            mock_embedding_result
        ):
            """测试性能指标收集"""
            mock_embedding_service.embed.return_value = mock_embedding_result
            mock_vector_store.search.return_value = sample_vector_results
            mock_es_service.search.return_value = sample_es_results
            
            query = SearchQuery(query_text="测试", search_type="hybrid", top_k=2)
            results, metrics = await search_service.search(query)
            
            # 验证所有指标都被收集
            assert metrics.total_time_ms > 0
            assert metrics.embedding_time_ms > 0
            assert metrics.vector_search_time_ms > 0
            assert metrics.text_search_time_ms > 0
            assert metrics.fusion_time_ms >= 0
            assert metrics.vector_results_count == 3
            assert metrics.text_results_count == 3
            assert metrics.final_results_count == 2
            
            # 验证总时间包含各部分
            assert metrics.total_time_ms >= metrics.embedding_time_ms
    
    class TestFactory:
        """工厂函数测试"""
        
        def test_create_search_service(self):
            """测试工厂函数创建实例"""
            # 注意：这会创建真实的依赖，可能需要环境配置
            # 在实际测试中可能需要 mock
            pass  # 跳过，因为需要真实依赖


class TestSearchResultDataclass:
    """SearchResult 数据类测试"""
    
    def test_search_result_creation(self):
        """测试 SearchResult 创建"""
        result = SearchResult(
            chunk_id=1,
            document_id=101,
            content="测试内容",
            score=0.95,
            chunk_level=0,
            metadata={"key": "value"},
            search_type="vector"
        )
        
        assert result.chunk_id == 1
        assert result.document_id == 101
        assert result.content == "测试内容"
        assert result.score == 0.95
        assert result.chunk_level == 0
        assert result.metadata == {"key": "value"}
        assert result.search_type == "vector"


class TestSearchQueryDataclass:
    """SearchQuery 数据类测试"""
    
    def test_search_query_defaults(self):
        """测试 SearchQuery 默认值"""
        query = SearchQuery(query_text="测试")
        
        assert query.query_text == "测试"
        assert query.top_k == 5  # 默认值
        assert query.document_ids is None  # 默认值
        assert query.search_type == "vector"  # 默认值
    
    def test_search_query_custom(self):
        """测试 SearchQuery 自定义值"""
        query = SearchQuery(
            query_text="测试",
            top_k=10,
            document_ids=[1, 2, 3],
            search_type="hybrid"
        )
        
        assert query.top_k == 10
        assert query.document_ids == [1, 2, 3]
        assert query.search_type == "hybrid"


class TestSearchMetricsDataclass:
    """SearchMetrics 数据类测试"""
    
    def test_metrics_defaults(self):
        """测试 SearchMetrics 默认值"""
        metrics = SearchMetrics()
        
        assert metrics.total_time_ms == 0.0
        assert metrics.embedding_time_ms == 0.0
        assert metrics.vector_search_time_ms == 0.0
        assert metrics.text_search_time_ms == 0.0
        assert metrics.fusion_time_ms == 0.0
        assert metrics.vector_results_count == 0
        assert metrics.text_results_count == 0
        assert metrics.final_results_count == 0
    
    def test_metrics_custom(self):
        """测试 SearchMetrics 自定义值"""
        metrics = SearchMetrics(
            total_time_ms=100.0,
            embedding_time_ms=50.0,
            vector_results_count=10
        )
        
        assert metrics.total_time_ms == 100.0
        assert metrics.embedding_time_ms == 50.0
        assert metrics.vector_results_count == 10


# 运行测试的辅助函数
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
