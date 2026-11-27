const officialHosts = new Set(['cima.aemps.es', 'aemps.gob.es', 'www.aemps.gob.es'])

export function safeSourceUrl(value, kind) {
  // Reject control characters intentionally before URL parsing can normalize them.
  // eslint-disable-next-line no-control-regex
  if (typeof value !== 'string' || /[\s\u0000-\u001f\\]/.test(value)) return null
  if (kind === 'calendar') return ['/calendario', '/tratamientos'].includes(value) ? value : null
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && officialHosts.has(url.hostname) && !url.username && !url.password && (!url.port || url.port === '443') ? url.href : null
  } catch { return null }
}
