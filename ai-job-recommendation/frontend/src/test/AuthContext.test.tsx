import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from '../contexts/AuthContext'
import { get } from '../services/api'
import type { Profile } from '../types'

vi.mock('../services/api', () => ({
  get: vi.fn(),
}))

vi.mock('../services/supabase', () => ({
  supabase: null,
}))

const profile: Profile = {
  id: 'user-id',
  full_name: 'Test User',
  email: 'test@example.com',
  role: 'student',
  phone: null,
  photo_url: null,
  department: null,
  degree: null,
  college: null,
  graduation_year: null,
  current_location: null,
  preferred_location: null,
  preferred_job_type: null,
  expected_salary: null,
  technical_skills: [],
  soft_skills: [],
  certifications: [],
  projects: [],
  internship_experience: null,
  work_experience: null,
  experience_years: null,
}

function AuthControls() {
  const { profile: currentProfile, error, refresh } = useAuth()

  return (
    <>
      <button onClick={() => {
        localStorage.setItem('pathfinder_token', 'test-token')
        void refresh()
      }}>
        Refresh profile
      </button>
      {currentProfile && <span>{currentProfile.id}</span>}
      {error && <span>{error}</span>}
    </>
  )
}

function renderAuthProvider() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })

  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <AuthControls />
      </AuthProvider>
    </QueryClientProvider>
  )
}

describe('AuthProvider profile loading', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('uses the profile fetched during refresh without requesting it again', async () => {
    vi.mocked(get).mockResolvedValue(profile)
    renderAuthProvider()

    fireEvent.click(screen.getByRole('button', { name: 'Refresh profile' }))

    await waitFor(() => expect(screen.getByText('user-id')).toBeInTheDocument())
    expect(get).toHaveBeenCalledTimes(1)
  })

  it('does not repeat a failed profile request when a local token exists', async () => {
    vi.mocked(get).mockRejectedValue(new Error('Backend unavailable'))
    renderAuthProvider()

    fireEvent.click(screen.getByRole('button', { name: 'Refresh profile' }))

    await waitFor(() => expect(screen.getByText('Backend unavailable')).toBeInTheDocument())
    expect(get).toHaveBeenCalledTimes(1)
  })
})
