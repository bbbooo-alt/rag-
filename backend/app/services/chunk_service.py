"""
Chunk 切分服务
实现 Parent-Child Chunking 策略

核心概念：
- Parent Chunk: 较大的语义单元（段落级别），用于提供上下文
- Child Chunk: 较小的检索单元（句子/短语级别），用于精确匹配

切分策略（分层降级）：
1. 先按段落切分作为 Parent Chunk
2. 如果段落太大，按句子切分为 Child Chunk
3. 如果句子太大，按词语/短语切分为更小的 Child Chunk
"""
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class ChunkConfig:
    """切分配置参数"""
    # Parent Chunk 限制
    parent_max_chars: int = 800  # 父块最大字符数
    parent_min_chars: int = 100  # 父块最小字符数
    
    # Child Chunk 限制
    child_max_chars: int = 200   # 子块最大字符数
    child_min_chars: int = 20    # 子块最小字符数
    
    # 重叠设置
    child_overlap_chars: int = 20  # 子块之间重叠字符数
    
    # 降级阈值
    sentence_max_chars: int = 300  # 超过此值时从句子降级到词语切分


@dataclass
class ChunkData:
    """Chunk 数据结构"""
    content: str
    char_count: int
    chunk_level: int  # 0=parent, 1=child
    chunk_order: int
    start_pos: int
    end_pos: int
    parent_id: Optional[int] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class ChunkSplitter:
    """
    Chunk 切分器基类
    所有具体切分策略继承此类
    """
    
    def split(self, text: str, start_offset: int = 0) -> List[ChunkData]:
        """
        切分文本为 chunks
        
        Args:
            text: 待切分文本
            start_offset: 在原文中的起始偏移量
            
        Returns:
            ChunkData 列表
        """
        raise NotImplementedError


class ParagraphSplitter(ChunkSplitter):
    """
    段落切分器
    按空行分隔切分段落
    """
    
    def __init__(self, config: ChunkConfig = None):
        self.config = config or ChunkConfig()
    
    def split(self, text: str, start_offset: int = 0) -> List[ChunkData]:
        """按段落切分"""
        chunks = []
        order = 0
        current_pos = start_offset
        
        # 按一个或多个空行切分
        paragraphs = re.split(r'\n\s*\n', text)
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                current_pos += len(para) + 2  # 加上分隔符长度
                continue
            
            char_count = len(para)
            chunk = ChunkData(
                content=para,
                char_count=char_count,
                chunk_level=0,  # Parent level
                chunk_order=order,
                start_pos=current_pos,
                end_pos=current_pos + char_count,
                metadata={"split_strategy": "paragraph"}
            )
            chunks.append(chunk)
            
            current_pos += len(para) + 2  # 加上分隔符
            order += 1
        
        return chunks


class SentenceSplitter(ChunkSplitter):
    """
    句子切分器
    按句子分隔切分（支持中英文标点）
    """
    
    # 中英文句子结束标点
    SENTENCE_ENDINGS = r'[。！？.!?；;]'
    
    def __init__(self, config: ChunkConfig = None):
        self.config = config or ChunkConfig()
    
    def split(self, text: str, start_offset: int = 0) -> List[ChunkData]:
        """按句子切分"""
        chunks = []
        order = 0
        current_pos = start_offset
        
        # 保留分隔符的切分
        parts = re.split(f'({self.SENTENCE_ENDINGS}+)', text)
        
        current_sentence = ""
        sentence_start = current_pos
        
        for i, part in enumerate(parts):
            if not part:
                continue
                
            current_sentence += part
            
            # 如果是结束标点，完成一个句子
            if re.match(f'^{self.SENTENCE_ENDINGS}+$', part):
                sentence = current_sentence.strip()
                if sentence:
                    char_count = len(sentence)
                    chunk = ChunkData(
                        content=sentence,
                        char_count=char_count,
                        chunk_level=1,  # Child level
                        chunk_order=order,
                        start_pos=sentence_start,
                        end_pos=sentence_start + char_count,
                        metadata={"split_strategy": "sentence"}
                    )
                    chunks.append(chunk)
                    order += 1
                
                current_sentence = ""
                sentence_start = current_pos + len(part)
            
            current_pos += len(part)
        
        # 处理最后一个没有标点的片段
        if current_sentence.strip():
            sentence = current_sentence.strip()
            char_count = len(sentence)
            chunk = ChunkData(
                content=sentence,
                char_count=char_count,
                chunk_level=1,
                chunk_order=order,
                start_pos=sentence_start,
                end_pos=sentence_start + char_count,
                metadata={"split_strategy": "sentence_fragment"}
            )
            chunks.append(chunk)
        
        return chunks


