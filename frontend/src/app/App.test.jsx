import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { vi } from 'vitest'

import App from './App'

vi.mock('../features/auth/model/AuthContext', () => ({
  useAuth: () => ({
    status: 'ready',
    user: {
      id: 'test-user',
      email: 'xavier@example.com',
      display_name: 'Xavier Moreno',
      timezone: 'Europe/Madrid',
      role: 'user',
    },
    logout: vi.fn(),
  }),
}))

vi.mock('../features/treatments/api/treatments', () => ({
  listTreatments: vi.fn().mockResolvedValue([{
    id: 'treatment-test',
    medicine_name: 'Tratamiento de prueba',
    dosage_text: 'Pauta confirmada de prueba',
    start_date: '2026-10-10',
    end_date: '2026-10-11',
    specific_times: ['08:00'],
    frequency_type: 'specific_times',
    status: 'active',
  }]),
  createTreatment: vi.fn(),
  updateTreatment: vi.fn(),
  deleteTreatment: vi.fn(),
}))

function RouteProbe() {
  const location = useLocation()
  const navigate = useNavigate()
  return <><output data-testid="current-route">{location.pathname}{location.search}</output><output data-testid="history-state">{JSON.stringify(location.state)}</output><button onClick={() => navigate(-1)}>Retroceder prueba</button><button onClick={() => navigate(1)}>Avanzar prueba</button></>
}

function renderApp(initialEntries = ['/medicamentos']) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <App />
        <RouteProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

test('navigates between protected pages with the shared shell', async () => {
  renderApp()

  expect(await screen.findByRole('heading', { name: 'Medicamentos' })).toBeInTheDocument()
  expect(screen.getByText(/Sigue siempre la pauta indicada/i)).toBeInTheDocument()

  fireEvent.click(screen.getByRole('link', { name: /^Recetas$/i }))
  expect(await screen.findByRole('heading', { name: 'Recetas' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Medicamentos' })).not.toBeInTheDocument()
})

test('groups treatments and prescription scanning under one mobile navigation entry', async () => {
  renderApp(['/tratamientos'])
  expect(await screen.findByRole('heading', { name: 'Tratamiento de prueba' })).toBeInTheDocument()
  const navigation = within(screen.getByRole('navigation', { name: 'Navegacion movil' }))
  expect(navigation.getAllByRole('link')).toHaveLength(5)
  expect(navigation.getByRole('link', { name: 'Tratamiento', exact: true })).toHaveAttribute('aria-current', 'page')
  expect(navigation.getByRole('link', { name: 'Más', exact: true })).not.toHaveAttribute('aria-current')

  fireEvent.click(screen.getByRole('link', { name: 'Escanear receta', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Recetas', exact: true })).toBeInTheDocument()
  expect(navigation.getByRole('link', { name: 'Tratamiento', exact: true })).toHaveAttribute('aria-current', 'page')
  expect(navigation.getByRole('link', { name: 'Más', exact: true })).not.toHaveAttribute('aria-current')

  fireEvent.click(screen.getByRole('link', { name: 'Nuevo tratamiento manual', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeInTheDocument()
  expect(screen.getByTestId('current-route')).toHaveTextContent('/tratamientos?nuevo=1')
  fireEvent.click(navigation.getByRole('link', { name: 'Tratamiento', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('link', { name: 'Escanear receta', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Recetas', exact: true })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Volver a tratamientos', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
})

test('opens the manual editor from its URL and follows browser back and forward', async () => {
  renderApp(['/tratamientos'])
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Nuevo tratamiento', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeInTheDocument()
  expect(screen.getByTestId('current-route')).toHaveTextContent('/tratamientos?nuevo=1')
  expect(document.activeElement).toBe(screen.getByRole('main'))

  fireEvent.click(screen.getByRole('button', { name: 'Retroceder prueba' }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Avanzar prueba' }))
  expect(await screen.findByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
})

test('returns from editing to the treatment list without retaining edited values in a new form', async () => {
  renderApp(['/tratamientos'])
  expect(await screen.findByRole('heading', { name: 'Tratamiento de prueba' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Editar', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Editar tratamiento', exact: true })).toBeInTheDocument()
  expect(screen.getByTestId('current-route')).toHaveTextContent('/tratamientos?editar=treatment-test')
  expect(screen.getByTestId('history-state')).toHaveTextContent('null')
  expect(screen.getByLabelText('Nombre del medicamento')).toHaveValue('Tratamiento de prueba')
  const navigation = within(screen.getByRole('navigation', { name: 'Navegacion movil' }))
  fireEvent.click(navigation.getByRole('link', { name: 'Tratamiento', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Nuevo tratamiento', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeInTheDocument()
  expect(screen.getByLabelText('Nombre del medicamento')).toHaveValue('')
})

test('loads an existing editor from its URL without storing treatment fields in history', async () => {
  renderApp(['/tratamientos?editar=treatment-test'])
  expect(await screen.findByLabelText('Nombre del medicamento')).toHaveValue('Tratamiento de prueba')
  expect(screen.getByRole('heading', { name: 'Editar tratamiento', exact: true })).toBeInTheDocument()
})

test('does not open a blank creation form for an unavailable treatment', async () => {
  renderApp(['/tratamientos?editar=missing'])
  expect(await screen.findByText('El tratamiento no está disponible.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Crear tratamiento', exact: true })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Volver a tratamientos', exact: true }))
  expect(await screen.findByRole('heading', { name: 'Tratamientos', exact: true })).toBeInTheDocument()
})
