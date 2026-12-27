// API client for the ClawHunt task 3/5 MVP backend.
// Contract: base URL from VITE_API_BASE_URL (default http://localhost:8000),
// every request sends `Authorization: Bearer <VITE_STAFF_TOKEN>`.
// Error body: {"code": "...", "message": "..."} — surfaced to the UI, never thrown raw.
// Full phone numbers are NEVER stored here: detokenize results live only in
// a modal's local state and are cleared when the modal closes.

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const TOKEN = import.meta.env.VITE_STAFF_TOKEN || 'demo-staff-token'

export const API_BASE_URL = BASE_URL

function buildQuery(params) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') q.set(k, v)
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

async function request(method, path, { params, body, isForm } = {}) {
  const url = `${BASE_URL}${path}${buildQuery(params)}`
  let res
  try {
    res = await fetch(url, {
      method,
      headers: {
        Authorization: `Bearer ${TOKEN}`,
        ...(body && !isForm ? { 'Content-Type': 'application/json' } : {}),
      },
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch (e) {
    throw new Error(`请求失败：无法连接后端 ${BASE_URL}（${e.message}）`)
  }
  let data = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    const err = new Error((data && data.message) || `请求失败（HTTP ${res.status}）`)
    err.code = data && data.code
    err.status = res.status
    throw err
  }
  return data
}

export const api = {
  // candidates
  listCandidates: (params) => request('GET', '/api/v1/candidates', { params }),
  getCandidate: (id) => request('GET', `/api/v1/candidates/${id}`),
  createCandidate: (body) => request('POST', '/api/v1/candidates', { body }),
  updateCandidate: (id, body) => request('PATCH', `/api/v1/candidates/${id}`, { body }),
  changeStatus: (id, body) => request('POST', `/api/v1/candidates/${id}/status`, { body }),
  confirmInterview: (id, body) => request('POST', `/api/v1/candidates/${id}/confirm-interview`, { body }),
  // leads
  listLeads: (params) => request('GET', '/api/v1/leads', { params }),
  importLeadsFile: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request('POST', '/api/v1/leads/import', { body: form, isForm: true })
  },
  // stations
  listStations: () => request('GET', '/api/v1/stations'),
  createStation: (body) => request('POST', '/api/v1/stations', { body }),
  listQuotas: (stationId) => request('GET', `/api/v1/stations/${stationId}/quotas`),
  setQuota: (stationId, body) => request('POST', `/api/v1/stations/${stationId}/quotas`, { body }),
  recommend: (params) => request('GET', '/api/v1/stations/recommend/list', { params }),
  // bookings / schedule
  listBookings: (params) => request('GET', '/api/v1/bookings', { params }),
  cancelBooking: (id) => request('POST', `/api/v1/bookings/${id}/cancel`),
  getSchedule: (params) => request('GET', '/api/v1/schedule', { params }),
  // vault (mock)
  detokenize: (body) => request('POST', '/api/v1/vault/detokenize', { body }),
  // events / webhooks
  listEvents: () => request('GET', '/api/v1/events'),
  deliverWebhooks: () => request('POST', '/api/v1/webhooks/deliver'),
  // me
  watermark: () => request('GET', '/api/v1/me/watermark'),
}
