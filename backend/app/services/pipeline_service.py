"""
文档处理流水线服务

实现分层架构，主流程只调用方法，不直接实现逻辑。
每个步骤的实现在独立的服务中，修改实现不影响主流程。

处理流程：
1. 文件上传/保存 (FileService)
2. 文档解析/转换 (ConverterService) 
3. 文档清洗 (CleanerService)
4. 文档切分 (ChunkService)
5. 数据持久化 (Repository)
6. 向量化 (EmbeddingService + VectorStoreService)
"""
import os
import uuid
from typing import Optional, Callable, Dict, Any, List
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.services.file_service import FileService
from app.services.converter_service import ConverterService
from app.services.cleaner_service import CleanerService
from app.services.chunk_service import ChunkService, ChunkConfig
from app.services.embedding_service import EmbeddingService, create_embedding_service
from app.services.vector_store_service import VectorStoreService, VectorRecord, create_vector_store_service
from app.services.elasticsearch_service import ElasticsearchService, IndexRecord, create_elasticsearch_service
from app.models.document import Document
from app.models.chunk import Chunk
from app.models.task import Task
from app.tasks.embedding_task import process_document_embedding, delete_document_vectors_task
from app.tasks.indexing_task import process_document_indexing, delete_document_index_task


@dataclass
class ProcessingResult:
    """处理结果"""
    success: bool
    document_id: Optional[int] = None
    message: str = ""
    error: Optional[str] = None
    stats: Optional[Dict[str, Any]] = None


