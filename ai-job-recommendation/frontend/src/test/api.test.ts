import { describe, expect, it } from 'vitest'
import { errorMessage } from '../services/api'

describe('errorMessage', () => {
  it('returns a clear message for invalid Supabase credentials', () => {
    expect(errorMessage(new Error('Invalid login credentials'))).toBe('Invalid email or password.')
  })

  it('returns a clear message for an unconfirmed Supabase email', () => {
    expect(errorMessage(new Error('Email not confirmed'))).toBe(
      'Please confirm your email address before signing in.',
    )
  })
})
