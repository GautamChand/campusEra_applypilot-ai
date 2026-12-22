/**
 * Hill Talks — API Client
 * Centralized HTTP client with JWT token management.
 */

import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios';

const resolveApiUrl = (): string => {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  if (typeof window !== 'undefined') {
    const port = window.location.port;
    // If served through Nginx or standard 80/443 domain without an explicit remote API URL, use same-origin /api/v1
    if (!port || port === '80' || port === '443') {
      if (!configured || configured.includes('localhost')) {
        return `${window.location.origin}/api/v1`;
      }
    }
    if (configured && configured.includes('localhost') && window.location.hostname !== 'localhost') {
      return `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
    }
  }
  return configured || 'http://localhost:8000/api/v1';
};

const API_URL = resolveApiUrl();
export const getApiUrl = (): string => API_URL;

// ---- Token Management ----

const getAccessToken = (): string | null => {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('ht_access_token');
};

const getRefreshToken = (): string | null => {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('ht_refresh_token');
};

const setTokens = (access: string, refresh: string) => {
  localStorage.setItem('ht_access_token', access);
  localStorage.setItem('ht_refresh_token', refresh);
};

const clearTokens = () => {
  localStorage.removeItem('ht_access_token');
  localStorage.removeItem('ht_refresh_token');
  localStorage.removeItem('ht_user');
};

// ---- Axios Instance ----

const api: AxiosInstance = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

// Request interceptor: attach JWT token
api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = getAccessToken();
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Single-flight refresh promise so parallel 401 responses share one /auth/refresh request
let refreshPromise: Promise<string> | null = null;

// Response interceptor: handle 401 with single-flight token refresh
api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

    const reqUrl = originalRequest?.url || '';
    const isAuthEndpoint = reqUrl.includes('/auth/login') || reqUrl.includes('/auth/signup') || reqUrl.includes('/auth/refresh') || reqUrl.includes('/auth/reset-password') || reqUrl.includes('/auth/oauth');

    if (error.response?.status === 401 && !originalRequest._retry && !isAuthEndpoint) {
      originalRequest._retry = true;

      const refreshToken = getRefreshToken();
      if (!refreshToken) {
        clearTokens();
        if (typeof window !== 'undefined') {
          window.location.href = '/login';
        }
        return Promise.reject(error);
      }

      try {
        if (!refreshPromise) {
          refreshPromise = axios
            .post(`${API_URL}/auth/refresh`, { refresh_token: refreshToken })
            .then(({ data }) => {
              setTokens(data.access_token, data.refresh_token);
              if (data.user) {
                localStorage.setItem('ht_user', JSON.stringify(data.user));
              }
              return data.access_token as string;
            })
            .finally(() => {
              refreshPromise = null;
            });
        }

        const newAccessToken = await refreshPromise;
        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
        }
        return api(originalRequest);
      } catch (refreshError: any) {
        const statusCode = refreshError?.response?.status;
        if (statusCode === 401 || statusCode === 403 || !statusCode) {
          clearTokens();
          if (typeof window !== 'undefined') {
            window.location.href = '/login';
          }
        }
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

// ---- Auth API ----

export const authAPI = {
  signup: (data: { email: string; username: string; password: string; display_name?: string }) =>
    api.post('/auth/signup', data),

  login: (data: { email: string; password: string }) =>
    api.post('/auth/login', data),

  refresh: (refreshToken: string) =>
    api.post('/auth/refresh', { refresh_token: refreshToken }),

  verifyEmail: (data: { email: string; code: string }) =>
    api.post('/auth/verify-email', data),

  forgotPassword: (email: string) =>
    api.post('/auth/forgot-password', { email }),

  resetPassword: (data: { token: string; new_password: string }) =>
    api.post('/auth/reset-password', data),

  oauthStatus: () => api.get('/auth/oauth/status'),

  oauthStartUrl: (provider: 'google' | 'microsoft', returnTo = '/agent') => {
    const origin = typeof window !== 'undefined' ? window.location.origin : '';
    const params = new URLSearchParams({ return_to: returnTo });
    if (origin) params.set('frontend_origin', origin);
    return `${API_URL}/auth/oauth/${provider}/start?${params.toString()}`;
  },
};

// ---- Users API ----

export const usersAPI = {
  getMe: () => api.get('/users/me'),
  updateProfile: (data: any) => api.put('/users/me', data),
  uploadAvatar: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/users/me/avatar', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  getUser: (id: string) => api.get(`/users/${id}`),
  searchUsers: (q: string, page = 1) => api.get('/users/search/', { params: { q, page } }),
  follow: (id: string) => api.post(`/users/${id}/follow`),
  unfollow: (id: string) => api.delete(`/users/${id}/follow`),
  getFollowers: (id: string, page = 1) => api.get(`/users/${id}/followers`, { params: { page } }),
  getFollowing: (id: string, page = 1) => api.get(`/users/${id}/following`, { params: { page } }),
  block: (id: string) => api.post(`/users/${id}/block`),
  unblock: (id: string) => api.delete(`/users/${id}/block`),
  report: (id: string, data: { reason: string; details?: string }) =>
    api.post(`/users/${id}/report`, data),
};

// ---- Posts API ----

export const postsAPI = {
  create: (content: string, images?: File[]) => {
    const formData = new FormData();
    formData.append('content', content);
    if (images) {
      images.forEach(img => formData.append('images', img));
    }
    return api.post('/posts/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  getFeed: (page = 1) => api.get('/posts/', { params: { page } }),
  getPost: (id: string) => api.get(`/posts/${id}`),
  update: (id: string, content: string) => api.put(`/posts/${id}`, { content }),
  delete: (id: string) => api.delete(`/posts/${id}`),
  like: (id: string) => api.post(`/posts/${id}/like`),
  unlike: (id: string) => api.delete(`/posts/${id}/like`),
  save: (id: string) => api.post(`/posts/${id}/save`),
  unsave: (id: string) => api.delete(`/posts/${id}/save`),
  share: (id: string) => api.post(`/posts/${id}/share`),
  report: (id: string, data: { reason: string }) => api.post(`/posts/${id}/report`, data),
  createWithImages: (formData: FormData) =>
    api.post('/posts/', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
};

// ---- Comments API ----

export const commentsAPI = {
  create: (postId: string, data: { content: string; parent_id?: string }) =>
    api.post(`/posts/${postId}/comments/`, data),
  list: (postId: string, page = 1) =>
    api.get(`/posts/${postId}/comments/`, { params: { page } }),
  update: (postId: string, commentId: string, content: string) =>
    api.put(`/posts/${postId}/comments/${commentId}`, { content }),
  delete: (postId: string, commentId: string) =>
    api.delete(`/posts/${postId}/comments/${commentId}`),
};

// ---- Conversations/Messages API ----

export const messagesAPI = {
  listConversations: () => api.get('/conversations/'),
  createDirect: (userId: string) => api.post('/conversations/direct', { user_id: userId }),
  createGroup: (name: string, memberIds: string[]) =>
    api.post('/conversations/group', { name, member_ids: memberIds }),
  getMessages: (conversationId: string, page = 1) =>
    api.get(`/conversations/${conversationId}/messages`, { params: { page } }),
  sendMessage: (conversationId: string, data: any) =>
    api.post(`/conversations/${conversationId}/messages`, data),
  addReaction: (messageId: string, emoji: string) =>
    api.post(`/conversations/messages/${messageId}/react`, { emoji }),
};

// ---- Notifications API ----

export const notificationsAPI = {
  list: (page = 1) => api.get('/notifications/', { params: { page } }),
  markRead: (id: string) => api.put(`/notifications/${id}/read`),
  markAllRead: () => api.put('/notifications/read-all'),
};

// ---- Admin API ----

export const adminAPI = {
  getStats: () => api.get('/admin/stats'),
  listUsers: (page = 1, search?: string) =>
    api.get('/admin/users', { params: { page, search } }),
  updateUser: (id: string, data: any) => api.put(`/admin/users/${id}`, data),
  deleteUser: (id: string) => api.delete(`/admin/users/${id}`),
  listReports: (page = 1, status?: string) =>
    api.get('/admin/reports', { params: { page, report_status: status } }),
  resolveReport: (id: string, data: { status: string; resolution_note?: string }) =>
    api.put(`/admin/reports/${id}`, data),
  getModerationLogs: (page = 1) => api.get('/admin/moderation-logs', { params: { page } }),
  removePost: (id: string) => api.delete(`/admin/posts/${id}`),
};

// ---- Jobs API (Phase 2) ----

export const jobsAPI = {
  list: (params: {
    page?: number; search?: string; job_type?: string;
    category?: string; campus?: string; is_remote?: boolean; min_salary?: number;
  } = {}) => api.get('/jobs', { params }),
  get: (id: string) => api.get(`/jobs/${id}`),
  create: (data: any) => api.post('/jobs', data),
  update: (id: string, data: any) => api.put(`/jobs/${id}`, data),
  delete: (id: string) => api.delete(`/jobs/${id}`),
  apply: (jobId: string, data: { resume_id?: string; cover_letter?: string }) =>
    api.post(`/jobs/${jobId}/apply`, data),
  myListings: (page = 1) => api.get('/jobs/my-listings', { params: { page } }),
  myApplications: (page = 1) => api.get('/jobs/my-applications', { params: { page } }),
  getApplications: (jobId: string) => api.get(`/jobs/${jobId}/applications`),
  updateApplicationStatus: (jobId: string, appId: string, data: { status: string; notes?: string }) =>
    api.patch(`/jobs/${jobId}/applications/${appId}`, data),
};

// ---- Resumes API (Phase 2) ----

export const resumesAPI = {
  upload: (formData: FormData) =>
    api.post('/resumes', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  list: () => api.get('/resumes'),
  get: (id: string) => api.get(`/resumes/${id}`),
  delete: (id: string) => api.delete(`/resumes/${id}`),
  analyze: (resumeId: string, jobId: string) =>
    api.post(`/resumes/${resumeId}/analyze`, { job_id: jobId }),
  getATSScores: (resumeId: string) => api.get(`/resumes/${resumeId}/ats-scores`),
  setPrimary: (resumeId: string) => api.patch(`/resumes/${resumeId}/primary`),
  buildImprove: (data: {
    resume_id?: string;
    target_role?: string;
    job_description?: string;
    title?: string;
    save_as_pdf?: boolean;
    set_primary?: boolean;
  }) => api.post('/resumes/build-improve', data, { timeout: 60000 }),
};

// ---- AI Job Agent API ----

export const agentAPI = {
  connectEmail: (email: string, app_password: string, provider: 'gmail' | 'outlook' = 'gmail') =>
    api.post('/agent/connect-email', { email, app_password, provider }),
  scanInbox: (since_days = 7, max_emails = 50) =>
    api.post('/agent/scan-inbox', { since_days, max_emails }, { timeout: 60000 }),
  getPendingJobs: () => api.get('/agent/pending-jobs'),
  approveJob: (jobId: string, custom_cover_letter?: string) =>
    api.post(`/agent/jobs/${jobId}/action`, { action: 'approve', custom_cover_letter }, { timeout: 120000 }),
  previewFillJob: (jobId: string, custom_cover_letter?: string) =>
    api.post(`/agent/jobs/${jobId}/action`, { action: 'dry_run', custom_cover_letter }, { timeout: 120000 }),
  markJobApplied: (jobId: string, custom_cover_letter?: string) =>
    api.post(`/agent/jobs/${jobId}/action`, { action: 'mark_applied', custom_cover_letter }),
  rejectJob: (jobId: string) =>
    api.post(`/agent/jobs/${jobId}/action`, { action: 'reject' }),
  applyToJob: (scanned_job_id: string, custom_cover_letter?: string) =>
    api.post('/agent/apply', { scanned_job_id, custom_cover_letter }, { timeout: 120000 }),
  applyUrl: (data: { job_url: string; company?: string; job_title?: string; dry_run?: boolean; custom_cover_letter?: string }) =>
    api.post('/agent/apply-url', data, { timeout: 120000 }),
  runAutoApply: () => api.post('/agent/run-auto', {}, { timeout: 120000 }),
  getApplications: (page = 1) =>
    api.get('/agent/applications', { params: { page } }),
  deleteApplication: (appId: string) =>
    api.delete(`/agent/applications/${appId}`),
  clearApplications: (failedOnly = false) =>
    api.delete('/agent/applications', { params: { failed_only: failedOnly } }),
  getSettings: () => api.get('/agent/settings'),
  updateSettings: (data: Record<string, unknown>) => api.put('/agent/settings', data),
  disconnect: () => api.delete('/agent/disconnect'),

  // Job Profile & Document Vault
  getProfile: () => api.get('/agent/profile'),
  saveProfile: (profile: Record<string, any>) => api.put('/agent/profile', profile),
  syncProfileFromResume: () => api.post('/agent/profile/sync-from-resume'),
  listDocuments: () => api.get('/agent/documents'),
  uploadDocument: (docType: string, label: string, file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('doc_type', docType);
    formData.append('label', label);
    return api.post('/agent/documents', formData, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  deleteDocument: (docId: string) => api.delete(`/agent/documents/${docId}`),

  // Browser automation
  setupBrowser: () => api.post('/agent/setup-browser', { headed: true }, { timeout: 90000 }),
  saveSessions: () => api.post('/agent/save-sessions', {}, { timeout: 30000 }),
  browserStatus: () => api.get('/agent/browser-status'),
  validateSession: (portal?: string) => api.post('/agent/validate-session', { portal }, { timeout: 20000 }),
  saveCustomPortals: (custom_domains: string[]) => api.post('/agent/custom-portals', { custom_domains }),
  getProgress: () => api.get('/agent/progress'),
  authenticatePortal: (portal: string, email: string, password: string, otp_code?: string) =>
    api.post('/agent/authenticate-portal', { portal, email, password, otp_code }, { timeout: 90000 }),
  interactiveStart: (portal: string, url = '', email = '', password = '') =>
    api.post('/agent/interactive-session/start', { portal, url, email, password }, { timeout: 90000 }),
  interactiveAction: (data: { action: 'click' | 'type' | 'key' | 'goto' | 'refresh'; x?: number; y?: number; text?: string; key?: string }) =>
    api.post('/agent/interactive-session/action', data, { timeout: 35000 }),
  interactiveFinish: () =>
    api.post('/agent/interactive-session/finish', {}, { timeout: 25000 }),
  importCookies: (cookies: any[], cookie_string = '', domain = '') =>
    api.post('/agent/import-cookies', { cookies, cookie_string, domain }),
};

// ---- Feedback & Dynamic Config API ----

export const feedbackAPI = {
  getPublicConfig: () => api.get('/feedback/public-config'),
  submit: (data: {
    category: string;
    severity: string;
    title: string;
    description: string;
    page_url?: string;
    context_json?: Record<string, any>;
  }) => api.post('/feedback', data),
  getMine: () => api.get('/feedback/mine'),
  adminList: (params: { status?: string; category?: string } = {}) =>
    api.get('/feedback/admin/all', { params }),
  adminUpdate: (id: string, data: { status: string; admin_note?: string }) =>
    api.put(`/feedback/admin/${id}`, data),
  adminGetConfig: () => api.get('/feedback/admin/config'),
  adminUpdateConfig: (data: Record<string, any>) =>
    api.put('/feedback/admin/config', data),
};

export { setTokens, clearTokens, getAccessToken };
export default api;