class WordSplitter(ChunkSplitter):
    """
    词语/短语切分器
    按词语或固定长度切分（用于处理超长句子）
    """
    
    def __init__(self, config: ChunkConfig = None):
        self.config = config or ChunkConfig()
    
    def split(self, text: str, start_offset: int = 0) -> List[ChunkData]:
        """按词语或固定窗口切分"""
        chunks = []
        order = 0
        
        max_chars = self.config.child_max_chars
        overlap = self.config.child_overlap_chars
        
        # 尝试按空格/标点切分词语
        words = re.findall(r'\S+', text)
        
        current_chunk = ""
        chunk_start = start_offset
        current_pos = start_offset
        
        for word in words:
            word_len = len(word)
            
            # 如果当前块加上新词超过限制，保存当前块
            if current_chunk and len(current_chunk) + word_len + 1 > max_chars:
                chunk = ChunkData(
                    content=current_chunk.strip(),
                    char_count=len(current_chunk.strip()),
                    chunk_level=1,
                    chunk_order=order,
                    start_pos=chunk_start,
                    end_pos=chunk_start + len(current_chunk),
                    metadata={"split_strategy": "word_window"}
                )
                chunks.append(chunk)
                order += 1
                
                # 重叠处理：保留最后一部分
                if overlap > 0 and len(current_chunk) > overlap:
                    # 从后往前找重叠点
                    overlap_text = current_chunk[-overlap:]
                    # 找到词边界
                    words_in_overlap = overlap_text.split()
                    if len(words_in_overlap) > 1:
                        current_chunk = ' '.join(words_in_overlap[1:]) + ' ' + word
                    else:
                        current_chunk = word
                else:
                    current_chunk = word
                
                chunk_start = current_pos - len(current_chunk) + word_len
            else:
                if current_chunk:
                    current_chunk += ' '
                current_chunk += word
            
            current_pos += word_len + 1  # +1 for space
        
        # 处理最后一个块
        if current_chunk.strip():
            chunk = ChunkData(
                content=current_chunk.strip(),
                char_count=len(current_chunk.strip()),
                chunk_level=1,
                chunk_order=order,
                start_pos=chunk_start,
                end_pos=chunk_start + len(current_chunk),
                metadata={"split_strategy": "word_window"}
            )
            chunks.append(chunk)
        
        return chunks


