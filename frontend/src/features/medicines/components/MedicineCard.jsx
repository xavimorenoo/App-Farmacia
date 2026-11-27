import { FileText, ExternalLink } from 'lucide-react'

function formatCommercialStatus(value) {
  if (value === true) return 'Comercializado'
  if (value === false) return 'No comercializado'
  return 'No disponible'
}

export function MedicineCard({ medicine, onSelect, isSelected }) {
  return (
    <article className={isSelected ? 'medicine-card medicine-card-selected' : 'medicine-card'}>
      <div className="medicine-card-header">
        <div>
          <h3>{medicine.nombre ?? 'Nombre no disponible'}</h3>
          <p>Número de registro: {medicine.nregistro ?? 'No disponible'}</p>
        </div>
        <span className={medicine.comercializado ? 'status status-ok' : 'status'}>
          {formatCommercialStatus(medicine.comercializado)}
        </span>
      </div>

      <dl className="medicine-details">
        <div>
          <dt>Laboratorio</dt>
          <dd>{medicine.laboratorio ?? 'No disponible'}</dd>
        </div>
        <div>
          <dt>Estado</dt>
          <dd>{medicine.estado ?? 'No disponible'}</dd>
        </div>
      </dl>

      <button
        className="secondary-action"
        type="button"
        onClick={() => onSelect(medicine)}
        disabled={!medicine.nregistro}
      >
        <FileText aria-hidden="true" />Ver detalle
      </button>

      <div className="document-links" aria-label="Documentos oficiales">
        {medicine.prospecto_url && (
          <a href={medicine.prospecto_url} target="_blank" rel="noreferrer">
            <FileText aria-hidden="true" />Prospecto
          </a>
        )}
        {medicine.ficha_tecnica_url && (
          <a href={medicine.ficha_tecnica_url} target="_blank" rel="noreferrer">
            <ExternalLink aria-hidden="true" />Ficha técnica
          </a>
        )}
        {!medicine.prospecto_url && !medicine.ficha_tecnica_url && (
          <span>No hay enlaces documentales disponibles en esta respuesta.</span>
        )}
      </div>
    </article>
  )
}
