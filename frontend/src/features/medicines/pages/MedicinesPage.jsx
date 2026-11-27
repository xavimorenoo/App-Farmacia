import { RefreshCw, Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { getMedicineByRegistration, searchMedicines } from '../api/medicamentos'
import { MedicineCard } from '../components/MedicineCard'
import { MedicineDetail } from '../components/MedicineDetail'
import { SearchBar } from '../components/SearchBar'

export function MedicinesPage() {
  const [query, setQuery] = useState('')
  const [medicines, setMedicines] = useState([])
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')
  const [detail, setDetail] = useState(null)
  const [detailStatus, setDetailStatus] = useState('idle')
  const [detailError, setDetailError] = useState('')
  const [visibleCount, setVisibleCount] = useState(20)
  const [lastFilters, setLastFilters] = useState({})
  const searchRequest = useRef(0)
  const detailRequest = useRef(0)
  useEffect(() => () => { searchRequest.current += 1; detailRequest.current += 1 }, [])

  async function handleSearch(value, filters = {}, options = {}) {
    const normalized = value.trim()
    if (!normalized) return
    const revision = ++searchRequest.current
    closeDetail()
    setQuery(normalized)
    setLastFilters(filters)
    setStatus('loading')
    setError('')
    setMedicines([])
    setDetail(null)
    setVisibleCount(20)
    try {
      const data = await searchMedicines(normalized, filters, options)
      if (revision !== searchRequest.current) return
      setMedicines(data.items || [])
      setStatus('success')
    } catch (nextError) {
      if (revision !== searchRequest.current) return
      setError(nextError.message)
      setStatus('error')
    }
  }

  async function selectMedicine(medicine, options = {}) {
    if (!medicine.nregistro) return
    const revision = ++detailRequest.current
    setDetail(null)
    setDetailStatus('loading')
    setDetailError('')
    try {
      const selected = await getMedicineByRegistration(medicine.nregistro, options)
      if (revision !== detailRequest.current) return
      setDetail(selected)
      setDetailStatus('success')
    } catch (nextError) {
      if (revision !== detailRequest.current) return
      setDetailError(nextError.message)
      setDetailStatus('error')
    }
  }

  function closeDetail() {
    detailRequest.current += 1
    setDetail(null)
    setDetailStatus('idle')
    setDetailError('')
  }

  function resetSearch() {
    searchRequest.current += 1
    closeDetail()
    setMedicines([])
    setQuery('')
    setStatus('idle')
    setError('')
  }

  return (
    <div className="page-stack">
      <header className="page-title-row">
        <div><h1>Medicamentos</h1><p>Información oficial de CIMA/AEMPS</p></div>
      </header>
      <section className="section-panel medicine-search-panel">
        <SearchBar onSearch={handleSearch} onReset={resetSearch} isLoading={status === 'loading'} />
      </section>

      {status === 'idle' && <State icon={Search} title="Empieza con una búsqueda" text="Por ejemplo, ibuprofeno. Los datos mostrados vendrán siempre de CIMA/AEMPS." />}
      {status === 'loading' && <State loading title="Consultando CIMA/AEMPS" text="Recuperando la información oficial disponible." />}
      {status === 'error' && <State error title="No se pudo completar la búsqueda" text={error} />}
      {status === 'success' && !medicines.length && <State title="Sin resultados" text={`No se encontraron medicamentos para "${query}".`} />}

      {medicines.length > 0 && (
        <div className="medicine-results-layout">
          <section className="medicine-results-list">
            <div className="results-toolbar"><h2>Resultados ({medicines.length})</h2><small>Fuente oficial CIMA/AEMPS</small><button className="icon-button" type="button" onClick={() => handleSearch(query, lastFilters, { refresh: true })} aria-label="Actualizar resultados" title="Actualizar desde CIMA/AEMPS"><RefreshCw /></button></div>
            {medicines.slice(0, visibleCount).map((medicine) => <MedicineCard key={`${medicine.nregistro}-${medicine.nombre}`} medicine={medicine} onSelect={selectMedicine} isSelected={detail?.nregistro === medicine.nregistro} />)}
            {visibleCount < medicines.length && <button className="button button-outline medicine-load-more" type="button" onClick={() => setVisibleCount((count) => count + 20)}>Mostrar 20 resultados más</button>}
          </section>
          <MedicineDetail medicine={detail} status={detailStatus} error={detailError} onClose={closeDetail} onRefresh={() => selectMedicine(detail, { refresh: true })} />
        </div>
      )}
    </div>
  )
}

function State({ icon: Icon, title, text, loading, error }) {
  return <section className={`page-state ${error ? 'page-state-error' : ''}`}>{loading ? <span className="spinner" /> : Icon ? <Icon /> : null}<h2>{title}</h2><p>{text}</p></section>
}