class DocumentRepository:
    """
    文档数据访问层
    封装所有数据库操作，便于替换存储实现
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_document(
        self,
        original_name: str,
        stored_name: str,
        original_path: str,
        markdown_path: str,
        file_size: int,
        file_type: str
    ) -> Document:
        """创建文档记录"""
        doc = Document(
            original_name=original_name,
            stored_name=stored_name,
            original_path=original_path,
            markdown_path=markdown_path,
            file_size=file_size,
            file_type=file_type,
            status="converting"
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc
    
    def update_status(self, doc_id: int, status: str) -> None:
        """更新文档状态"""
        doc = self.db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.status = status
            self.db.commit()
    
    def save_chunks(self, doc_id: int, chunk_data_list: List[Any]) -> List[Chunk]:
        """
        保存 chunks 到数据库
        
        建立父子关系：
        1. 先保存所有 Parent chunks，获取它们的 ID
        2. 再保存 Child chunks，关联到 Parent
        
        Returns:
            List[Chunk]: 保存后的 Chunk 对象列表
        """
        from app.services.chunk_service import ChunkData
        
        # 分离 Parent 和 Child
        parents = [c for c in chunk_data_list if c.chunk_level == 0]
        children = [c for c in chunk_data_list if c.chunk_level == 1]
        
        saved_chunks = []
        
        # 保存 Parent chunks
        parent_db_map = {}  # order -> db_id
        for parent_data in parents:
            chunk = Chunk(
                document_id=doc_id,
                parent_id=None,
                chunk_level=0,
                content=parent_data.content,
                char_count=parent_data.char_count,
                chunk_order=parent_data.chunk_order,
                start_pos=parent_data.start_pos,
                end_pos=parent_data.end_pos,
                meta_info=parent_data.metadata,
                vector_status=0  # 未生成向量
            )
            self.db.add(chunk)
            self.db.flush()  # 获取 ID
            parent_db_map[parent_data.chunk_order] = chunk.id
            saved_chunks.append(chunk)
        
        # 保存 Child chunks
        for child_data in children:
            # 找到对应的 Parent ID
            parent_order = child_data.metadata.get("parent_order", 0)
            parent_id = parent_db_map.get(parent_order)
            
            chunk = Chunk(
                document_id=doc_id,
                parent_id=parent_id,
                chunk_level=1,
                content=child_data.content,
                char_count=child_data.char_count,
                chunk_order=child_data.chunk_order,
                start_pos=child_data.start_pos,
                end_pos=child_data.end_pos,
                meta_info=child_data.metadata,
                vector_status=0  # 未生成向量
            )
            self.db.add(chunk)
            self.db.flush()
            saved_chunks.append(chunk)
        
        self.db.commit()
        return saved_chunks
    
    def update_chunk_vector_status(
        self, 
        chunk_id: int, 
        milvus_id: str, 
        status: int = 1
    ) -> None:
        """更新 Chunk 的向量状态"""
        chunk = self.db.query(Chunk).filter(Chunk.id == chunk_id).first()
        if chunk:
            chunk.milvus_id = milvus_id
            chunk.vector_status = status
            self.db.commit()
    
    def update_chunk_index_status(
        self,
        chunk_id: int,
        es_id: str,
        status: int = 1
    ) -> None:
        """更新 Chunk 的索引状态"""
        chunk = self.db.query(Chunk).filter(Chunk.id == chunk_id).first()
        if chunk:
            chunk.es_id = es_id
            chunk.index_status = status
            self.db.commit()
    
    def get_chunks_by_document(self, doc_id: int) -> List[Chunk]:
        """获取文档的所有 chunks"""
        return self.db.query(Chunk).filter(Chunk.document_id == doc_id).all()
    
    def delete_document_chunks(self, doc_id: int) -> List[int]:
        """
        删除文档的所有 chunks
        
        Returns:
            List[int]: 被删除的 chunk IDs
        """
        chunks = self.db.query(Chunk).filter(Chunk.document_id == doc_id).all()
        chunk_ids = [c.id for c in chunks]
        self.db.query(Chunk).filter(Chunk.document_id == doc_id).delete()
        self.db.commit()
        return chunk_ids


class VectorizationPipeline:
    """
    向量化流水线
    
    职责：
    - 协调 EmbeddingService 和 VectorStoreService
    - 批量处理 chunks 的向量化
    - 管理向量化状态
    
    分层设计：
    - 上层调用本流水线，不关心具体实现
    - 本层委托给 EmbeddingService 和 VectorStoreService
    """
    
    def __init__(
        self,
        db: Session,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store_service: Optional[VectorStoreService] = None
    ):
        self.db = db
        self.repository = DocumentRepository(db)
        
        # 向量化服务
        self.embedding_service = embedding_service or create_embedding_service()
        self.vector_store = vector_store_service or create_vector_store_service()
    
    async def vectorize_document_chunks(
        self, 
        doc_id: int,
        progress_callback: Optional[Callable[[str, int], None]] = None
    ) -> Dict[str, Any]:
        """
        为文档的所有 chunks 生成向量
        
        Args:
            doc_id: 文档ID
            progress_callback: 进度回调
            
        Returns:
            Dict: 向量化统计信息
        """
        def notify(step: str, percent: int):
            if progress_callback:
                progress_callback(step, percent)
        
        # 获取所有未向量化的 chunks
        notify("loading_chunks", 0)
        chunks = self.repository.get_chunks_by_document(doc_id)
        
        if not chunks:
            return {"success": True, "total": 0, "success_count": 0, "failed_count": 0}
        
        # 过滤出需要向量化的 chunks（子块优先）
        chunks_to_vectorize = [c for c in chunks if c.vector_status == 0]
        total = len(chunks_to_vectorize)
        
        if total == 0:
            return {"success": True, "total": 0, "success_count": 0, "failed_count": 0}
        
        notify("embedding", 10)
        
        # 批量向量化
        texts = [c.content for c in chunks_to_vectorize]
        embedding_results = await self.embedding_service.embed_batch(texts)
        
        notify("storing_vectors", 50)
        
        # 准备向量记录
        vector_records = []
        success_chunks = []
        
        for i, (chunk, embed_result) in enumerate(zip(chunks_to_vectorize, embedding_results)):
            if embed_result.success and embed_result.embedding:
                milvus_id = f"chunk_{chunk.id}_{uuid.uuid4().hex[:8]}"
                
                vector_records.append(VectorRecord(
                    id=milvus_id,
                    chunk_id=chunk.id,
                    document_id=doc_id,
                    content=chunk.content[:1000],  # 限制长度
                    vector=embed_result.embedding,
                    chunk_level=chunk.chunk_level
                ))
                
                success_chunks.append((chunk.id, milvus_id))
            else:
                # 标记为失败
                self.repository.update_chunk_vector_status(
                    chunk.id, "", 2  # 2=失败
                )
        
        # 批量插入 Milvus
        if vector_records:
            milvus_ids = self.vector_store.insert(vector_records)
            
            # 更新 MySQL 状态
            for chunk_id, milvus_id in success_chunks:
                self.repository.update_chunk_vector_status(chunk_id, milvus_id, 1)
        
        notify("completed", 100)
        
        success_count = len(success_chunks)
        failed_count = total - success_count
        
        return {
            "success": True,
            "total": total,
            "success_count": success_count,
            "failed_count": failed_count
        }
    
    async def delete_document_vectors(self, doc_id: int) -> int:
        """
        删除文档的所有向量
        
        Args:
            doc_id: 文档ID
            
        Returns:
            int: 删除的向量数量
        """
        # 从 Milvus 删除
        deleted_count = self.vector_store.delete_by_document(doc_id)
        return deleted_count


class TextIndexPipeline:
    """
    全文索引流水线
    
    职责：
    - 协调 ElasticsearchService 建立倒排索引
    - 批量处理 chunks 的索引
    - 管理索引状态
    
    分层设计：
    - 上层调用本流水线，不关心具体实现
    - 本层委托给 ElasticsearchService
    """
    
    def __init__(
        self,
        db: Session,
        es_service: Optional[ElasticsearchService] = None
    ):
        self.db = db
        self.repository = DocumentRepository(db)
        
        # ES 服务
        self.es_service = es_service or create_elasticsearch_service()
    
    def index_document_chunks(
        self,
        doc_id: int,
        progress_callback: Optional[Callable[[str, int], None]] = None
    ) -> Dict[str, Any]:
        """
        为文档的所有 chunks 建立全文索引
        
        Args:
            doc_id: 文档ID
            progress_callback: 进度回调
            
        Returns:
            Dict: 索引统计信息
        """
        def notify(step: str, percent: int):
            if progress_callback:
                progress_callback(step, percent)
        
        # 获取所有 chunks
        notify("loading_chunks", 0)
        chunks = self.repository.get_chunks_by_document(doc_id)
        
        if not chunks:
            return {"success": True, "total": 0, "success_count": 0, "failed_count": 0}
        
        # 过滤出需要索引的 chunks
        chunks_to_index = [c for c in chunks if c.index_status == 0]
        total = len(chunks_to_index)
        
        if total == 0:
            return {"success": True, "total": 0, "success_count": 0, "failed_count": 0}
        
        notify("preparing", 20)
        
        # 准备索引记录
        index_records = []
        for chunk in chunks_to_index:
            es_id = f"chunk_{chunk.id}_{uuid.uuid4().hex[:8]}"
            
            index_records.append(IndexRecord(
                es_id=es_id,
                chunk_id=chunk.id,
                document_id=doc_id,
                content=chunk.content,
                chunk_level=chunk.chunk_level,
                metadata=chunk.meta_info or {}
            ))
        
        notify("indexing", 50)
        
        # 批量索引
        success_count = self.es_service.index_documents(index_records)
        
        notify("updating_status", 80)
        
        # 更新 MySQL 状态
        for record in index_records[:success_count]:
            self.repository.update_chunk_index_status(
                record.chunk_id, record.es_id, 1
            )
        
        # 标记失败的
        for record in index_records[success_count:]:
            self.repository.update_chunk_index_status(
                record.chunk_id, "", 2
            )
        
        notify("completed", 100)
        
        failed_count = total - success_count
        
        return {
            "success": True,
            "total": total,
            "success_count": success_count,
            "failed_count": failed_count
        }
    
    def delete_document_index(self, doc_id: int) -> int:
        """
        删除文档的所有索引
        
        Args:
            doc_id: 文档ID
            
        Returns:
            int: 删除的索引数量
        """
        return self.es_service.delete_by_document(doc_id)


class AsyncTaskManager:
    """
    异步任务管理器
    
    职责：
    - 创建任务记录
    - 发布 Celery 任务
    - 查询任务状态
    
    分层设计：
    - 上层调用本管理器发布任务
    - 本层负责协调数据库和 Celery
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_task(self, document_id: int, task_type: str) -> Task:
        """创建任务记录"""
        task = Task(
            document_id=document_id,
            task_type=task_type,
            status="pending",
            retry_count=0,
            max_retries=3
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task
    
    def publish_embedding_task(self, document_id: int) -> Task:
        """发布向量化任务"""
        task = self.create_task(document_id, "embedding")
        
        # 发布 Celery 任务
        celery_task = process_document_embedding.delay(
            document_id=document_id,
            task_id=task.id
        )
        
        # 更新 Celery 任务ID
        task.celery_task_id = celery_task.id
        self.db.commit()
        
        return task
    
    def publish_indexing_task(self, document_id: int) -> Task:
        """发布全文索引任务"""
        task = self.create_task(document_id, "indexing")
        
        # 发布 Celery 任务
        celery_task = process_document_indexing.delay(
            document_id=document_id,
            task_id=task.id
        )
        
        # 更新 Celery 任务ID
        task.celery_task_id = celery_task.id
        self.db.commit()
        
        return task
    
    def get_tasks_by_document(self, document_id: int) -> List[Task]:
        """获取文档的所有任务"""
        return self.db.query(Task).filter(
            Task.document_id == document_id
        ).order_by(Task.created_at.desc()).all()


class ProcessingPipeline:
    """
    文档处理流水线
    
    职责：
    - 协调各步骤的执行顺序
    - 管理处理状态
    - 提供统一的处理接口
    
    不包含具体实现，所有操作委托给各个 Service
    
    异步处理：
    - 保存 chunks 后，发布向量化任务和索引任务到 Celery
    - Worker 异步消费任务
    """
    
    def __init__(
        self,
        db: Session,
        file_service: Optional[FileService] = None,
        converter_service: Optional[ConverterService] = None,
        cleaner_service: Optional[CleanerService] = None,
        chunk_service: Optional[ChunkService] = None,
        progress_callback: Optional[Callable[[str, int], None]] = None
    ):
        self.db = db
        self.repository = DocumentRepository(db)
        self.task_manager = AsyncTaskManager(db)
        
        # 各步骤的服务，可注入自定义实现
        self.file_service = file_service or FileService()
        self.converter_service = converter_service or ConverterService()
        self.cleaner_service = cleaner_service or CleanerService()
        self.chunk_service = chunk_service or ChunkService()
        
        self.progress_callback = progress_callback
    
    def _notify_progress(self, step: str, percent: int) -> None:
        """通知进度更新"""
        if self.progress_callback:
            self.progress_callback(step, percent)
    
    async def process_upload(self, upload_file) -> ProcessingResult:
        """
        处理文件上传完整流程
        
        步骤：
        1. 保存上传文件
        2. 转换为 Markdown
        3. 清洗文档
        4. 切分 chunks
        5. 持久化数据
        6. 向量化
        
        Args:
            upload_file: FastAPI UploadFile 对象
            
        Returns:
            ProcessingResult
        """
        try:
            # Step 1: 保存文件 (10%)
            self._notify_progress("saving", 10)
            original_name, stored_name, original_path, markdown_path, file_size, ext = \
                await self.file_service.save_upload_file(upload_file)
            
            file_type = ext.lstrip(".")
            if file_type == "markdown":
                file_type = "md"
            
            # Step 2: 创建文档记录 (20%)
            self._notify_progress("creating_record", 20)
            doc = self.repository.create_document(
                original_name=original_name,
                stored_name=stored_name,
                original_path=original_path,
                markdown_path=markdown_path,
                file_size=file_size,
                file_type=file_type
            )
            
            # Step 3: 转换为 Markdown (40%)
            self._notify_progress("converting", 40)
            self.converter_service.convert(original_path, markdown_path, file_type)
            
            # Step 4: 读取并清洗 (50%)
            self._notify_progress("cleaning", 50)
            with open(markdown_path, "r", encoding="utf-8") as f:
                raw_content = f.read()
            cleaned_content = self.cleaner_service.clean_markdown(raw_content)
            
            # 更新清洗后的内容
            with open(markdown_path, "w", encoding="utf-8") as f:
                f.write(cleaned_content)
            
            # Step 5: 切分 chunks (70%)
            self._notify_progress("chunking", 70)
            chunk_result = self.chunk_service.chunk_with_stats(cleaned_content)
            chunks = chunk_result["chunks"]
            stats = chunk_result["stats"]
            
            # Step 6: 保存 chunks (80%)
            self._notify_progress("saving_chunks", 80)
            saved_chunks = self.repository.save_chunks(doc.id, chunks)
            
            # Step 7: 发布异步任务 (90%)
            self._notify_progress("publishing_tasks", 90)
            embedding_task = self.task_manager.publish_embedding_task(doc.id)
            indexing_task = self.task_manager.publish_indexing_task(doc.id)
            
            # Step 8: 完成 (100%)
            self._notify_progress("completed", 100)
            self.repository.update_status(doc.id, "completed")
            
            return ProcessingResult(
                success=True,
                document_id=doc.id,
                message="处理成功，向量化任务和索引任务已提交异步处理",
                stats={
                    "file_type": file_type,
                    "file_size": file_size,
                    "char_count": len(cleaned_content),
                    "chunk_stats": stats,
                    "tasks": {
                        "embedding_task_id": embedding_task.id,
                        "indexing_task_id": indexing_task.id,
                        "celery_embedding_id": embedding_task.celery_task_id,
                        "celery_indexing_id": indexing_task.celery_task_id
                    }
                }
            )
            
        except Exception as e:
            # 更新状态为失败
            if 'doc' in locals() and doc.id:
                self.repository.update_status(doc.id, "failed")
            
            return ProcessingResult(
                success=False,
                document_id=doc.id if 'doc' in locals() else None,
                message="处理失败",
                error=str(e)
            )
    
    async def reprocess_document(self, doc_id: int) -> ProcessingResult:
        """
        重新处理文档
        
        用于：
        - 重新转换
        - 重新清洗
        - 重新切分
        - 重新向量化
        """
        try:
            doc = self.db.query(Document).filter(Document.id == doc_id).first()
            if not doc:
                return ProcessingResult(success=False, error="文档不存在")
            
            if not os.path.exists(doc.original_path):
                return ProcessingResult(success=False, error="原始文件不存在")
            
            self.repository.update_status(doc_id, "converting")
            
            # 重新转换
            self._notify_progress("converting", 20)
            self.converter_service.convert(doc.original_path, doc.markdown_path, doc.file_type)
            
            # 重新清洗
            self._notify_progress("cleaning", 40)
            with open(doc.markdown_path, "r", encoding="utf-8") as f:
                content = f.read()
            cleaned = self.cleaner_service.clean_markdown(content)
            with open(doc.markdown_path, "w", encoding="utf-8") as f:
                f.write(cleaned)
            
            # 删除旧向量、索引和 chunks
            self._notify_progress("deleting_old_vectors", 50)
            delete_document_vectors_task.delay(doc_id)
            
            self._notify_progress("deleting_old_index", 55)
            delete_document_index_task.delay(doc_id)
            
            self._notify_progress("deleting_old_chunks", 60)
            self.repository.delete_document_chunks(doc_id)
            
            # 重新切分
            self._notify_progress("chunking", 70)
            chunk_result = self.chunk_service.chunk_with_stats(cleaned)
            
            # 保存新 chunks
            self._notify_progress("saving_chunks", 80)
            self.repository.save_chunks(doc_id, chunk_result["chunks"])
            
            # 发布异步任务
            self._notify_progress("publishing_tasks", 90)
            embedding_task = self.task_manager.publish_embedding_task(doc_id)
            indexing_task = self.task_manager.publish_indexing_task(doc_id)
            
            # 完成
            self._notify_progress("completed", 100)
            self.repository.update_status(doc_id, "completed")
            
            return ProcessingResult(
                success=True,
                document_id=doc_id,
                message="重新处理成功，向量化任务和索引任务已提交异步处理",
                stats={
                    "char_count": len(cleaned),
                    "chunk_stats": chunk_result["stats"],
                    "tasks": {
                        "embedding_task_id": embedding_task.id,
                        "indexing_task_id": indexing_task.id,
                        "celery_embedding_id": embedding_task.celery_task_id,
                        "celery_indexing_id": indexing_task.celery_task_id
                    }
                }
            )
            
        except Exception as e:
            self.repository.update_status(doc_id, "failed")
            return ProcessingResult(
                success=False,
                document_id=doc_id,
                message="重新处理失败",
                error=str(e)
            )
    
    async def delete_document(self, doc_id: int) -> ProcessingResult:
        """
        删除文档及其所有相关数据
        
        包括：
        - 向量（Milvus）
        - Chunks（MySQL）
        - 文档记录（MySQL）
        - 文件
        """
        try:
            doc = self.db.query(Document).filter(Document.id == doc_id).first()
            if not doc:
                return ProcessingResult(success=False, error="文档不存在")
            
            # 删除向量
            delete_document_vectors_task.delay(doc_id)
            
            # 删除全文索引
            delete_document_index_task.delay(doc_id)
            
            # 删除 chunks
            self.repository.delete_document_chunks(doc_id)
            
            # 删除文件
            self.file_service.delete_files(doc.original_path, doc.markdown_path)
            
            # 删除文档记录
            self.db.delete(doc)
            self.db.commit()
            
            return ProcessingResult(
                success=True,
                document_id=doc_id,
                message="删除成功"
            )
            
        except Exception as e:
            return ProcessingResult(
                success=False,
                document_id=doc_id,
                message="删除失败",
                error=str(e)
            )


# 便捷的工厂函数
def create_pipeline(
    db: Session,
    chunk_config: Optional[ChunkConfig] = None,
    progress_callback: Optional[Callable[[str, int], None]] = None
) -> ProcessingPipeline:
    """
    创建处理流水线
    
    可以传入自定义配置，例如：
    - chunk_config: 自定义切分参数
    - progress_callback: 进度回调函数
    """
    chunk_service = ChunkService(chunk_config) if chunk_config else None
    
    return ProcessingPipeline(
        db=db,
        chunk_service=chunk_service,
        progress_callback=progress_callback
    )
