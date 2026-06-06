import React, { useEffect, useState } from 'react';
import { getMarkdownContent } from '../services/api';

const DocumentViewer = ({ document, onClose }) => {
  const [content, setContent] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!document) return;
    setLoading(true);
    setError('');
    getMarkdownContent(document.id)
      .then((res) => setContent(res.data.content))
      .catch((err) => setError(err.response?.data?.detail || '加载失败'))
      .finally(() => setLoading(false));
  }, [document]);

  if (!document) return null;

  return (
    <div style={{
      position: 'fixed',
      inset: 0,
      background: 'rgba(0,0,0,0.7)',
      backdropFilter: 'blur(4px)',
      zIndex: 100,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '24px',
    }} onClick={onClose}>
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: 'var(--bg-secondary)',
          border: '1px solid var(--border-color)',
          borderRadius: 'var(--radius-lg)',
          width: '100%',
          maxWidth: '900px',
          maxHeight: '85vh',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          boxShadow: '0 24px 64px rgba(0,0,0,0.6)',
        }}
      >
        <div style={{
          padding: '16px 24px',
          borderBottom: '1px solid var(--border-color)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}>
          <div>
            <h2 style={{
              fontFamily: 'var(--font-display)',
              fontSize: '1.1rem',
              fontWeight: 600,
              color: 'var(--text-primary)',
            }}>
              {document.original_name}
            </h2>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              Markdown 预览
            </p>
          </div>
          <button
            onClick={onClose}
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              border: '1px solid var(--border-color)',
              background: 'transparent',
              color: 'var(--text-secondary)',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '1.2rem',
            }}
          >
            ×
          </button>
        </div>
        <div style={{
          flex: 1,
          overflow: 'auto',
          padding: '24px',
        }}>
          {loading && (
            <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '48px' }}>
              加载中...
            </div>
          )}
          {error && (
            <div style={{
              padding: '16px',
              borderRadius: 'var(--radius-sm)',
              background: 'rgba(217,83,79,0.1)',
              color: 'var(--danger)',
              border: '1px solid rgba(217,83,79,0.2)',
            }}>
              {error}
            </div>
          )}
          {!loading && !error && (
            <div
              className="markdown-body"
              style={{
                color: 'var(--text-primary)',
                lineHeight: 1.8,
                fontSize: '0.95rem',
              }}
            >
              {content.split('\n').map((line, i) => {
                if (line.startsWith('# ')) return <h1 key={i} style={{ fontFamily: 'var(--font-display)', fontSize: '1.6rem', marginBottom: '12px', color: 'var(--accent)' }}>{line.slice(2)}</h1>;
                if (line.startsWith('## ')) return <h2 key={i} style={{ fontFamily: 'var(--font-display)', fontSize: '1.3rem', margin: '16px 0 8px', color: 'var(--accent)' }}>{line.slice(3)}</h2>;
                if (line.startsWith('### ')) return <h3 key={i} style={{ fontFamily: 'var(--font-display)', fontSize: '1.1rem', margin: '12px 0 6px', color: 'var(--accent)' }}>{line.slice(4)}</h3>;
                if (line.trim() === '') return <div key={i} style={{ height: '8px' }} />;
                return <p key={i} style={{ marginBottom: '8px' }}>{line}</p>;
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default DocumentViewer;
