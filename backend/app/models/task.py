"""
Task 模型 - 异步任务状态管理

职责：
- 记录异步任务的元信息
- 跟踪任务执行状态
- 存储任务结果和错误信息

任务类型：
- embedding: 向量化任务
- indexing: 全文索引任务

任务状态：
- pending: 等待执行
- running: 执行中
- success: 成功完成
- failed: 执行失败
- retrying: 重试中
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, Index
from sqlalchemy.sql import func
from app.core.database import Base


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("idx_task_doc_id", "document_id"),
        Index("idx_task_type", "task_type"),
        Index("idx_task_status", "status"),
        Index("idx_task_created", "created_at"),
        {"comment": "异步任务表"}
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Celery 任务ID
    celery_task_id = Column(String(255), nullable=True, index=True, comment="Celery 任务ID")
    
    # 关联文档
    document_id = Column(Integer, nullable=False, comment="关联文档ID")
    
    # 任务类型: embedding | indexing
    task_type = Column(String(50), nullable=False, comment="任务类型")
    
    # 任务状态: pending | running | success | failed | retrying
    status = Column(String(50), nullable=False, default="pending", comment="任务状态")
    
    # 任务结果
    result = Column(Text, nullable=True, comment="任务结果(JSON)")
    
    # 错误信息
    error_message = Column(Text, nullable=True, comment="错误信息")
    
    # 重试次数
    retry_count = Column(Integer, nullable=False, default=0, comment="重试次数")
    max_retries = Column(Integer, nullable=False, default=3, comment="最大重试次数")
    
    # 处理的数据量统计
    total_items = Column(Integer, nullable=False, default=0, comment="总处理项数")
    processed_items = Column(Integer, nullable=False, default=0, comment="已处理项数")
    
    # 时间戳
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")
    started_at = Column(DateTime, nullable=True, comment="开始时间")
    completed_at = Column(DateTime, nullable=True, comment="完成时间")
