import os
from typing import Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.document import Document
from app.models.task import Task
from app.schemas.document import DocumentCreate, DocumentUpdate, DocumentResponse, DocumentList, BatchDeleteRequest, BatchDeleteResponse
from app.services.file_service import FileService
from app.services.pipeline_service import ProcessingPipeline, create_pipeline, AsyncTaskManager

router = APIRouter(prefix="/documents", tags=["documents"])

@router.post("/upload", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """上传文件并处理（转换、清洗、切分）"""
    pipeline = create_pipeline(db)
    result = await pipeline.process_upload(file)
    
    if not result.success:
        raise HTTPException(500, result.error or "处理失败")
    
    # 返回处理后的文档
    doc = db.query(Document).filter(Document.id == result.document_id).first()
    return doc

@router.get("/", response_model=DocumentList)
def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    file_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """分页查询文档列表"""
    query = db.query(Document)
    if file_type:
        query = query.filter(Document.file_type == file_type)
    if status:
        query = query.filter(Document.status == status)
    if keyword:
        query = query.filter(Document.original_name.contains(keyword))

    total = query.count()
    items = query.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "items": items}

@router.get("/{doc_id}", response_model=DocumentResponse)
def get_document(doc_id: int, db: Session = Depends(get_db)):
    """获取单个文档详情"""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    return doc

@router.get("/{doc_id}/markdown")
def get_markdown_content(doc_id: int, db: Session = Depends(get_db)):
    """获取转换后的Markdown内容"""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if not os.path.exists(doc.markdown_path):
        raise HTTPException(404, "Markdown文件不存在")
    with open(doc.markdown_path, "r", encoding="utf-8") as f:
        content = f.read()
    return {"content": content}

@router.get("/{doc_id}/chunks")
def get_document_chunks(
    doc_id: int,
    level: Optional[int] = Query(None, description="过滤层级：0=parent, 1=child"),
    db: Session = Depends(get_db)
):
    """获取文档的 chunks"""
    from app.models.chunk import Chunk
    
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    
    query = db.query(Chunk).filter(Chunk.document_id == doc_id)
    if level is not None:
        query = query.filter(Chunk.chunk_level == level)
    
    chunks = query.order_by(Chunk.chunk_order).all()
    
    return {
        "total": len(chunks),
        "items": [
            {
                "id": c.id,
                "chunk_level": c.chunk_level,
                "content": c.content,
                "char_count": c.char_count,
                "chunk_order": c.chunk_order,
                "parent_id": c.parent_id,
                "metadata": c.meta_info
            }
            for c in chunks
        ]
    }

@router.put("/{doc_id}", response_model=DocumentResponse)
def update_document(
    doc_id: int,
    data: DocumentUpdate,
    db: Session = Depends(get_db)
):
    """更新文档元数据（仅允许修改名称）"""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if data.original_name is not None:
        doc.original_name = data.original_name
    db.commit()
    db.refresh(doc)
    return doc

@router.delete("/{doc_id}")
async def delete_document(doc_id: int, db: Session = Depends(get_db)):
    """删除文档（同时删除文件、元数据、chunks 和向量）"""
    pipeline = create_pipeline(db)
    result = await pipeline.delete_document(doc_id)
    
    if not result.success:
        raise HTTPException(500, result.error or "删除失败")
    
    return {"message": "删除成功", "id": doc_id}

@router.post("/batch/upload", response_model=list[DocumentResponse])
async def batch_upload_documents(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """批量上传文件并处理"""
    pipeline = create_pipeline(db)
    results = []
    errors = []

    for file in files:
        try:
            result = await pipeline.process_upload(file)
            if result.success:
                doc = db.query(Document).filter(Document.id == result.document_id).first()
                results.append(doc)
            else:
                errors.append({"file": file.filename, "error": result.error})
        except Exception as e:
            errors.append({"file": file.filename, "error": str(e)})

    if not results and errors:
        raise HTTPException(500, f"所有文件处理失败: {errors}")

    return results

@router.post("/batch/delete", response_model=BatchDeleteResponse)
async def batch_delete_documents(
    data: BatchDeleteRequest,
    db: Session = Depends(get_db)
):
    """批量删除文档（同时删除文件、元数据、chunks 和向量）"""
    pipeline = create_pipeline(db)
    deleted = []
    failed = []

    for doc_id in data.ids:
        try:
            result = await pipeline.delete_document(doc_id)
            if result.success:
                deleted.append(doc_id)
            else:
                failed.append({"id": doc_id, "error": result.error})
        except Exception as e:
            failed.append({"id": doc_id, "error": str(e)})

    return {"deleted": deleted, "failed": failed}

@router.post("/{doc_id}/reconvert")
async def reconvert_document(doc_id: int, db: Session = Depends(get_db)):
    """重新处理文档（转换、清洗、重新切分、重新向量化）"""
    pipeline = create_pipeline(db)
    result = await pipeline.reprocess_document(doc_id)
    
    if not result.success:
        raise HTTPException(500, result.error or "重新处理失败")
    
    doc = db.query(Document).filter(Document.id == doc_id).first()
    return doc


@router.get("/{doc_id}/tasks")
def get_document_tasks(doc_id: int, db: Session = Depends(get_db)):
    """获取文档的异步任务列表"""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    
    task_manager = AsyncTaskManager(db)
    tasks = task_manager.get_tasks_by_document(doc_id)
    
    return {
        "total": len(tasks),
        "items": [
            {
                "id": t.id,
                "task_type": t.task_type,
                "status": t.status,
                "celery_task_id": t.celery_task_id,
                "total_items": t.total_items,
                "processed_items": t.processed_items,
                "retry_count": t.retry_count,
                "max_retries": t.max_retries,
                "error_message": t.error_message,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None
            }
            for t in tasks
        ]
    }


@router.get("/tasks/{task_id}")
def get_task_detail(task_id: int, db: Session = Depends(get_db)):
    """获取任务详情"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    
    return {
        "id": task.id,
        "document_id": task.document_id,
        "task_type": task.task_type,
        "status": task.status,
        "celery_task_id": task.celery_task_id,
        "total_items": task.total_items,
        "processed_items": task.processed_items,
        "retry_count": task.retry_count,
        "max_retries": task.max_retries,
        "result": task.result,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None
    }
