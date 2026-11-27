import { HeartPulse } from 'lucide-react'

export function Brand({ compact = false }) {
  return (
    <span className="brand">
      <span className="brand-symbol" aria-hidden="true"><HeartPulse size={compact ? 22 : 25} /></span>
      <span className="brand-copy">
        <strong>App Médica</strong>
        {!compact && <small>Datos CIMA/AEMPS</small>}
      </span>
    </span>
  )
}
