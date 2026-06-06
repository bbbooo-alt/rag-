"""
Celery 配置

职责：
- 配置 Celery 应用
- 定义任务路由规则
- 配置 Worker 并发参数

队列设计：
- embedding: 向量化任务队列（Embedding Worker 消费）
- indexing: 全文索引任务队列（ES Index Worker 消费）

Worker 配置：
- Embedding Worker: 6个并发（CPU密集型，处理Ollama API调用）
- ES Index Worker: 3个并发（I/O密集型，处理ES索引）
"""

from celery import Celery

# Celery 应用实例
celery_app = Celery(
    "rag_tasks",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/1",
    include=["app.tasks.embedding_task", "app.tasks.indexing_task"]
)

# 任务路由配置
celery_app.conf.task_routes = {
    "app.tasks.embedding_task.*": {"queue": "embedding"},
    "app.tasks.indexing_task.*": {"queue": "indexing"},
}

# 序列化配置
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]

# 结果过期时间（1小时）
celery_app.conf.result_expires = 3600

# 时区配置
celery_app.conf.timezone = "Asia/Shanghai"
celery_app.conf.enable_utc = True

# 任务确认机制
celery_app.conf.task_acks_late = True  # 任务完成后再确认，避免丢失
celery_app.conf.worker_prefetch_multiplier = 1  # 每次只预取1个任务，确保公平分配

# 任务重试配置
celery_app.conf.task_default_retry_delay = 60  # 默认60秒后重试
celery_app.conf.task_max_retries = 3  # 最大重试3次

# Worker 配置（通过启动参数覆盖，这里仅作默认值）
celery_app.conf.worker_concurrency = 4
celery_app.conf.worker_max_tasks_per_child = 100  # 每个子进程处理100个任务后重启，防止内存泄漏
