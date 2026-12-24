import axios from 'axios'

export type Availability = 'available' | 'partial' | 'unavailable'
export type AgentStatus = 'succeeded' | 'partial' | 'failed'
export interface StockSearchResult { ticker: string; name: string | null; exchange: string | null }
export interface CompanyInfo { ticker: string; name: string | null; exchange: string | null; currency: string | null; sector: string | null; industry: string | null; country: string | null; website: string | null; summary: string | null; market_cap: number | null }
export interface PriceBar { date: string; open: number | null; high: number | null; low: number | null; close: number | null; adj_close: number | null; volume: number | null }
export interface FundamentalAnalysis { availability: Availability; metrics: Record<string, number>; missing_information: string[]; observations: string[]; note: string }
export interface TechnicalAnalysis { availability: Availability; calculated_indicators: Record<string, number>; interpretation: string; calculation_notes: string[] }
export interface NewsArticle { title: string; summary: string; publisher: string | null; url: string | null; published_at: string | null; sentiment: 'positive' | 'negative' | 'neutral' | 'unknown' }
export interface NewsAnalysis { availability: Availability; articles: NewsArticle[]; method: string; note: string }
export interface RiskAnalysis { availability: Availability; annualized_volatility_pct: number | null; maximum_drawdown_pct: number | null; risk_factors: string[]; uncertainty: string[]; conflicting_findings: string[] }
export interface ResearchResponse { ticker: string; company_info: CompanyInfo; prices: PriceBar[]; fundamental_analysis: FundamentalAnalysis | null; technical_analysis: TechnicalAnalysis | null; news_and_sentiment: NewsAnalysis | null; risk_analysis: RiskAnalysis | null; consolidated_report: string; ai_summary: string | null; report_status: 'ai_summary_available' | 'deterministic_fallback'; source_information: { provider: string; retrieved_at: string; source_urls: string[]; warnings: string[] }; agent_statuses: Record<string, { status: AgentStatus; attempts: number }> }
export interface User { id: number; name: string | null; email: string }
export interface AuthResponse { access_token: string; token_type: string; user: User }
export interface SavedStock { id: number; ticker: string; company_name: string | null; created_at: string }
export interface ResearchHistoryItem { id: number; ticker: string; company_name: string | null; status: string; created_at: string }
const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000', timeout: 60000 })
api.interceptors.request.use(config => { const token = localStorage.getItem('stock-analyst-token'); if (token) config.headers.Authorization = `Bearer ${token}`; return config })
api.interceptors.response.use(response => response, error => { if (axios.isAxiosError(error) && error.response?.status === 401) { localStorage.removeItem('stock-analyst-token'); localStorage.removeItem('stock-analyst-user'); window.dispatchEvent(new Event('stock-analyst-auth-expired')) } return Promise.reject(error) })
export const register = async (name: string, email: string, password: string) => (await api.post<User>('/api/auth/register', { name, email, password })).data
export const login = async (email: string, password: string) => (await api.post<AuthResponse>('/api/auth/login', { email, password })).data
export const searchStocks = async (query: string) => (await api.get<StockSearchResult[]>('/api/search', { params: { q: query } })).data
export const researchStock = async (ticker: string) => (await api.post<ResearchResponse>('/api/research', { ticker })).data
export const getResearchHistory = async () => (await api.get<{ items: ResearchHistoryItem[] }>('/api/research/history')).data.items
export const getResearchReport = async (id: number) => (await api.get<ResearchResponse>(`/api/research/history/${id}`)).data
export const deleteResearchReport = async (id: number) => { await api.delete(`/api/research/history/${id}`) }
export const exportResearchReport = async (id: number, format: 'markdown' | 'pdf') => (await api.get(`/api/research/history/${id}/export/${format}`, { responseType: 'blob' })).data as Blob
export const getSavedStocks = async () => (await api.get<SavedStock[]>('/api/stocks/saved')).data
export const saveStock = async (ticker: string, companyName: string | null) => (await api.post<SavedStock>('/api/stocks/saved', { ticker, company_name: companyName })).data
export const deleteSavedStock = async (id: number) => { await api.delete(`/api/stocks/saved/${id}`) }
export const getApiError = (error: unknown) => { if (axios.isAxiosError(error)) return error.response?.data?.detail || (error.code === 'ERR_NETWORK' ? 'Could not connect to the backend.' : 'The request could not be completed.'); return 'Something went wrong. Please try again.' }
