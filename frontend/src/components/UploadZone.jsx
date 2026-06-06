import React, { useState, useCallback } from 'react';
import { uploadDocument, batchUploadDocuments } from '../services/api';

const UploadZone = ({ onUploadSuccess }) => {
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [selectedFiles, setSelectedFiles] = useState([]);

  const validExts = ['.docx', '.pdf', '.md', '.markdown'];

  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    setIsDragging(false);
    const files = Array.from(e.dataTransfer.files);
    if (files.length > 0) {
      const validFiles = files.filter(file => {
        const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
        return validExts.includes(ext);
      });
      if (validFiles.length === 0) {
        setError('没有有效的文件，支持: Word、PDF、Markdown');
        return;
      }
      if (validFiles.length === 1) {
        handleUpload(validFiles[0]);
      } else {
        setSelectedFiles(validFiles);
      }
    }
  }, []);

  const handleFileSelect = (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 1) {
      handleUpload(files[0]);
    } else if (files.length > 1) {
      const validFiles = files.filter(file => {
        const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
        return validExts.includes(ext);
      });
      if (validFiles.length === 0) {
        setError('没有有效的文件，支持: Word、PDF、Markdown');
        return;
      }
      setSelectedFiles(validFiles);
    }
  };

  const handleUpload = async (file) => {
    const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
    if (!validExts.includes(ext)) {
      setError(`不支持的文件类型: ${ext}`);
      return;
    }
    setUploading(true);
    setProgress(0);
    setError('');
    try {
      await uploadDocument(file, (e) => {
        const pct = Math.round((e.loaded * 100) / (e.total || 1));
        setProgress(pct);
      });
      setProgress(100);
      onUploadSuccess?.();
    } catch (err) {
      setError(err.response?.data?.detail || '上传失败');
    } finally {
      setTimeout(() => {
        setUploading(false);
        setProgress(0);
      }, 800);
    }
  };

  const handleBatchUpload = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setProgress(0);
    setError('');
    try {
      await batchUploadDocuments(selectedFiles, (e) => {
        const pct = Math.round((e.loaded * 100) / (e.total || 1));
        setProgress(pct);
      });
      setProgress(100);
      setSelectedFiles([]);
      onUploadSuccess?.();
    } catch (err) {
      setError(err.response?.data?.detail || '批量上传失败');
    } finally {
      setTimeout(() => {
        setUploading(false);
        setProgress(0);
      }, 800);
    }
  };

  const clearSelectedFiles = () => {
    setSelectedFiles([]);
  };

  return (
    <div style={{ marginBottom: '32px' }}>
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        style={{
          border: `2px dashed ${isDragging ? 'var(--accent)' : 'var(--border-color)'}`,
          borderRadius: 'var(--radius-lg)',
          padding: '48px 24px',
          textAlign: 'center',
          background: isDragging ? 'rgba(212,168,83,0.06)' : 'var(--bg-card)',
          transition: 'all 0.3s ease',
          cursor: 'pointer',
          position: 'relative',
          overflow: 'hidden',
        }}
        onClick={() => !uploading && document.getElementById('fileInput').click()}
      >
        <input
          id="fileInput"
          type="file"
          accept=".docx,.pdf,.md,.markdown"
          multiple
          style={{ display: 'none' }}
          onChange={handleFileSelect}
        />
        <div style={{
          width: '64px',
          height: '64px',
          margin: '0 auto 16px',
          borderRadius: '50%',
          background: 'var(--bg-secondary)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          border: '1px solid var(--border-color)',
        }}>
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
            <polyline points="17 8 12 3 7 8"/>
            <line x1="12" y1="3" x2="12" y2="15"/>
          </svg>
        </div>
        <h3 style={{
          fontFamily: 'var(--font-display)',
          fontSize: '1.25rem',
          fontWeight: 600,
          color: 'var(--text-primary)',
          marginBottom: '8px',
        }}>
          {uploading ? `上传中 ${progress}%` : '拖拽文件到此处'}
        </h3>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
          {uploading ? '正在转换并保存...' : '或点击选择文件，支持 Word、PDF、Markdown（可多选）'}
        </p>
        {uploading && (
          <div style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            height: '3px',
            width: `${progress}%`,
            background: 'var(--accent)',
            transition: 'width 0.2s ease',
            boxShadow: '0 0 10px var(--accent-glow)',
          }} />
        )}
      </div>

      {/* 批量上传确认区域 */}
      {selectedFiles.length > 0 && !uploading && (
        <div style={{
          marginTop: '16px',
          padding: '16px',
          borderRadius: 'var(--radius-md)',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
            <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              已选择 {selectedFiles.length} 个文件
            </span>
            <button
              onClick={clearSelectedFiles}
              style={{
                padding: '4px 12px',
                fontSize: '0.8rem',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border-color)',
                background: 'transparent',
                color: 'var(--text-secondary)',
                cursor: 'pointer',
              }}
            >
              清空
            </button>
          </div>
          <div style={{ maxHeight: '120px', overflowY: 'auto', marginBottom: '12px' }}>
            {selectedFiles.map((file, idx) => (
              <div key={idx} style={{
                padding: '6px 0',
                fontSize: '0.85rem',
                color: 'var(--text-secondary)',
                borderBottom: idx < selectedFiles.length - 1 ? '1px solid var(--border-color)' : 'none',
                display: 'flex',
                justifyContent: 'space-between',
              }}>
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '80%' }}>
                  {file.name}
                </span>
                <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>
                  {(file.size / 1024).toFixed(1)} KB
                </span>
              </div>
            ))}
          </div>
          <button
            onClick={handleBatchUpload}
            style={{
              width: '100%',
              padding: '10px',
              borderRadius: 'var(--radius-sm)',
              border: 'none',
              background: 'var(--accent)',
              color: '#0a0a0a',
              fontWeight: 600,
              cursor: 'pointer',
              transition: 'all 0.2s ease',
            }}
            onMouseEnter={(e) => e.target.style.background = '#e5b86a'}
            onMouseLeave={(e) => e.target.style.background = 'var(--accent)'}
          >
            确认批量上传
          </button>
        </div>
      )}

      {error && (
        <div style={{
          marginTop: '12px',
          padding: '10px 16px',
          borderRadius: 'var(--radius-sm)',
          background: 'rgba(217,83,79,0.12)',
          color: 'var(--danger)',
          fontSize: '0.85rem',
          border: '1px solid rgba(217,83,79,0.25)',
        }}>
          {error}
        </div>
      )}
    </div>
  );
};

export default UploadZone;
