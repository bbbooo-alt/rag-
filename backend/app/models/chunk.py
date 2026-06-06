"""
Chunk 模型定义
实现 Parent-Child Chunk 结构
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey, Index, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base


class Chunk(Base):
    """
    文档分块模型
    
    采用 Parent-Child 结构：
    - Parent Chunk（父块）：较大的语义单元（如段落）
    - Child Chunk（子块）：较小的检索单元（如句子、短语）
    
    检索时使用子块进行匹配，返回父块作为上下文
    """
    __tablename__ = "chunks"
    __table_args__ = (
        Index("idx_chunk_doc_id", "document_id"),
        Index("idx_chunk_parent_id", "parent_id"),
        Index("idx_chunk_level", "chunk_level"),
        Index("idx_chunk_order", "document_id", "chunk_order"),
        {"comment": "文档分块表，支持父子层级结构"}
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, comment="所属文档ID")
    
    # 层级关系
    parent_id = Column(Integer, ForeignKey("chunks.id", ondelete="CASCADE"), nullable=True, comment="父块ID，NULL表示是父块")
    chunk_level = Column(Integer, nullable=False, default=0, comment="层级：0=父块(parent), 1=子块(child)")
    
    # 内容
    content = Column(Text, nullable=False, comment="块内容文本")
    char_count = Column(Integer, nullable=False, default=0, comment="字符数")
    
    # 位置信息
    chunk_order = Column(Integer, nullable=False, default=0, comment="在文档中的顺序")
    start_pos = Column(Integer, nullable=False, default=0, comment="在原文中的起始位置")
    end_pos = Column(Integer, nullable=False, default=0, comment="在原文中的结束位置")
    
    # 元数据（存储切分策略、来源段落标题等）
    meta_info = Column(JSON, nullable=True, default=dict, comment="切分元数据")
    
    # 向量存储信息
    milvus_id = Column(String(64), nullable=True, index=True, comment="Milvus 向量ID")
    vector_status = Column(Integer, nullable=False, default=0, comment="向量状态：0=未生成, 1=已生成, 2=失败")
    
    # 全文索引信息
    es_id = Column(String(64), nullable=True, index=True, comment="Elasticsearch 文档ID")
    index_status = Column(Integer, nullable=False, default=0, comment="索引状态：0=未索引, 1=已索引, 2=失败")
    
    # 关系
    document = relationship("Document", back_populates="chunks")
    parent = relationship("Chunk", remote_side=[id], back_populates="children")
    children = relationship("Chunk", back_populates="parent", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Chunk(id={self.id}, doc_id={self.document_id}, level={self.chunk_level}, order={self.chunk_order})>"
