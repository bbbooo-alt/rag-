from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional

class DocumentBase(BaseModel):
    original_name: str = Field(..., description="原始文件名")
    file_type: str = Field(..., description="文件类型")
    status: str = Field(default="uploaded", description="状态")

class DocumentCreate(DocumentBase):
    stored_name: str = Field(..., description="存储文件名")
    original_path: str = Field(..., description="原始文件路径")
    markdown_path: str = Field(..., description="Markdown文件路径")
    file_size: int = Field(..., description="文件大小")

class DocumentUpdate(BaseModel):
    original_name: Optional[str] = None
    description: Optional[str] = None

class DocumentResponse(DocumentBase):
    id: int
    stored_name: str
    original_path: str
    markdown_path: str
    file_size: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class DocumentList(BaseModel):
    total: int
    items: list[DocumentResponse]

class BatchDeleteRequest(BaseModel):
    ids: list[int]

class BatchDeleteResponse(BaseModel):
    deleted: list[int]
    failed: list[dict]
