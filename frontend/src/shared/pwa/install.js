import { useEffect, useState } from 'react'

let deferredPrompt = null

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault()
  deferredPrompt = event
  window.dispatchEvent(new Event('app-medica-installable'))
})

window.addEventListener('appinstalled', () => {
  deferredPrompt = null
  window.dispatchEvent(new Event('app-medica-installable'))
})

export function usePwaInstall() {
  const [available, setAvailable] = useState(Boolean(deferredPrompt))
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true
  useEffect(() => {
    const update = () => setAvailable(Boolean(deferredPrompt))
    window.addEventListener('app-medica-installable', update)
    return () => window.removeEventListener('app-medica-installable', update)
  }, [])
  return {
    available: available && !standalone,
    standalone,
    async install() {
      if (!deferredPrompt) return false
      await deferredPrompt.prompt()
      const choice = await deferredPrompt.userChoice
      deferredPrompt = null
      setAvailable(false)
      return choice.outcome === 'accepted'
    },
  }
}
