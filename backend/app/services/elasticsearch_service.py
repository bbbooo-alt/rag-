"""
Elasticsearch 服务 - 封装全文索引和搜索逻辑

职责：
- 管理 Elasticsearch 索引的创建和配置
- 提供文档索引、搜索、删除接口
- 配置中文分词器（IK 或 standard）
- 隔离 Elasticsearch SDK 的具体实现

分层设计：
- 上层（Pipeline）只调用高级接口
- 本层封装所有 ES 操作细节

索引设计：
- 名称：rag_chunks（带项目前缀，避免数据混淆）
- 分词器：使用 standard + 自定义中文支持
- 字段：content（text，全文搜索）、metadata（keyword）
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk

# 配置日志
logger = logging.getLogger(__name__)


@dataclass
class IndexRecord:
    """索引记录"""
    es_id: str  # Elasticsearch 文档 ID
    chunk_id: int  # MySQL chunk ID
    document_id: int
    content: str
    chunk_level: int
    metadata: Dict[str, Any]


@dataclass
class SearchResult:
    """搜索结果"""
    es_id: str
    chunk_id: int
    document_id: int
    content: str
    score: float
    highlight: Optional[str]
    chunk_level: int


class ElasticsearchService:
    """
    Elasticsearch 全文索引服务
    
    索引设计：
    - 名称：rag_chunks（带项目前缀隔离）
    - 分片：1个（单机部署）
    - 副本：0个（开发环境）
    - 分词器：standard + icu_tokenizer（中文支持）
    
    字段映射：
    - content: text（全文搜索，分词）
    - content.keyword: keyword（精确匹配）
    - chunk_id: integer
    - document_id: integer
    - chunk_level: byte
    - metadata: object
    """
    
    # 索引配置
    INDEX_NAME = "rag_chunks"
    
    # ES 连接配置
    ES_HOST = "http://localhost:9200"
    
    # 批量处理配置
    BATCH_SIZE = 100
    
    def __init__(self, hosts: Optional[List[str]] = None):
        """初始化 ES 客户端"""
        self.hosts = hosts or [self.ES_HOST]
        self.client = Elasticsearch(self.hosts)
        self._ensure_index()
    
    def _ensure_index(self):
        """确保索引存在，不存在则创建"""
        if not self.client.indices.exists(index=self.INDEX_NAME):
            self._create_index()
    
    def _create_index(self):
        """
        创建索引并配置映射
        
        映射设计：
        - content: text 类型，支持全文搜索
        - content.keyword: 子字段，支持精确匹配和聚合
        - 其他字段：keyword 或适当数值类型
        """
        settings = {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {
                "analyzer": {
                    "default": {
                        "type": "standard"
                    },
                    "chinese_analyzer": {
                        "type": "custom",
                        "tokenizer": "standard",
                        "filter": ["lowercase"]
                    }
                }
            }
        }
        
        mappings = {
            "properties": {
                "content": {
                    "type": "text",
                    "analyzer": "standard",
                    "fields": {
                        "keyword": {
                            "type": "keyword",
                            "ignore_above": 32766
                        }
                    }
                },
                "chunk_id": {
                    "type": "integer"
                },
                "document_id": {
                    "type": "integer"
                },
                "chunk_level": {
                    "type": "byte"
                },
                "metadata": {
                    "type": "object",
                    "enabled": True
                },
                "indexed_at": {
                    "type": "date"
                }
            }
        }
        
        self.client.indices.create(
            index=self.INDEX_NAME,
            settings=settings,
            mappings=mappings
        )
    
    def index_document(self, record: IndexRecord) -> bool:
        """
        索引单个文档
        
        Args:
            record: 索引记录
            
        Returns:
            bool: 是否成功
        """
        try:
            doc = {
                "content": record.content,
                "chunk_id": record.chunk_id,
                "document_id": record.document_id,
                "chunk_level": record.chunk_level,
                "metadata": record.metadata,
                "indexed_at": datetime.utcnow().isoformat() + "Z"  # ISO 8601 格式 UTC 时间
            }
            
            self.client.index(
                index=self.INDEX_NAME,
                id=record.es_id,
                document=doc
            )
            return True
        except Exception as e:
            logger.error(f"Index document error: {e}")
            return False
    
    def index_documents(self, records: List[IndexRecord]) -> int:
        """
        批量索引文档
        
        Args:
            records: 索引记录列表
            
        Returns:
            int: 成功索引的数量
        """
        if not records:
            return 0
        
        actions = []
        # 批量索引使用统一的时间戳
        current_time = datetime.utcnow().isoformat() + "Z"
        for record in records:
            action = {
                "_index": self.INDEX_NAME,
                "_id": record.es_id,
                "_source": {
                    "content": record.content,
                    "chunk_id": record.chunk_id,
                    "document_id": record.document_id,
                    "chunk_level": record.chunk_level,
                    "metadata": record.metadata,
                    "indexed_at": current_time  # ISO 8601 格式 UTC 时间
                }
            }
            actions.append(action)
        
        try:
            success, errors = bulk(
                self.client,
                actions,
                chunk_size=self.BATCH_SIZE,
                raise_on_error=False
            )
            return success
        except Exception as e:
            logger.error(f"Bulk index error: {e}")
            return 0
    
    def delete_by_document(self, document_id: int) -> int:
        """
        按文档ID删除所有相关索引
        
        Args:
            document_id: 文档ID
            
        Returns:
            int: 删除的文档数
        """
        try:
            query = {
                "query": {
                    "term": {
                        "document_id": document_id
                    }
                }
            }
            
            result = self.client.delete_by_query(
                index=self.INDEX_NAME,
                body=query
            )
            return result.get("deleted", 0)
        except Exception as e:
            logger.error(f"Delete by document error: {e}")
            return 0
    
    def delete_by_chunk_ids(self, chunk_ids: List[int]) -> int:
        """
        按 Chunk ID 删除索引
        
        Args:
            chunk_ids: Chunk ID 列表
            
        Returns:
            int: 删除的文档数
        """
        if not chunk_ids:
            return 0
        
        try:
            query = {
                "query": {
                    "terms": {
                        "chunk_id": chunk_ids
                    }
                }
            }
            
            result = self.client.delete_by_query(
                index=self.INDEX_NAME,
                body=query
            )
            return result.get("deleted", 0)
        except Exception as e:
            logger.error(f"Delete by chunk ids error: {e}")
            return 0
    
    def search(
        self,
        query_text: str,
        top_k: int = 10,
        document_ids: Optional[List[int]] = None,
        chunk_level: Optional[int] = None,
        highlight: bool = True
    ) -> List[SearchResult]:
        """
        全文搜索
        
        Args:
            query_text: 搜索文本
            top_k: 返回结果数
            document_ids: 限制搜索的文档ID列表
            chunk_level: 限制搜索的层级
            highlight: 是否返回高亮片段
            
        Returns:
            List[SearchResult]: 搜索结果
        """
        # 构建 must 条件
        must_conditions = [
            {
                "multi_match": {
                    "query": query_text,
                    "fields": ["content^2", "content.keyword"],
                    "type": "best_fields"
                }
            }
        ]
        
        # 构建 filter 条件
        filter_conditions = []
        if document_ids:
            filter_conditions.append({
                "terms": {"document_id": document_ids}
            })
        if chunk_level is not None:
            filter_conditions.append({
                "term": {"chunk_level": chunk_level}
            })
        
        # 构建查询
        search_body = {
            "query": {
                "bool": {
                    "must": must_conditions,
                    "filter": filter_conditions
                }
            },
            "size": top_k,
            "sort": [{"_score": "desc"}]
        }
        
        # 添加高亮
        if highlight:
            search_body["highlight"] = {
                "fields": {
                    "content": {
                        "fragment_size": 150,
                        "number_of_fragments": 1,
                        "pre_tags": ["<mark>"],
                        "post_tags": ["</mark>"]
                    }
                }
            }
        
        try:
            response = self.client.search(
                index=self.INDEX_NAME,
                body=search_body
            )
            
            results = []
            for hit in response["hits"]["hits"]:
                highlight_text = None
                if highlight and "highlight" in hit:
                    highlight_text = hit["highlight"].get("content", [None])[0]
                
                source = hit["_source"]
                results.append(SearchResult(
                    es_id=hit["_id"],
                    chunk_id=source.get("chunk_id"),
                    document_id=source.get("document_id"),
                    content=source.get("content"),
                    score=hit["_score"],
                    highlight=highlight_text,
                    chunk_level=source.get("chunk_level")
                ))
            
            return results
            
        except Exception as e:
            logger.error(f"Search error: {e}")
            return []
    
    def get_stats(self) -> Dict[str, Any]:
        """获取索引统计信息"""
        try:
            stats = self.client.indices.stats(index=self.INDEX_NAME)
            count = self.client.count(index=self.INDEX_NAME)
            
            return {
                "index_name": self.INDEX_NAME,
                "total_docs": count["count"],
                "index_size": stats["indices"][self.INDEX_NAME]["total"]["store"]["size_in_bytes"]
            }
        except Exception as e:
            logger.error(f"Get stats error: {e}")
            return {"index_name": self.INDEX_NAME, "total_docs": 0, "index_size": 0}
    
    def health_check(self) -> bool:
        """检查 ES 连接状态"""
        try:
            return self.client.ping()
        except Exception:
            return False


# 工厂函数
def create_elasticsearch_service(hosts: Optional[List[str]] = None) -> ElasticsearchService:
    """创建 ElasticsearchService 实例"""
    return ElasticsearchService(hosts)
