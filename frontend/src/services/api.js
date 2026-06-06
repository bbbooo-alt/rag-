import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
});

export const uploadDocument = (file, onUploadProgress) => {
  const formData = new FormData();
  formData.append('file', file);
  return api.post('/documents/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
  });
};

export const listDocuments = (params) => api.get('/documents/', { params });

export const getDocument = (id) => api.get(`/documents/${id}`);

export const getMarkdownContent = (id) => api.get(`/documents/${id}/markdown`);

export const updateDocument = (id, data) => api.put(`/documents/${id}`, data);

export const deleteDocument = (id) => api.delete(`/documents/${id}`);

export const reconvertDocument = (id) => api.post(`/documents/${id}/reconvert`);

// 批量操作
export const batchUploadDocuments = (files, onUploadProgress) => {
  const formData = new FormData();
  files.forEach(file => {
    formData.append('files', file);
  });
  return api.post('/documents/batch/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
  });
};

export const batchDeleteDocuments = (ids) => api.post('/documents/batch/delete', { ids });

// 检索相关API
export const searchDocuments = (query, topK = 5, searchType = 'vector', documentIds = null) => {
  return api.post('/search', {
    query,
    top_k: topK,
    search_type: searchType,
    document_ids: documentIds
  });
};

export const getSearchTypes = () => api.get('/search/types');

export default api;
