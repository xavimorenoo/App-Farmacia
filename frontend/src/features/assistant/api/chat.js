import { apiFetch, responseMessage } from '../../../shared/api/client'

export async function streamAssistant(payload, onEvent, signal) {
  const requestSignal = typeof AbortSignal.any === 'function' && typeof AbortSignal.timeout === 'function'
    ? AbortSignal.any([signal, AbortSignal.timeout(195000)].filter(Boolean)) : signal
  const response = await apiFetch('/api/chat/stream', {
    method: 'POST',
    headers: { Accept: 'text/event-stream' },
    body: JSON.stringify(payload),
    signal: requestSignal,
  })
  if (!response.ok) throw new Error(await responseMessage(response, 'El asistente local no está disponible.'))
  if (!response.body) throw new Error('El navegador no admite respuestas en streaming.')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let bytes = 0
  let completed = false
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (signal?.aborted) throw new DOMException('Consulta cancelada', 'AbortError')
      bytes += value?.byteLength || 0
      if (bytes > 262144) throw new Error('La respuesta supera el límite permitido.')
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done })
      const blocks = buffer.split(/\r?\n\r?\n/)
      buffer = blocks.pop() || ''
      for (const block of blocks) {
        const event = block.match(/^event: (.+)\r?$/m)?.[1].trim()
        const data = block.split(/\r?\n/).filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart()).join('\n')
        if (event && data) {
          if (completed) throw new Error('La respuesta del asistente no es válida.')
          const parsed = JSON.parse(data)
          if (event === 'done') completed = true
          onEvent(event, parsed)
        }
      }
      if (done) break
    }
    if (!completed || buffer.trim()) throw new Error('La consulta se ha interrumpido. Vuelve a intentarlo.')
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
