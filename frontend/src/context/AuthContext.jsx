import { useCallback, useMemo, useState } from 'react'
import { getStoredEmployee, getStoredToken, setStoredSession } from '../api/client'
import { retainiqApi } from '../api/retainiq'
import { AuthContext } from './authContextValue'

const APPROVER_ROLES = new Set(['support_lead', 'retention_manager', 'admin'])

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => getStoredToken())
  const [employee, setEmployee] = useState(() => getStoredEmployee())
  const [authModalOpen, setAuthModalOpen] = useState(false)

  const login = useCallback(async (credentials) => {
    const response = await retainiqApi.loginEmployee(credentials)
    setStoredSession(response.access_token, response.employee)
    setToken(response.access_token)
    setEmployee(response.employee)
    setAuthModalOpen(false)
    return response.employee
  }, [])

  const logout = useCallback(() => {
    setStoredSession('', null)
    setToken('')
    setEmployee(null)
  }, [])

  const value = useMemo(
    () => ({
      token,
      employee,
      isAuthenticated: Boolean(token && employee),
      canApprove: Boolean(employee && APPROVER_ROLES.has(employee.role)),
      authModalOpen,
      openAuthModal: () => setAuthModalOpen(true),
      closeAuthModal: () => setAuthModalOpen(false),
      login,
      logout,
    }),
    [token, employee, authModalOpen, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
