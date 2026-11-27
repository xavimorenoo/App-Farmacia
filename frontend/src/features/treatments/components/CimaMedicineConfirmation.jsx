import { CheckCircle2, ExternalLink, Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { getMedicineByRegistration, searchMedicines } from '../../medicines/api/medicamentos'

export function CimaMedicineConfirmation({ medicineName, registrationNumber, onConfirm, onSearchCompleted }) {
  const [matches, setMatches] = useState([])
  const [selection, setSelection] = useState(null)
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')
  const request = useRef(0)

  useEffect(() => {
    request.current += 1
    setStatus(registrationNumber ? 'confirmed' : 'idle')
    setSelection((current) => registrationNumber
      ? current?.nregistro === registrationNumber ? current : { nombre: medicineName, nregistro: registrationNumber }
      : null)
    setMatches([])
    setError('')
  }, [medicineName, registrationNumber])
  useEffect(() => () => { request.current += 1 }, [])

  async function findMatches() {
    const name = medicineName.trim()
    if (name.length < 2) {
      setError('Escribe al menos dos caracteres para buscar en CIMA/AEMPS.')
      return
    }
    setStatus('loading')
    const revision = ++request.current
    setError('')
    try {
      const result = await searchMedicines(name)
      if (revision !== request.current) return
      const nextMatches = (result.items || []).filter((item) => item.nregistro).slice(0, 6)
      setMatches(nextMatches)
      setStatus(nextMatches.length ? 'results' : 'empty')
      onSearchCompleted?.()
    } catch (nextError) {
      if (revision !== request.current) return
      setError(nextError.message)
      setStatus('error')
      onSearchCompleted?.()
    }
  }

  async function chooseMedicine(medicine) {
    const revision = ++request.current
    setStatus('confirming')
    setError('')
    let selected = medicine
    try {
      selected = await getMedicineByRegistration(medicine.nregistro) || medicine
    } catch {
      if (revision !== request.current) return
      setError('Se vinculó el medicamento, pero no se pudo ampliar su detalle oficial ahora mismo.')
    }
    if (revision !== request.current) return
    const confirmed = { ...medicine, ...selected }
    setSelection(confirmed)
    setMatches([])
    setStatus('confirmed')
    onConfirm(confirmed)
  }

  return (
    <section className="cima-confirmation" aria-label="Confirmar medicamento en CIMA/AEMPS">
      <div className="cima-confirmation-heading">
        <button className="button button-outline" type="button" onClick={findMatches} disabled={status === 'loading' || status === 'confirming'}><Search />{status === 'loading' ? 'Buscando...' : status === 'confirming' ? 'Cargando detalle...' : 'Buscar coincidencias CIMA'}</button>
        <small>Seleccionar un medicamento no modifica la dosis ni la pauta.</small>
      </div>
      {status === 'confirmed' && selection && <><strong className="source">Información oficial CIMA/AEMPS</strong><CimaSelection medicine={selection} /></>}
      {status === 'empty' && <p className="muted">No se encontraron coincidencias. Revisa el nombre o consulta a tu farmacia.</p>}
      {error && <div className="inline-alert inline-alert-error" role="alert">{error}</div>}
      {matches.length > 0 && <div className="cima-match-list">{matches.map((medicine) => (
        <article key={medicine.nregistro}>
          <div><strong>{medicine.nombre}</strong><small>{medicine.laboratorio || 'Laboratorio no indicado'} · N. registro {medicine.nregistro}</small></div>
          <div className="cima-match-actions">{medicine.prospecto_url && <a className="icon-button" href={medicine.prospecto_url} target="_blank" rel="noreferrer" aria-label={`Abrir prospecto de ${medicine.nombre}`}><ExternalLink /></a>}<button className="button button-primary" type="button" onClick={() => chooseMedicine(medicine)}><CheckCircle2 />Elegir</button></div>
        </article>
      ))}</div>}
    </section>
  )
}

function CimaSelection({ medicine }) {
  return (
    <div className="cima-confirmed cima-confirmed-detail"><CheckCircle2 /><div><strong>{medicine.nombre || 'Medicamento confirmado'}</strong><small>N. registro {medicine.nregistro}</small><dl>
      {medicine.principios_activos && <div><dt>Principio activo</dt><dd>{medicine.principios_activos}</dd></div>}
      {medicine.laboratorio && <div><dt>Laboratorio</dt><dd>{medicine.laboratorio}</dd></div>}
      {medicine.estado && <div><dt>Estado</dt><dd>{medicine.estado}</dd></div>}
      {typeof medicine.comercializado === 'boolean' && <div><dt>Comercialización</dt><dd>{medicine.comercializado ? 'Comercializado' : 'No comercializado'}</dd></div>}
      {typeof medicine.requiere_receta === 'boolean' && <div><dt>Receta</dt><dd>{medicine.requiere_receta ? 'Sujeto a prescripción' : 'No indicada como obligatoria'}</dd></div>}
    </dl><div className="official-links">{medicine.prospecto_url && <a href={medicine.prospecto_url} target="_blank" rel="noreferrer"><ExternalLink />Prospecto</a>}{medicine.ficha_tecnica_url && <a href={medicine.ficha_tecnica_url} target="_blank" rel="noreferrer"><ExternalLink />Ficha técnica</a>}</div></div></div>
  )
}
