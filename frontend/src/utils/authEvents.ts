/** 请求弹出登录框（用于「该操作需要登录」的主动提示） */
export function requestLogin() {
  window.dispatchEvent(new Event('auth:request-login'))
}

/** 登录态失效时由 api 拦截器触发 */
export const AUTH_UNAUTHORIZED_EVENT = 'auth:unauthorized'
export const AUTH_REQUEST_LOGIN_EVENT = 'auth:request-login'
