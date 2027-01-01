import axios from 'axios'
import { supabase } from './supabase'

export const LONG_REQUEST_TIMEOUT_MS = 90_000
export const UPLOAD_REQUEST_TIMEOUT_MS = 120_000

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://127.0.0.1:8001/api',
  timeout: 20_000,
})

api.interceptors.request.use(async (config) => {
  let token: string | undefined

  if (supabase) {
    try {
      const session = await supabase.auth.getSession()
      token = session?.data.session?.access_token
    } catch {
      // fallback to local storage
    }
  }

  if (!token) {
    token = localStorage.getItem('pathfinder_token') || undefined
  }

  if (token) {
    config.headers.Authorization = 'Bearer ' + token
  }
  return config
})

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return 'Please check the entered information.'
    if (!error.response) return 'Cannot reach the backend. Ensure FastAPI is running on port 8001.'
  }
  if (error instanceof Error) {
    const message = error.message.trim().toLowerCase()
    if (message.includes('invalid login credentials') || message.includes('invalid email or password')) {
      return 'Invalid email or password.'
    }
    if (message.includes('email not confirmed')) {
      return 'Please confirm your email address before signing in.'
    }
    if (message.includes('email rate limit exceeded')) {
      return 'Too many login attempts. Please wait before trying again.'
    }
    return error.message
  }
  return 'Something went wrong. Please try again.'
}

export async function get<T>(path: string, params?: Record<string, unknown>): Promise<T> {
  return (await api.get<T>(path, { params })).data
}
