import { beforeEach, expect, test, vi } from 'vitest'

import { apiFetch } from '../../../shared/api/client'
import { streamAssistant } from './chat'

vi.mock('../../../shared/api/client', () => ({ apiFetch: vi.fn(), responseMessage: vi.fn() }))

beforeEach(() => { apiFetch.mockReset() })

function response(text) {
  const chunks = new TextEncoder().encode(text)
  return { ok: true, body: new ReadableStream({ start(controller) { controller.enqueue(chunks); controller.close() } }) }
}

test('parses UTF-8 CRLF events and requires final completion', async () => {
  apiFetch.mockResolvedValue(response('event: message\r\ndata: {"content":"Información"}\r\n\r\nevent: done\r\ndata: {}\r\n\r\n'))
  const event = vi.fn()
  await streamAssistant({}, event)
  expect(event).toHaveBeenCalledWith('message', { content: 'Información' })
  expect(event).toHaveBeenCalledWith('done', {})
})

test('rejects truncated or oversized responses instead of displaying a partial answer', async () => {
  apiFetch.mockResolvedValue(response('event: message\ndata: {"content":"partial"}\n\n'))
  await expect(streamAssistant({}, vi.fn())).rejects.toThrow(/interrumpido/)
  apiFetch.mockResolvedValue(response('x'.repeat(262145)))
  await expect(streamAssistant({}, vi.fn())).rejects.toThrow(/límite/)
})

test('rejects events after done and cleans up on callback failure', async () => {
  apiFetch.mockResolvedValue(response('event: done\ndata: {}\n\nevent: message\ndata: {}\n\n'))
  await expect(streamAssistant({}, vi.fn())).rejects.toThrow(/válida/)
  apiFetch.mockResolvedValue(response('event: error\ndata: {"message":"error"}\n\n'))
  await expect(streamAssistant({}, () => { throw new Error('expected') })).rejects.toThrow('expected')
})
