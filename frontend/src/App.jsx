import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { AiAnalysisPage } from './pages/AiAnalysisPage'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { ConversationsPage } from './pages/ConversationsPage'
import { CustomerDetailsPage } from './pages/CustomerDetailsPage'
import { CustomersPage } from './pages/CustomersPage'
import { DashboardPage } from './pages/DashboardPage'
import { KnowledgeBasePage } from './pages/KnowledgeBasePage'
import { TicketsPage } from './pages/TicketsPage'

function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/customers" element={<CustomersPage />} />
          <Route path="/customers/:customerId" element={<CustomerDetailsPage />} />
          <Route path="/conversations" element={<ConversationsPage />} />
          <Route path="/ai-analysis" element={<AiAnalysisPage />} />
          <Route path="/knowledge" element={<KnowledgeBasePage />} />
          <Route path="/tickets" element={<TicketsPage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}

export default App
