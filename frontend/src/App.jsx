import React, { useEffect, useState, useCallback } from 'react';
import UploadZone from './components/UploadZone';
import DocumentList from './components/DocumentList';
import DocumentViewer from './components/DocumentViewer';
import SearchChat from './components/SearchChat';
import { listDocuments } from './services/api';

function App() {
  const [activeTab, setActiveTab] = useState('documents'); // 'documents' | 'search'
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [filterType, setFilterType] = useState('');
  const [keyword, setKeyword] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 10;

  const fetchDocs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listDocuments({
        page,
        page_size: pageSize,
        file_type: filterType || undefined,
        keyword: keyword || undefined,
      });
      setDocuments(res.data.items);
      setTotal(res.data.total);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [page, filterType, keyword]);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  const totalPages = Math.ceil(total / pageSize) || 1;

  return (
    <div style={{
      minHeight: '100vh',
      background: 'var(--bg-primary)',
      backgroundImage: `
        radial-gradient(ellipse at 20% 0%, rgba(212,168,83,0.04) 0%, transparent 50%),
        radial-gradient(ellipse at 80% 100%, rgba(92,184,92,0.03) 0%, transparent 50%)
      `,
    }}>
      <header style={{
        borderBottom: '1px solid var(--border-color)',
        background: 'var(--bg-secondary)',
        position: 'sticky',
        top: 0,
        zIndex: 10,
      }}>
        <div style={{
          maxWidth: '960px',
          margin: '0 auto',
          padding: '20px 24px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <div style={{
              width: '36px',
              height: '36px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--accent)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: 'var(--bg-primary)',
              fontWeight: 700,
              fontSize: '1rem',
            }}>
              M
            </div>
            <h1 style={{
              fontFamily: 'var(--font-display)',
              fontSize: '1.25rem',
              fontWeight: 700,
              color: 'var(--text-primary)',
              letterSpacing: '0.5px',
            }}>
              文档管理中心
            </h1>
          </div>
          
          {/* 导航标签 */}
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              onClick={() => setActiveTab('documents')}
              style={{
                padding: '8px 16px',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid',
                borderColor: activeTab === 'documents' ? 'var(--accent)' : 'var(--border-color)',
                background: activeTab === 'documents' ? 'var(--accent)' : 'transparent',
                color: activeTab === 'documents' ? 'var(--bg-primary)' : 'var(--text-secondary)',
                fontSize: '0.85rem',
                cursor: 'pointer',
                transition: 'all 0.2s',
                fontWeight: 500,
              }}
            >
              📄 文档管理
            </button>
            <button
              onClick={() => setActiveTab('search')}
              style={{
                padding: '8px 16px',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid',
                borderColor: activeTab === 'search' ? 'var(--accent)' : 'var(--border-color)',
                background: activeTab === 'search' ? 'var(--accent)' : 'transparent',
                color: activeTab === 'search' ? 'var(--bg-primary)' : 'var(--text-secondary)',
                fontSize: '0.85rem',
                cursor: 'pointer',
                transition: 'all 0.2s',
                fontWeight: 500,
              }}
            >
              🔍 智能检索
            </button>
          </div>
          
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            共 {total} 个文档
          </div>
        </div>
      </header>

      {activeTab === 'documents' ? (
        <main style={{
          maxWidth: '960px',
          margin: '0 auto',
          padding: '32px 24px 64px',
        }}>
          <UploadZone onUploadSuccess={fetchDocs} />

          <div style={{
            display: 'flex',
            gap: '12px',
            marginBottom: '20px',
            flexWrap: 'wrap',
            alignItems: 'center',
          }}>
            <div style={{ display: 'flex', gap: '8px' }}>
              {[
                { key: '', label: '全部' },
                { key: 'docx', label: 'Word' },
                { key: 'pdf', label: 'PDF' },
                { key: 'md', label: 'Markdown' },
              ].map((t) => (
                <button
                  key={t.key}
                  onClick={() => { setFilterType(t.key); setPage(1); }}
                  style={{
                    padding: '6px 14px',
                    borderRadius: '20px',
                    border: '1px solid',
                    borderColor: filterType === t.key ? 'var(--accent)' : 'var(--border-color)',
                    background: filterType === t.key ? 'var(--accent)' : 'transparent',
                    color: filterType === t.key ? 'var(--bg-primary)' : 'var(--text-secondary)',
                    fontSize: '0.85rem',
                    cursor: 'pointer',
                    transition: 'all 0.2s',
                    fontWeight: 500,
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <input
              type="text"
              placeholder="搜索文件名..."
              value={keyword}
              onChange={(e) => { setKeyword(e.target.value); setPage(1); }}
              style={{
                flex: 1,
                minWidth: '180px',
                padding: '8px 14px',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border-color)',
                background: 'var(--bg-card)',
                color: 'var(--text-primary)',
                fontSize: '0.85rem',
                outline: 'none',
              }}
            />
          </div>

          <DocumentList
            documents={documents}
            loading={loading}
            onRefresh={fetchDocs}
            onSelect={setSelectedDoc}
          />

          {totalPages > 1 && (
            <div style={{
              display: 'flex',
              justifyContent: 'center',
              gap: '8px',
              marginTop: '28px',
            }}>
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                style={{
                  padding: '6px 14px',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--border-color)',
                  background: 'var(--bg-card)',
                  color: page === 1 ? 'var(--text-muted)' : 'var(--text-primary)',
                  cursor: page === 1 ? 'not-allowed' : 'pointer',
                  fontSize: '0.85rem',
                }}
              >
                上一页
              </button>
              <span style={{
                padding: '6px 14px',
                color: 'var(--text-secondary)',
                fontSize: '0.85rem',
              }}>
                {page} / {totalPages}
              </span>
              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                style={{
                  padding: '6px 14px',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--border-color)',
                  background: 'var(--bg-card)',
                  color: page === totalPages ? 'var(--text-muted)' : 'var(--text-primary)',
                  cursor: page === totalPages ? 'not-allowed' : 'pointer',
                  fontSize: '0.85rem',
                }}
              >
                下一页
              </button>
            </div>
          )}
        </main>
      ) : (
        <main style={{
          maxWidth: '960px',
          margin: '0 auto',
          padding: '32px 24px 64px',
        }}>
          <SearchChat />
        </main>
      )}

      <DocumentViewer
        document={selectedDoc}
        onClose={() => setSelectedDoc(null)}
      />
    </div>
  );
}

export default App;
