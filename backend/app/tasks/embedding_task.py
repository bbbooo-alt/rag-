"""
Embedding 向量化任务

职责：
- 异步执行 chunk 向量化
- 将文本转换为向量并存储到 Milvus
- 更新任务状态和 MySQL 记录

Worker 配置：
- 并发数：6（CPU密集型，处理Ollama API调用）
- 队列：embedding
"""

import json
from typing import List, Dict, Any
from celery import shared_task
from celery.exceptions import MaxRetriesExceededError
from sqlalchemy.orm import sessionmaker
from app.core.database import engine
from app.models.task import Task
from app.models.chunk import Chunk
from app.services.embedding_service import create_embedding_service
from app.services.vector_store_service import create_vector_store_service, VectorRecord


# 创建数据库会话
SessionLocal = sessionmaker(bind=engine)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    queue="embedding",
    name="app.tasks.embedding_task.process_document_embedding"
)
def process_document_embedding(self, document_id: int, task_id: int) -> Dict[str, Any]:
    """
    处理文档的向量化任务
    
    Args:
        document_id: 文档ID
        task_id: 任务记录ID
        
    Returns:
        Dict: 处理结果统计
    """
    db = SessionLocal()
    
    try:
        # 更新任务状态为运行中
        task = db.query(Task).filter(Task.id == task_id).first()
        if task:
            task.status = "running"
            task.celery_task_id = self.request.id
            task.started_at = func.now()
            db.commit()
        
        # 获取所有需要向量化的 chunks
        chunks = db.query(Chunk).filter(
            Chunk.document_id == document_id,
            Chunk.vector_status == 0  # 未向量化
        ).all()
        
        if not chunks:
            # 没有需要处理的 chunks
            if task:
                task.status = "success"
                task.completed_at = func.now()
                task.result = json.dumps({"total": 0, "success": 0, "failed": 0})
                db.commit()
            return {"total": 0, "success": 0, "failed": 0}
        
        # 更新任务统计
        if task:
            task.total_items = len(chunks)
            db.commit()
        
        # 初始化服务
        embedding_service = create_embedding_service()
        vector_store = create_vector_store_service()
        
        total = len(chunks)
        success_count = 0
        failed_count = 0
        
        # 批量处理
        batch_size = 10
        for i in range(0, total, batch_size):
            batch = chunks[i:i + batch_size]
            texts = [c.content for c in batch]
            
            try:
                # 获取向量
                vectors = embedding_service.get_embeddings_batch(texts)
                
                # 准备 Milvus 记录
                vector_records = []
                for idx, chunk in enumerate(batch):
                    vector_records.append(VectorRecord(
                        id=f"chunk_{chunk.id}",
                        chunk_id=chunk.id,
                        document_id=document_id,
                        content=chunk.content,
                        vector=vectors[idx],
                        metadata=chunk.meta_info or {}
                    ))
                
                # 存储到 Milvus
                milvus_ids = vector_store.insert_vectors(vector_records)
                
                # 更新 MySQL 状态
                for idx, chunk in enumerate(batch):
                    chunk.milvus_id = milvus_ids[idx]
                    chunk.vector_status = 1
                    success_count += 1
                
                db.commit()
                
                # 更新任务进度
                if task:
                    task.processed_items = success_count + failed_count
                    db.commit()
                    
            except Exception as e:
                # 批量失败，标记为失败
                for chunk in batch:
                    chunk.vector_status = 2
                    failed_count += 1
                db.commit()
                print(f"Batch embedding error: {e}")
        
        # 完成任务
        result = {
            "total": total,
            "success": success_count,
            "failed": failed_count
        }
        
        if task:
            task.status = "success" if failed_count == 0 else "failed"
            task.completed_at = func.now()
            task.result = json.dumps(result)
            if failed_count > 0:
                task.error_message = f"{failed_count} chunks failed to embed"
            db.commit()
        
        return result
        
    except Exception as e:
        db.rollback()
        
        # 更新任务状态为失败
        if task:
            task.status = "failed"
            task.error_message = str(e)
            task.retry_count += 1
            db.commit()
        
        # 重试
        try:
            if task and task.retry_count < task.max_retries:
                task.status = "retrying"
                db.commit()
                raise self.retry(exc=e)
        except MaxRetriesExceededError:
            pass
        
        raise
        
    finally:
        db.close()


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    queue="embedding",
    name="app.tasks.embedding_task.delete_document_vectors"
)
def delete_document_vectors_task(self, document_id: int) -> int:
    """
    删除文档的向量
    
    Args:
        document_id: 文档ID
        
    Returns:
        int: 删除的向量数量
    """
    db = SessionLocal()
    
    try:
        vector_store = create_vector_store_service()
        deleted_count = vector_store.delete_by_document(document_id)
        
        # 更新 MySQL 状态
        chunks = db.query(Chunk).filter(Chunk.document_id == document_id).all()
        for chunk in chunks:
            chunk.milvus_id = None
            chunk.vector_status = 0
        db.commit()
        
        return deleted_count
        
    except Exception as e:
        db.rollback()
        raise self.retry(exc=e)
        
    finally:
        db.close()
