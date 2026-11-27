import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'

import { mutateDoseOfflineAware } from '../../doses/api/doses'
import { getToday } from '../api/today'
import { TodayPage } from './TodayPage'

vi.mock('../../auth/model/AuthContext', () => ({
  useAuth: () => ({ user: { id: 'user-1', email: 'user@example.com' } }),
}))
vi.mock('../api/today', () => ({ getToday: vi.fn() }))
vi.mock('../../doses/api/doses', () => ({ mutateDoseOfflineAware: vi.fn() }))
vi.mock('../../../shared/offline/store', () => ({
  cacheForOffline: vi.fn().mockResolvedValue(undefined),
  readOfflineCache: vi.fn().mockResolvedValue(null),
  captureOfflineSession: vi.fn().mockResolvedValue(null),
  pendingDoseMutations: vi.fn().mockResolvedValue([]),
  isOfflineSessionCurrent: vi.fn().mockResolvedValue(true),
}))

const firstDose = {
  id: 'dose-1',
  medicine_name: 'Primera toma',
  dosage_text: '1 comprimido',
  scheduled_at: '2099-07-21T08:00:00Z',
  status: 'pending',
  version: 1,
}
const secondDose = {
  id: 'dose-2',
  medicine_name: 'Siguiente toma',
  dosage_text: '1 comprimido',
  scheduled_at: '2099-07-21T16:00:00Z',
  status: 'pending',
  version: 1,
}

let serverData

beforeEach(() => {
  serverData = {
    next_dose: firstDose,
    doses: [firstDose, secondDose],
    active_treatments: [],
    treatment_summary: { active: 0, paused: 0, completed: 0, cancelled: 0 },
    synced_at: new Date().toISOString(),
  }
  getToday.mockImplementation(async () => structuredClone(serverData))
  mutateDoseOfflineAware.mockImplementation(async (_userId, _action, dose) => {
    const updated = { ...dose, status: 'skipped', version: dose.version + 1 }
    serverData = {
      ...serverData,
      next_dose: secondDose,
      doses: serverData.doses.map((item) => item.id === dose.id ? updated : item),
    }
    return updated
  })
})

test('advances to the following dose after skipping the current one', async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><TodayPage /></MemoryRouter>
    </QueryClientProvider>,
  )

  expect(await screen.findByRole('heading', { name: 'Primera toma' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Omitir' }))

  await waitFor(() => expect(mutateDoseOfflineAware).toHaveBeenCalledWith('user-1', 'skipped', firstDose))
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Siguiente toma' })).toBeInTheDocument())
})
