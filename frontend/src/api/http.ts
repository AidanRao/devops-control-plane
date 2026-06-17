import axios from 'axios'

function currentNextPath() {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`
}

function resolveLoginUrl(error: any) {
  const detail = error?.response?.data?.detail
  if (detail && typeof detail === 'object' && typeof detail.login_url === 'string') {
    return detail.login_url
  }
  return `/auth/sso/login?next=${encodeURIComponent(currentNextPath())}`
}

// 开发环境走 Vite proxy，生产环境同源部署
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
    // 统一错误透传，具体处理交给调用方
    return Promise.reject(error)
  },
)

export default http
