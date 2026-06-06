import React, { useState } from 'react';
import { deleteDocument, reconvertDocument, batchDeleteDocuments } from '../services/api';

const typeIcons = {
  docx: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5bc0de" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <line x1="16" y1="13" x2="8" y2="13"/>
      <line x1="16" y1="17" x2="8" y2="17"/>
      <polyline points="10 9 9 9 8 9"/>
    </svg>
  ),
  pdf: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#d9534f" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <text x="7" y="18" fontSize="8" fill="#d9534f" stroke="none" fontWeight="bold">PDF</text>
    </svg>
  ),
  md: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5cb85c" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <text x="7" y="18" fontSize="8" fill="#5cb85c" stroke="none" fontWeight="bold">MD</text>
    </svg>
  ),
};

const statusBadge = {
  uploaded: { text: '已上传', color: 'var(--info)' },
  converting: { text: '转换中', color: 'var(--warning)' },
  completed: { text: '已完成', color: 'var(--success)' },
  failed: { text: '失败', color: 'var(--danger)' },
};

const DocumentList = ({ documents, loading, onRefresh, onSelect }) => {
  const [deletingId, setDeletingId] = useState(null);
  const [reconvertingId, setReconvertingId] = useState(null);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [batchDeleting, setBatchDeleting] = useState(false);

  const handleDelete = async (id) => {
    if (!window.confirm('确定要删除该文档吗？文件和元数据将一并删除。')) return;
    setDeletingId(id);
    try {
      await deleteDocument(id);
      onRefresh();
    } finally {
      setDeletingId(null);
    }
  };

  const handleReconvert = async (id) => {
    setReconvertingId(id);
    try {
      await reconvertDocument(id);
      onRefresh();
    } finally {
      setReconvertingId(null);
    }
  };

  const handleSelect = (id, e) => {
    e.stopPropagation();
    const newSelected = new Set(selectedIds);
    if (newSelected.has(id)) {
      newSelected.delete(id);
    } else {
      newSelected.add(id);
    }
    setSelectedIds(newSelected);
  };

  const handleSelectAll = () => {
    if (selectedIds.size === documents.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(documents.map(d => d.id)));
    }
  };

  const handleBatchDelete = async () => {
    if (selectedIds.size === 0) return;
    if (!window.confirm(`确定要删除选中的 ${selectedIds.size} 个文档吗？文件和元数据将一并删除。`)) return;
    setBatchDeleting(true);
    try {
      await batchDeleteDocuments(Array.from(selectedIds));
      setSelectedIds(new Set());
      onRefresh();
    } finally {
      setBatchDeleting(false);
    }
  };

  const formatSize = (bytes) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '48px', color: 'var(--text-muted)' }}>
        加载中...
      </div>
    );
  }

  if (!documents.length) {
    return (
      <div style={{
        textAlign: 'center',
        padding: '64px 24px',
        color: 'var(--text-muted)',
        border: '1px dashed var(--border-color)',
        borderRadius: 'var(--radius-md)',
      }}>
        <p style={{ fontSize: '1.1rem', marginBottom: '8px' }}>暂无文档</p>
        <p style={{ fontSize: '0.85rem' }}>上传 Word、PDF 或 Markdown 文件开始管理</p>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      {/* 批量操作工具栏 */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '12px 16px',
        background: 'var(--bg-card)',
        border: '1px solid var(--border-color)',
        borderRadius: 'var(--radius-md)',
        marginBottom: '4px',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <label style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            cursor: 'pointer',
            fontSize: '0.9rem',
            color: 'var(--text-secondary)',
            userSelect: 'none',
          }}>
            <input
              type="checkbox"
              checked={selectedIds.size === documents.length && documents.length > 0}
              onChange={handleSelectAll}
              style={{ cursor: 'pointer' }}
            />
            全选
          </label>
          {selectedIds.size > 0 && (
            <span style={{ fontSize: '0.85rem', color: 'var(--accent)' }}>
              已选择 {selectedIds.size} 项
            </span>
          )}
        </div>
        {selectedIds.size > 0 && (
          <button
            onClick={handleBatchDelete}
            disabled={batchDeleting}
            style={{
              padding: '6px 16px',
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--danger)',
              background: 'var(--danger)',
              color: '#fff',
              fontSize: '0.85rem',
              cursor: 'pointer',
              transition: 'all 0.2s',
              opacity: batchDeleting ? 0.6 : 1,
            }}
          >
            {batchDeleting ? '删除中...' : `批量删除 (${selectedIds.size})`}
          </button>
        )}
      </div>

      {documents.map((doc, idx) => (
        <div
          key={doc.id}
          className="animate-fade-in-up"
          style={{
            animationDelay: `${idx * 0.05}s`,
            background: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            borderRadius: 'var(--radius-md)',
            padding: '16px 20px',
            display: 'flex',
            alignItems: 'center',
            gap: '16px',
            transition: 'all 0.2s ease',
            cursor: 'pointer',
            opacity: deletingId === doc.id ? 0.5 : 1,
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.borderColor = 'var(--accent)';
            e.currentTarget.style.transform = 'translateX(4px)';
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.borderColor = 'var(--border-color)';
            e.currentTarget.style.transform = 'translateX(0)';
          }}
          onClick={() => onSelect?.(doc)}
        >
          {/* 选择框 */}
          <div onClick={(e) => handleSelect(doc.id, e)} style={{ flexShrink: 0 }}>
            <input
              type="checkbox"
              checked={selectedIds.has(doc.id)}
              onChange={() => {}}
              style={{ cursor: 'pointer' }}
              onClick={(e) => e.stopPropagation()}
            />
          </div>

          <div style={{ flexShrink: 0 }}>
            {typeIcons[doc.file_type] || typeIcons.md}
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{
              fontWeight: 500,
              fontSize: '0.95rem',
              color: 'var(--text-primary)',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}>
              {doc.original_name}
            </div>
            <div style={{
              fontSize: '0.8rem',
              color: 'var(--text-muted)',
              marginTop: '4px',
              display: 'flex',
              gap: '12px',
            }}>
              <span>{formatSize(doc.file_size)}</span>
              <span>{new Date(doc.created_at).toLocaleString('zh-CN')}</span>
            </div>
          </div>
          <div style={{
            padding: '4px 10px',
            borderRadius: '20px',
            fontSize: '0.75rem',
            fontWeight: 500,
            background: `${statusBadge[doc.status]?.color || 'var(--text-muted)'}15`,
            color: statusBadge[doc.status]?.color || 'var(--text-muted)',
            border: `1px solid ${statusBadge[doc.status]?.color || 'var(--text-muted)'}30`,
          }}>
            {statusBadge[doc.status]?.text || doc.status}
          </div>
          <div style={{ display: 'flex', gap: '8px', flexShrink: 0 }}>
            <button
              onClick={(e) => { e.stopPropagation(); handleReconvert(doc.id); }}
              disabled={reconvertingId === doc.id}
              style={{
                padding: '6px 12px',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border-color)',
                background: 'transparent',
                color: 'var(--text-secondary)',
                fontSize: '0.8rem',
                cursor: 'pointer',
                transition: 'all 0.2s',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = 'var(--accent)';
                e.currentTarget.style.color = 'var(--accent)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = 'var(--border-color)';
                e.currentTarget.style.color = 'var(--text-secondary)';
              }}
            >
              {reconvertingId === doc.id ? '转换中' : '重新转换'}
            </button>
            <button
              onClick={(e) => { e.stopPropagation(); handleDelete(doc.id); }}
              disabled={deletingId === doc.id}
              style={{
                padding: '6px 12px',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--danger)',
                background: 'transparent',
                color: 'var(--danger)',
                fontSize: '0.8rem',
                cursor: 'pointer',
                transition: 'all 0.2s',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = 'var(--danger)';
                e.currentTarget.style.color = '#fff';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'transparent';
                e.currentTarget.style.color = 'var(--danger)';
              }}
            >
              {deletingId === doc.id ? '删除中' : '删除'}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};

export default DocumentList;
