"""
Celery Tasks 模块

包含：
- embedding_task: 向量化任务
- indexing_task: 全文索引任务
"""

from app.core.celery_config import celery_app

__all__ = ["celery_app"]