class HierarchicalChunker:
    """
    层级 Chunk 切分器
    实现 Parent-Child Chunking 策略
    """
    
    def __init__(self, config: ChunkConfig = None):
        self.config = config or ChunkConfig()
        self.paragraph_splitter = ParagraphSplitter(self.config)
        self.sentence_splitter = SentenceSplitter(self.config)
        self.word_splitter = WordSplitter(self.config)
    
    def chunk(self, text: str) -> List[ChunkData]:
        """
        主切分方法
        
        策略：
        1. 先按段落切分为 Parent Chunks
        2. 对于超过 child_max_chars 的 Parent，切分为 Child Chunks
        3. Child 切分先尝试句子级别，如果句子还太大则降级到词语级别
        
        Returns:
            包含父子关系的 ChunkData 列表
        """
        if not text or not text.strip():
            return []
        
        all_chunks = []
        parent_order = 0
        
        # 第一步：切分段落作为 Parent Chunks
        parent_candidates = self.paragraph_splitter.split(text)
        
        for parent in parent_candidates:
            # 如果段落太小，直接作为 Parent，不生成 Child
            if parent.char_count <= self.config.child_max_chars:
                parent.chunk_level = 0
                parent.chunk_order = parent_order
                all_chunks.append(parent)
                parent_order += 1
                continue
            
            # 段落太大，需要作为 Parent 并生成 Children
            parent.chunk_level = 0
            parent.chunk_order = parent_order
            parent_id = f"parent_{parent_order}"  # 临时ID，实际存储时会替换为数据库ID
            parent.metadata["has_children"] = True
            all_chunks.append(parent)
            
            # 第二步：切分 Child Chunks
            children = self._create_children(
                parent.content, 
                parent.start_pos,
                parent_order
            )
            
            # 关联父子关系
            for child in children:
                child.parent_temp_id = parent_id  # 临时关联，存储时解析
            
            all_chunks.extend(children)
            parent_order += 1
        
        return all_chunks
    
    def _create_children(self, parent_content: str, parent_start: int, parent_order: int) -> List[ChunkData]:
        """
        为 Parent Chunk 创建 Child Chunks
        
        降级策略：
        1. 先尝试句子切分
        2. 如果句子超过 sentence_max_chars，降级到词语切分
        """
        children = []
        
        # 尝试句子切分
        sentence_chunks = self.sentence_splitter.split(parent_content, parent_start)
        
        child_order = 0
        for sent_chunk in sentence_chunks:
            # 如果句子还太大，降级到词语切分
            if sent_chunk.char_count > self.config.sentence_max_chars:
                word_chunks = self.word_splitter.split(
                    sent_chunk.content, 
                    sent_chunk.start_pos
                )
                for word_chunk in word_chunks:
                    word_chunk.chunk_order = child_order
                    word_chunk.metadata["parent_order"] = parent_order
                    word_chunk.metadata["downgraded_from"] = "sentence"
                    children.append(word_chunk)
                    child_order += 1
            else:
                sent_chunk.chunk_order = child_order
                sent_chunk.metadata["parent_order"] = parent_order
                children.append(sent_chunk)
                child_order += 1
        
        return children


class ChunkService:
    """
    Chunk 服务对外接口
    封装所有切分逻辑，提供统一的 chunk 处理方法
    """
    
    def __init__(self, config: ChunkConfig = None):
        self.config = config or ChunkConfig()
        self.chunker = HierarchicalChunker(self.config)
    
    def chunk_document(self, text: str) -> List[ChunkData]:
        """
        对文档进行切分
        
        Args:
            text: 文档文本内容
            
        Returns:
            ChunkData 列表（包含父子层级关系）
        """
        return self.chunker.chunk(text)
    
    def chunk_with_stats(self, text: str) -> Dict[str, Any]:
        """
        切分文档并返回统计信息
        
        Returns:
            {
                "chunks": List[ChunkData],
                "stats": {
                    "total_chunks": int,
                    "parent_chunks": int,
                    "child_chunks": int,
                    "avg_parent_size": float,
                    "avg_child_size": float
                }
            }
        """
        chunks = self.chunk_document(text)
        
        parents = [c for c in chunks if c.chunk_level == 0]
        children = [c for c in chunks if c.chunk_level == 1]
        
        stats = {
            "total_chunks": len(chunks),
            "parent_chunks": len(parents),
            "child_chunks": len(children),
            "avg_parent_size": sum(p.char_count for p in parents) / len(parents) if parents else 0,
            "avg_child_size": sum(c.char_count for c in children) / len(children) if children else 0
        }
        
        return {"chunks": chunks, "stats": stats}


# 默认服务实例
default_chunk_service = ChunkService()
