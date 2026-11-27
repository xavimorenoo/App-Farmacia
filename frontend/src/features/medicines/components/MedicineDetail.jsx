import { FileText, ExternalLink, RefreshCw, X } from 'lucide-react'

function formatBoolean(value, yesText, noText) {
  if (value === true) return yesText
  if (value === false) return noText
  return 'No disponible'
}

export function MedicineDetail({ medicine, status, error, onClose, onRefresh }) {
  if (status === 'idle') {
    return (
      <aside className="detail-panel detail-panel-empty">
        <h2>Detalle del medicamento</h2>
        <p>Selecciona un resultado para consultar la información detallada disponible en CIMA/AEMPS.</p>
      </aside>
    )
  }

  if (status === 'loading') {
    return (
      <aside className="detail-panel" aria-busy="true">
        <button className="icon-button" type="button" onClick={onClose} aria-label="Cerrar" title="Cerrar detalle"><X aria-hidden="true" /></button>
        <h2>Cargando detalle</h2>
        <p>Consultando el registro oficial en CIMA/AEMPS.</p>
      </aside>
    )
  }

  if (status === 'error') {
    return (
      <aside className="detail-panel state-panel-error" role="alert">
        <button className="icon-button" type="button" onClick={onClose} aria-label="Cerrar" title="Cerrar detalle"><X aria-hidden="true" /></button>
        <h2>No se pudo cargar el detalle</h2>
        <p>{error}</p>
      </aside>
    )
  }

  if (!medicine) return null

  return (
    <aside className="detail-panel">
      <div className="panel-heading"><h2>Detalle</h2><div className="button-row"><button className="icon-button" type="button" onClick={onRefresh} aria-label="Actualizar detalle" title="Actualizar desde CIMA/AEMPS"><RefreshCw /></button><button className="icon-button" type="button" onClick={onClose} aria-label="Cerrar" title="Cerrar detalle"><X aria-hidden="true" /></button></div></div>
      <p className="source">Información oficial CIMA/AEMPS · Registro {medicine.nregistro ?? 'no disponible'}</p>
      <h2>{medicine.nombre ?? 'Nombre no disponible'}</h2>

      <dl className="detail-grid">
        <div>
          <dt>Principios activos</dt>
          <dd>{medicine.principios_activos ?? 'No disponible'}</dd>
        </div>
        <div>
          <dt>Laboratorio</dt>
          <dd>{medicine.laboratorio ?? 'No disponible'}</dd>
        </div>
        <div>
          <dt>Receta</dt>
          <dd>{formatBoolean(medicine.requiere_receta, 'Requiere receta', 'No requiere receta')}</dd>
        </div>
        <div>
          <dt>Conduccion</dt>
          <dd>{formatBoolean(medicine.afecta_conduccion, 'Puede afectar', 'No informado como afectado')}</dd>
        </div>
        <div>
          <dt>Triangulo negro</dt>
          <dd>{formatBoolean(medicine.triangulo_negro, 'Seguimiento adicional', 'No informado')}</dd>
        </div>
        <div>
          <dt>Comercializacion</dt>
          <dd>{formatBoolean(medicine.comercializado, 'Comercializado', 'No comercializado')}</dd>
        </div>
      </dl>

      <div className="document-links detail-links" aria-label="Documentos oficiales">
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

      {medicine.presentaciones?.length > 0 && (
        <section className="presentations">
          <h3>Presentaciones</h3>
          <ul>
            {medicine.presentaciones.map((presentation) => (
              <li key={`${presentation.cn}-${presentation.nombre}`}>
                <span>{presentation.nombre ?? 'Presentacion sin nombre'}</span>
                <small>CN {presentation.cn ?? 'no disponible'}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
    </aside>
  )
}
