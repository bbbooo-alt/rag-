import React, { useState, useRef, useEffect } from 'react';
import { searchDocuments, getSearchTypes } from '../services/api';

const SearchChat = () => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchType, setSearchType] = useState('vector');
  const [searchTypes, setSearchTypes] = useState([]);
  const [topK, setTopK] = useState(5);
  const [hasSearched, setHasSearched] = useState(false);
  const inputRef = useRef(null);

  // 获取支持的检索类型
  useEffect(() => {
    const fetchSearchTypes = async () => {
      try {
        const response = await getSearchTypes();
        setSearchTypes(response.data.types || []);
      } catch (error) {
        console.error('获取检索类型失败:', error);
      }
    };
    fetchSearchTypes();
  }, []);

  // 自动聚焦输入框
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleSearch = async (e) => {
    e?.preventDefault();
    
    if (!query.trim()) return;
    
    setLoading(true);
    setHasSearched(true);
    
    try {
      const response = await searchDocuments(query, topK, searchType);
      setResults(response.data.results || []);
    } catch (error) {
      console.error('检索失败:', error);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSearch();
    }
  };

  const getSearchTypeName = (type) => {
    const found = searchTypes.find(t => t.id === type);
    return found?.name || type;
  };

  const getScoreColor = (score) => {
    if (score >= 0.8) return '#10b981';
    if (score >= 0.6) return '#3b82f6';
    if (score >= 0.4) return '#f59e0b';
    return '#6b7280';
  };

  return (
    <div style={styles.container}>
      {/* 头部 */}
      <div style={styles.header}>
        <h1 style={styles.title}>🔍 智能检索</h1>
        <p style={styles.subtitle}>输入问题，检索相关文档内容</p>
      </div>

      {/* 搜索区域 */}
      <div style={styles.searchSection}>
        <form onSubmit={handleSearch} style={styles.searchForm}>
          <div style={styles.inputWrapper}>
            <textarea
              ref={inputRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="请输入您想检索的内容..."
              style={styles.textarea}
              rows={3}
            />
            <button
              type="submit"
              disabled={loading || !query.trim()}
              style={{
                ...styles.searchButton,
                ...(loading || !query.trim() ? styles.searchButtonDisabled : {})
              }}
            >
              {loading ? '检索中...' : '检索'}
            </button>
          </div>
          
          {/* 选项栏 */}
          <div style={styles.optionsBar}>
            <div style={styles.optionGroup}>
              <label style={styles.optionLabel}>检索方式:</label>
              <select
                value={searchType}
                onChange={(e) => setSearchType(e.target.value)}
                style={styles.select}
              >
                {searchTypes.map(type => (
                  <option key={type.id} value={type.id}>
                    {type.name}
                  </option>
                ))}
              </select>
            </div>
            
            <div style={styles.optionGroup}>
              <label style={styles.optionLabel}>返回数量:</label>
              <select
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                style={styles.select}
              >
                <option value={3}>3</option>
                <option value={5}>5</option>
                <option value={10}>10</option>
                <option value={20}>20</option>
              </select>
            </div>
          </div>
        </form>
      </div>

      {/* 结果区域 */}
      <div style={styles.resultsSection}>
        {loading && (
          <div style={styles.loadingState}>
            <div style={styles.spinner}></div>
            <p style={styles.loadingText}>正在检索相关内容...</p>
          </div>
        )}

        {!loading && hasSearched && results.length === 0 && (
          <div style={styles.emptyState}>
            <div style={styles.emptyIcon}>🔍</div>
            <p style={styles.emptyText}>未找到相关内容</p>
            <p style={styles.emptySubtext}>请尝试更换关键词或调整检索方式</p>
          </div>
        )}

        {!loading && results.length > 0 && (
          <div style={styles.resultsList}>
            <div style={styles.resultsHeader}>
              <span style={styles.resultsCount}>
                找到 {results.length} 条相关结果
              </span>
              <span style={styles.resultsType}>
                {getSearchTypeName(searchType)}
              </span>
            </div>
            
            {results.map((result, index) => (
              <div key={result.chunk_id} style={styles.resultCard}>
                <div style={styles.resultHeader}>
                  <span style={styles.resultIndex}>#{index + 1}</span>
                  <span style={styles.resultType}>{result.search_type}</span>
                  <span
                    style={{
                      ...styles.resultScore,
                      color: getScoreColor(result.score)
                    }}
                  >
                    相似度: {(result.score * 100).toFixed(1)}%
                  </span>
                </div>
                
                <div style={styles.resultContent}>
                  {result.content}
                </div>
                
                <div style={styles.resultFooter}>
                  <span style={styles.resultMeta}>
                    文档ID: {result.document_id} | ChunkID: {result.chunk_id}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}

        {!hasSearched && !loading && (
          <div style={styles.welcomeState}>
            <div style={styles.welcomeIcon}>💡</div>
            <p style={styles.welcomeText}>输入内容开始检索</p>
            <div style={styles.tips}>
              <p style={styles.tipTitle}>检索提示:</p>
              <ul style={styles.tipList}>
                <li>向量检索：基于语义相似度，适合概念性问题</li>
                <li>全文检索：基于关键词匹配，适合精确查找</li>
                <li>混合检索：结合两者优势，推荐日常使用</li>
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const styles = {
  container: {
    maxWidth: '900px',
    margin: '0 auto',
    padding: '24px',
    minHeight: 'calc(100vh - 48px)',
    display: 'flex',
    flexDirection: 'column',
  },
  header: {
    textAlign: 'center',
    marginBottom: '32px',
  },
  title: {
    fontSize: '28px',
    fontWeight: '600',
    color: '#ffffff',
    marginBottom: '8px',
  },
  subtitle: {
    fontSize: '14px',
    color: '#ffffff',
  },
  searchSection: {
    marginBottom: '24px',
  },
  searchForm: {
    display: 'flex',
    flexDirection: 'column',
    gap: '12px',
  },
  inputWrapper: {
    display: 'flex',
    gap: '12px',
    alignItems: 'flex-start',
  },
  textarea: {
    flex: 1,
    padding: '16px',
    border: '2px solid #4b5563',
    borderRadius: '12px',
    fontSize: '15px',
    resize: 'vertical',
    minHeight: '80px',
    fontFamily: 'inherit',
    outline: 'none',
    transition: 'border-color 0.2s',
    backgroundColor: '#1f2937',
    color: '#ffffff',
  },
  searchButton: {
    padding: '16px 32px',
    background: 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)',
    color: 'white',
    border: 'none',
    borderRadius: '12px',
    fontSize: '15px',
    fontWeight: '500',
    cursor: 'pointer',
    transition: 'all 0.2s',
    whiteSpace: 'nowrap',
  },
  searchButtonDisabled: {
    background: '#9ca3af',
    cursor: 'not-allowed',
  },
  optionsBar: {
    display: 'flex',
    gap: '24px',
    padding: '12px 16px',
    background: '#1f2937',
    borderRadius: '8px',
  },
  optionGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  optionLabel: {
    fontSize: '13px',
    color: '#6b7280',
    fontWeight: '500',
  },
  select: {
    padding: '6px 12px',
    border: '1px solid #d1d5db',
    borderRadius: '6px',
    fontSize: '13px',
    background: 'white',
    cursor: 'pointer',
    outline: 'none',
  },
  resultsSection: {
    flex: 1,
  },
  loadingState: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '60px 20px',
  },
  spinner: {
    width: '40px',
    height: '40px',
    border: '3px solid #e5e7eb',
    borderTop: '3px solid #3b82f6',
    borderRadius: '50%',
    animation: 'spin 1s linear infinite',
  },
  loadingText: {
    marginTop: '16px',
    color: '#6b7280',
    fontSize: '14px',
  },
  emptyState: {
    textAlign: 'center',
    padding: '60px 20px',
  },
  emptyIcon: {
    fontSize: '48px',
    marginBottom: '16px',
  },
  emptyText: {
    fontSize: '16px',
    color: '#374151',
    fontWeight: '500',
    marginBottom: '8px',
  },
  emptySubtext: {
    fontSize: '14px',
    color: '#9ca3af',
  },
  resultsList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
  },
  resultsHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '12px 16px',
    background: '#f3f4f6',
    borderRadius: '8px',
    marginBottom: '8px',
  },
  resultsCount: {
    fontSize: '14px',
    color: '#374151',
    fontWeight: '500',
  },
  resultsType: {
    fontSize: '13px',
    color: '#6b7280',
    padding: '4px 12px',
    background: 'white',
    borderRadius: '12px',
  },
  resultCard: {
    background: 'white',
    border: '1px solid #e5e7eb',
    borderRadius: '12px',
    padding: '20px',
    transition: 'box-shadow 0.2s',
  },
  resultHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    marginBottom: '12px',
    paddingBottom: '12px',
    borderBottom: '1px solid #f3f4f6',
  },
  resultIndex: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#3b82f6',
    background: '#eff6ff',
    padding: '4px 10px',
    borderRadius: '12px',
  },
  resultType: {
    fontSize: '11px',
    color: '#6b7280',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
  },
  resultScore: {
    marginLeft: 'auto',
    fontSize: '13px',
    fontWeight: '500',
  },
  resultContent: {
    fontSize: '14px',
    lineHeight: '1.7',
    color: '#374151',
    whiteSpace: 'pre-wrap',
  },
  resultFooter: {
    marginTop: '12px',
    paddingTop: '12px',
    borderTop: '1px solid #f3f4f6',
  },
  resultMeta: {
    fontSize: '12px',
    color: '#9ca3af',
  },
  welcomeState: {
    textAlign: 'center',
    padding: '60px 20px',
  },
  welcomeIcon: {
    fontSize: '56px',
    marginBottom: '16px',
  },
  welcomeText: {
    fontSize: '18px',
    color: '#ffffff',
    fontWeight: '500',
    marginBottom: '32px',
  },
  tips: {
    textAlign: 'left',
    maxWidth: '400px',
    margin: '0 auto',
    padding: '20px',
    background: '#1f2937',
    borderRadius: '12px',
  },
  tipTitle: {
    fontSize: '14px',
    fontWeight: '600',
    color: '#ffffff',
    marginBottom: '12px',
  },
  tipList: {
    margin: 0,
    paddingLeft: '20px',
    fontSize: '13px',
    color: '#d1d5db',
    lineHeight: '2',
  },
};

export default SearchChat;
