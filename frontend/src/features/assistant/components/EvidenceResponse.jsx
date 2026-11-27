import { CalendarDays, Database, ExternalLink } from 'lucide-react'

import { safeSourceUrl } from '../model/sourceUrl'

const origins = {
  calendar: 'Datos de tu pauta confirmada',
  catalog: 'Metadatos oficiales CIMA/AEMPS, no consejo clínico',
  document: 'Fragmento del documento oficial, no recomendación personalizada',
}

export function EvidenceResponse({ evidence = [] }) {
  return evidence.map((item) => {
    const href = safeSourceUrl(item.source_url, item.kind)
    if (!href || !origins[item.kind] || typeof item.text !== 'string' || typeof item.title !== 'string') return null
    return <section className="assistant-evidence" key={item.id}>
      <small className="message-origin">{origins[item.kind]}</small>
      <h2>{item.title}</h2>
      {item.kind === 'document' ? <blockquote>{item.text}</blockquote> : <p>{item.text}</p>}
      <a href={href} target={href.startsWith('https:') ? '_blank' : undefined} rel="noopener noreferrer">
        {item.kind === 'calendar' ? <CalendarDays aria-hidden="true" /> : <Database aria-hidden="true" />}
        {item.source_label}<ExternalLink aria-hidden="true" />
      </a>
    </section>
  })
}
