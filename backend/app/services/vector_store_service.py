"""
向量存储服务 - 封装 Milvus 向量数据库操作

职责：
- 管理 Milvus 集合（Collection）的创建和配置
- 提供向量增删改查接口
- 管理索引创建和搜索参数
- 隔离 Milvus SDK 的具体实现

分层设计：
- 上层（Pipeline）只调用高级接口
- 本层封装所有 Milvus 操作细节

索引选择（万级数据量）：
- 使用 IVF_FLAT 索引，nlist=128
- 兼顾搜索速度和召回率
"""

import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from pymilvus import (
    connections,
    Collection,
    CollectionSchema,
    FieldSchema,
    DataType,
    utility
)
from app.core.config import get_settings

settings = get_settings()

# 配置日志
logger = logging.getLogger(__name__)


@dataclass
class VectorRecord:
    """向量记录"""
    id: str  # Milvus 使用的字符串 ID
    chunk_id: int  # MySQL 中的 chunk ID
    document_id: int
    content: str
    vector: List[float]
    chunk_level: int  # 0=parent, 1=child


@dataclass
class SearchResult:
    """搜索结果"""
    id: str
    chunk_id: int
    document_id: int
    content: str
    distance: float
    chunk_level: int


class VectorStoreService:
    """
    Milvus 向量存储服务
    
    Collection 设计：
    - 名称：rag_chunks（带项目前缀，避免与其他数据混淆）
    - 分区键：document_id（便于按文档删除）
    - 向量维度：1024（bge-large-zh-v1.5）
    
    索引策略：
    - 类型：IVF_FLAT
    - nlist：128（适合万级数据）
    - metric：COSINE（语义相似度）
    """
    
    # Collection 配置
    COLLECTION_NAME = "rag_chunks"
    VECTOR_DIM = 1024
    
    # Milvus 连接配置
    MILVUS_HOST = "localhost"
    MILVUS_PORT = "19530"
    
    # 索引配置
    INDEX_TYPE = "IVF_FLAT"
    METRIC_TYPE = "COSINE"
    NLIST = 128  # 聚类中心数，万级数据用 128
    
    def __init__(self, host: Optional[str] = None, port: Optional[str] = None):
        self.host = host or self.MILVUS_HOST
        self.port = port or self.MILVUS_PORT
        self._collection: Optional[Collection] = None
        self._connect()
    
    def _connect(self):
        """建立 Milvus 连接"""
        try:
            connections.connect(
                alias="default",
                host=self.host,
                port=self.port
            )
        except Exception as e:
            logger.error(f"Milvus connection error: {e}")
            raise
    
    def _get_collection(self) -> Collection:
        """获取 Collection 实例（懒加载）"""
        if self._collection is None:
            if utility.has_collection(self.COLLECTION_NAME):
                self._collection = Collection(self.COLLECTION_NAME)
            else:
                self._collection = self._create_collection()
        return self._collection
    
    def _create_collection(self) -> Collection:
        """
        创建 Collection
        
        Schema 设计：
        - milvus_id: 主键，字符串类型
        - chunk_id: MySQL chunk ID，整数
        - document_id: 文档ID，用于分区删除
        - content: 文本内容
        - vector: 向量数据
        - chunk_level: 层级标记
        """
        fields = [
            FieldSchema(
                name="milvus_id",
                dtype=DataType.VARCHAR,
                max_length=64,
                is_primary=True,
                description="Milvus 主键"
            ),
            FieldSchema(
                name="chunk_id",
                dtype=DataType.INT64,
                description="MySQL Chunk ID"
            ),
            FieldSchema(
                name="document_id",
                dtype=DataType.INT64,
                description="文档ID"
            ),
            FieldSchema(
                name="content",
                dtype=DataType.VARCHAR,
                max_length=65535,
                description="文本内容"
            ),
            FieldSchema(
                name="vector",
                dtype=DataType.FLOAT_VECTOR,
                dim=self.VECTOR_DIM,
                description="向量"
            ),
            FieldSchema(
                name="chunk_level",
                dtype=DataType.INT8,
                description="层级: 0=parent, 1=child"
            )
        ]
        
        schema = CollectionSchema(
            fields=fields,
            description="RAG 项目 Chunk 向量存储"
        )
        
        collection = Collection(
            name=self.COLLECTION_NAME,
            schema=schema
        )
        
        # 创建索引
        self._create_index(collection)
        
        return collection
    
    def _create_index(self, collection: Collection):
        """
        创建向量索引
        
        IVF_FLAT 特点：
        - 基于聚类的近似最近邻搜索
        - nlist=128 适合万级数据
        - 平衡速度和精度
        """
        index_params = {
            "index_type": self.INDEX_TYPE,
            "metric_type": self.METRIC_TYPE,
            "params": {"nlist": self.NLIST}
        }
        
        collection.create_index(
            field_name="vector",
            index_params=index_params
        )
        
        # 加载 Collection 到内存
        collection.load()
    
    def insert(self, records: List[VectorRecord]) -> List[str]:
        """
        插入向量记录
        
        Args:
            records: 向量记录列表
            
        Returns:
            List[str]: 插入的 Milvus ID 列表
        """
        if not records:
            return []
        
        collection = self._get_collection()
        
        # 准备数据
        milvus_ids = [r.id for r in records]
        chunk_ids = [r.chunk_id for r in records]
        document_ids = [r.document_id for r in records]
        contents = [r.content for r in records]
        vectors = [r.vector for r in records]
        chunk_levels = [r.chunk_level for r in records]
        
        # 插入数据
        entities = [
            milvus_ids,
            chunk_ids,
            document_ids,
            contents,
            vectors,
            chunk_levels
        ]
        
        insert_result = collection.insert(entities)
        collection.flush()
        
        return milvus_ids
    
    def delete_by_document(self, document_id: int) -> int:
        """
        按文档ID删除所有相关向量
        
        Args:
            document_id: 文档ID
            
        Returns:
            int: 删除的记录数（实际查询到的数量，Milvus delete 不返回删除计数）
        """
        collection = self._get_collection()
        
        # 先查询获取 milvus_id 列表
        collection.load()
        results = collection.query(
            expr=f"document_id == {document_id}",
            output_fields=["milvus_id"]
        )
        
        if not results:
            logger.debug(f"No vectors found for document_id={document_id}")
            return 0
        
        milvus_ids = [r["milvus_id"] for r in results]
        
        # 删除
        delete_expr = f"milvus_id in {milvus_ids}"
        try:
            collection.delete(delete_expr)
            collection.flush()  # 确保删除操作生效
            logger.info(f"Deleted {len(milvus_ids)} vectors for document_id={document_id}")
            return len(milvus_ids)
        except Exception as e:
            logger.error(f"Failed to delete vectors for document_id={document_id}: {e}")
            return 0
    
    def delete_by_chunk_ids(self, chunk_ids: List[int]) -> int:
        """
        按 Chunk ID 删除向量
        
        Args:
            chunk_ids: Chunk ID 列表
            
        Returns:
            int: 删除的记录数（实际查询到的数量，Milvus delete 不返回删除计数）
        """
        if not chunk_ids:
            return 0
        
        collection = self._get_collection()
        collection.load()
        
        # 先查询确认这些 chunk_id 是否存在
        ids_str = ",".join([str(cid) for cid in chunk_ids])
        expr = f"chunk_id in [{ids_str}]"
        
        try:
            results = collection.query(
                expr=expr,
                output_fields=["chunk_id"]
            )
            
            if not results:
                logger.debug(f"No vectors found for chunk_ids={chunk_ids}")
                return 0
            
            actual_count = len(results)
            
            # 执行删除
            collection.delete(expr)
            collection.flush()  # 确保删除操作生效
            
            logger.info(f"Deleted {actual_count} vectors for {len(chunk_ids)} chunk_ids")
            return actual_count
            
        except Exception as e:
            logger.error(f"Failed to delete vectors for chunk_ids={chunk_ids}: {e}")
            return 0
    
    def search(
        self,
        query_vector: List[float],
        top_k: int = 10,
        document_ids: Optional[List[int]] = None,
        chunk_level: Optional[int] = None
    ) -> List[SearchResult]:
        """
        向量相似度搜索
        
        Args:
            query_vector: 查询向量
            top_k: 返回结果数
            document_ids: 限制搜索的文档ID列表
            chunk_level: 限制搜索的层级
            
        Returns:
            List[SearchResult]: 搜索结果
        """
        collection = self._get_collection()
        collection.load()
        
        # 构建过滤表达式
        expr_parts = []
        if document_ids:
            ids_str = ",".join([str(did) for did in document_ids])
            expr_parts.append(f"document_id in [{ids_str}]")
        if chunk_level is not None:
            expr_parts.append(f"chunk_level == {chunk_level}")
        
        expr = " and ".join(expr_parts) if expr_parts else None
        
        # 搜索参数
        search_params = {
            "metric_type": self.METRIC_TYPE,
            "params": {"nprobe": 16}  # 搜索时检查的聚类数
        }
        
        # 执行搜索
        results = collection.search(
            data=[query_vector],
            anns_field="vector",
            param=search_params,
            limit=top_k,
            expr=expr,
            output_fields=["chunk_id", "document_id", "content", "chunk_level"]
        )
        
        # 解析结果
        search_results = []
        for hits in results:
            for hit in hits:
                search_results.append(SearchResult(
                    id=hit.id,
                    chunk_id=hit.entity.get("chunk_id"),
                    document_id=hit.entity.get("document_id"),
                    content=hit.entity.get("content"),
                    distance=hit.distance,
                    chunk_level=hit.entity.get("chunk_level")
                ))
        
        return search_results
    
    def get_stats(self) -> Dict[str, Any]:
        """获取 Collection 统计信息"""
        collection = self._get_collection()
        collection.load()
        
        return {
            "collection_name": self.COLLECTION_NAME,
            "total_entities": collection.num_entities,
            "vector_dim": self.VECTOR_DIM,
            "index_type": self.INDEX_TYPE,
            "metric_type": self.METRIC_TYPE
        }
    
    def health_check(self) -> bool:
        """检查 Milvus 连接状态"""
        try:
            utility.has_collection(self.COLLECTION_NAME)
            return True
        except Exception:
            return False


# 工厂函数
def create_vector_store_service(
    host: Optional[str] = None,
    port: Optional[str] = None
) -> VectorStoreService:
    """创建 VectorStoreService 实例"""
    return VectorStoreService(host, port)
