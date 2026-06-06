from sqlalchemy import Column, Integer, String, BigInteger, DateTime, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base

class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("idx_status", "status"),
        Index("idx_file_type", "file_type"),
        {"comment": "文档上传与转换记录表"}
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    original_name = Column(String(255), nullable=False, comment="原始文件名")
    stored_name = Column(String(255), nullable=False, comment="存储文件名（UUID）")
    original_path = Column(String(500), nullable=False, comment="原始文件存储路径")
    markdown_path = Column(String(500), nullable=False, comment="转换后的markdown文件路径")
    file_size = Column(BigInteger, nullable=False, comment="文件大小（字节）")
    file_type = Column(String(50), nullable=False, comment="文件类型：docx/pdf/md")
    status = Column(String(20), nullable=False, default="uploaded", comment="状态：uploaded/converting/completed/failed")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
    
    # 关联 chunks
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")
