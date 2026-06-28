import axios from 'axios'

function currentNextPath() {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`
}

function resolveLoginUrl(error: unknown) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (detail && typeof detail === 'object' && 'login_url' in detail) {
    const loginUrl = (detail as { login_url?: unknown }).login_url
    if (typeof loginUrl === 'string') return loginUrl
  }
  return `/auth/sso/login?next=${encodeURIComponent(currentNextPath())}`
}

const http = axios.create({
  baseURL: '/',
  timeout: 15000,
})

http.interceptors.response.use(
  (resp) => resp,
  (error) => {
    if (error?.response?.status === 401 && typeof window !== 'undefined') {
      window.location.assign(resolveLoginUrl(error))
    }
    return Promise.reject(error)
  },
)

export default http
