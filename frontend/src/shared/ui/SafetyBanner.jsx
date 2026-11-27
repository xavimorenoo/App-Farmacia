import { ShieldCheck } from 'lucide-react'

export function SafetyBanner() {
  return (
    <aside className="safety-banner">
      <ShieldCheck size={18} aria-hidden="true" />
      <strong>Sigue siempre la pauta indicada por tu médico o farmacéutico.</strong>
    </aside>
  )
}
