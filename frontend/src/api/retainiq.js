import { apiRequest } from './client'

export const retainiqApi = {
  // Health & Auth
  getHealth: (signal) => apiRequest('/health', { signal }),
  loginEmployee: (payload) => apiRequest('/api/v1/auth/login', { method: 'POST', body: payload }),
  getCurrentEmployee: () => apiRequest('/api/v1/auth/me'),

  // Customers
  listCustomers: (params, signal) => apiRequest('/api/v1/customers', { params, signal }),
  createCustomer: (payload) => apiRequest('/api/v1/customers', { method: 'POST', body: payload }),
  getCustomer: (customerId, signal) => apiRequest(`/api/v1/customers/${customerId}`, { signal }),
  updateCustomer: (customerId, payload) =>
    apiRequest(`/api/v1/customers/${customerId}`, { method: 'PATCH', body: payload }),
  deleteCustomer: (customerId) =>
    apiRequest(`/api/v1/customers/${customerId}`, { method: 'DELETE' }),

  // Conversations
  listConversations: (params, signal) => apiRequest('/api/v1/conversations', { params, signal }),
  listCustomerConversations: (customerId, params, signal) =>
    apiRequest(`/api/v1/customers/${customerId}/conversations`, { params, signal }),
  createConversation: (payload) =>
    apiRequest('/api/v1/conversations', { method: 'POST', body: payload }),
  getConversation: (conversationId, signal) =>
    apiRequest(`/api/v1/conversations/${conversationId}`, { signal }),

  // Churn Risk
  listRiskAssessments: (params, signal) => apiRequest('/api/v1/risk/assessments', { params, signal }),
  getCustomerRisk: (customerId, signal) =>
    apiRequest(`/api/v1/customers/${customerId}/risk`, { signal }),
  recalculateCustomerRisk: (customerId, reanalyzeAll = false) =>
    apiRequest(`/api/v1/customers/${customerId}/risk/recalculate`, {
      method: 'POST',
      params: { reanalyze_all: reanalyzeAll },
    }),

  // AI Message Analysis & Agent
  analyzeMessage: (payload) => apiRequest('/api/v1/analyses/message', { method: 'POST', body: payload }),
  listAgentTools: (signal) => apiRequest('/api/v1/agent/tools', { signal }),
  runAgent: (payload) => apiRequest('/api/v1/agent/run', { method: 'POST', body: payload }),
  listCustomerAgentRuns: (customerId, signal) =>
    apiRequest(`/api/v1/agent/customers/${customerId}/runs`, { signal }),

  // Knowledge Base (RAG)
  listDocuments: (signal) => apiRequest('/api/v1/knowledge/documents', { signal }),
  uploadDocument: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return apiRequest('/api/v1/knowledge/documents', {
      method: 'POST',
      body: formData,
      isFormData: true,
    })
  },
  deleteDocument: (documentId) =>
    apiRequest(`/api/v1/knowledge/documents/${documentId}`, { method: 'DELETE' }),
  searchKnowledge: (payload) =>
    apiRequest('/api/v1/knowledge/search', { method: 'POST', body: payload }),
  queryKnowledge: (payload) =>
    apiRequest('/api/v1/knowledge/query', { method: 'POST', body: payload }),

  // Support Tickets
  listTickets: (params, signal) => apiRequest('/api/v1/tickets', { params, signal }),
  getTicket: (ticketId, signal) => apiRequest(`/api/v1/tickets/${ticketId}`, { signal }),
  createTicketFromRecommendation: (payload) =>
    apiRequest('/api/v1/tickets/from-recommendation', { method: 'POST', body: payload }),
  updateTicket: (ticketId, payload) =>
    apiRequest(`/api/v1/tickets/${ticketId}`, { method: 'PATCH', body: payload }),

  // Approvals
  listApprovals: (params, signal) => apiRequest('/api/v1/approvals', { params, signal }),
  getApproval: (approvalId, signal) => apiRequest(`/api/v1/approvals/${approvalId}`, { signal }),
  proposeApproval: (payload) => apiRequest('/api/v1/approvals', { method: 'POST', body: payload }),
  approveAction: (approvalId, reviewNotes) =>
    apiRequest(`/api/v1/approvals/${approvalId}/approve`, {
      method: 'POST',
      body: { review_notes: reviewNotes || null },
    }),
  rejectAction: (approvalId, reviewNotes) =>
    apiRequest(`/api/v1/approvals/${approvalId}/reject`, {
      method: 'POST',
      body: { review_notes: reviewNotes || null },
    }),
}
