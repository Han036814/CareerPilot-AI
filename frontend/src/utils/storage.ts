const TOKEN_KEY = 'cp_access_token'
const REMEMBER_KEY = 'cp_remember'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string, remember = true): void {
  clearToken()
  const store = remember ? localStorage : sessionStorage
  store.setItem(TOKEN_KEY, token)
  localStorage.setItem(REMEMBER_KEY, remember ? '1' : '0')
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
}

export function isRemembered(): boolean {
  return localStorage.getItem(REMEMBER_KEY) !== '0'
}

export function setRememberPreference(remember: boolean): void {
  const token = getToken()
  if (token) {
    setToken(token, remember)
  } else {
    localStorage.setItem(REMEMBER_KEY, remember ? '1' : '0')
  }
}
