"""
Indexing 全文索引任务

职责：
- 异步执行 chunk 全文索引
- 将文本索引到 Elasticsearch
- 更新任务状态和 MySQL 记录

Worker 配置：
- 并发数：3（I/O密集型，处理ES索引）
- 队列：indexing
"""

import json
from typing import Dict, Any
from celery import shared_task
from celery.exceptions import MaxRetriesExceededError
from sqlalchemy import func
from sqlalchemy.orm import sessionmaker
from app.core.database import engine
from app.models.task import Task
from app.models.chunk import Chunk
from app.services.elasticsearch_service import create_elasticsearch_service, IndexRecord


# 创建数据库会话
SessionLocal = sessionmaker(bind=engine)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    queue="indexing",
    name="app.tasks.indexing_task.process_document_indexing"
)
def process_document_indexing(self, document_id: int, task_id: int) -> Dict[str, Any]:
    """
    处理文档的全文索引任务
    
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
        
        # 获取所有需要索引的 chunks
        chunks = db.query(Chunk).filter(
            Chunk.document_id == document_id,
            Chunk.index_status == 0  # 未索引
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
        
        # 初始化 ES 服务
        es_service = create_elasticsearch_service()
        
        total = len(chunks)
        
        # 准备索引记录
        index_records = []
        for chunk in chunks:
            es_id = f"chunk_{chunk.id}_{document_id}"
            index_records.append(IndexRecord(
                es_id=es_id,
                chunk_id=chunk.id,
                document_id=document_id,
                content=chunk.content,
                chunk_level=chunk.chunk_level,
                metadata=chunk.meta_info or {}
            ))
        
        # 批量索引到 ES
        success_count = es_service.index_documents(index_records)
        failed_count = total - success_count
        
        # 更新 MySQL 状态
        for i, record in enumerate(index_records):
            chunk = chunks[i]
            if i < success_count:
                chunk.es_id = record.es_id
                chunk.index_status = 1
            else:
                chunk.index_status = 2
        
        db.commit()
        
        # 完成任务
        result = {
            "total": total,
            "success": success_count,
            "failed": failed_count
        }
        
        if task:
            task.status = "success" if failed_count == 0 else "failed"
            task.completed_at = func.now()
            task.processed_items = success_count
            task.result = json.dumps(result)
            if failed_count > 0:
                task.error_message = f"{failed_count} chunks failed to index"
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
    queue="indexing",
    name="app.tasks.indexing_task.delete_document_index"
)
def delete_document_index_task(self, document_id: int) -> int:
    """
    删除文档的全文索引
    
    Args:
        document_id: 文档ID
        
    Returns:
        int: 删除的索引数量
    """
    db = SessionLocal()
    
    try:
        es_service = create_elasticsearch_service()
        deleted_count = es_service.delete_by_document(document_id)
        
        # 更新 MySQL 状态
        chunks = db.query(Chunk).filter(Chunk.document_id == document_id).all()
        for chunk in chunks:
            chunk.es_id = None
            chunk.index_status = 0
        db.commit()
        
        return deleted_count
        
    except Exception as e:
        db.rollback()
        raise self.retry(exc=e)
        
    finally:
        db.close()
