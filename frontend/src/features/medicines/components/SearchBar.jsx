import { useState } from 'react'
import { Search, X } from 'lucide-react'

export function SearchBar({ onSearch, onReset, isLoading }) {
  const [value, setValue] = useState('')
  const [commercialized, setCommercialized] = useState('')
  const [prescription, setPrescription] = useState('')
  const [laboratory, setLaboratory] = useState('')

  function handleSubmit(event) {
    event.preventDefault()
    onSearch(value, {
      commercialized,
      prescription,
      laboratory,
    })
  }

  function handleReset() {
    setValue('')
    setCommercialized('')
    setPrescription('')
    setLaboratory('')
    onReset?.()
  }

  return (
    <form className="search-form" onSubmit={handleSubmit}>
      <label htmlFor="medicine-search">Nombre del medicamento</label>
      <div className="search-row">
        <input
          id="medicine-search"
          name="medicine-search"
          type="search"
          placeholder="Ibuprofeno"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          disabled={isLoading}
          autoComplete="off"
        />
        <button className="button button-primary" type="submit" disabled={isLoading || !value.trim()} aria-busy={isLoading}>
          <Search aria-hidden="true" />{isLoading ? 'Buscando...' : 'Buscar'}
        </button>
        <button type="button" className="icon-button" onClick={handleReset} disabled={isLoading} aria-label="Limpiar búsqueda" title="Limpiar búsqueda">
          <X aria-hidden="true" />
        </button>
      </div>
      <div className="filter-grid">
        <label>
          Comercializacion
          <select
            value={commercialized}
            onChange={(event) => setCommercialized(event.target.value)}
            disabled={isLoading}
          >
            <option value="">Todos</option>
            <option value="true">Comercializados</option>
            <option value="false">No comercializados</option>
          </select>
        </label>
        <label>
          Receta
          <select
            value={prescription}
            onChange={(event) => setPrescription(event.target.value)}
            disabled={isLoading}
          >
            <option value="">Todos</option>
            <option value="true">Con receta</option>
            <option value="false">Sin receta</option>
          </select>
        </label>
        <label>
          Laboratorio
          <input
            type="search"
            placeholder="Cinfa"
            value={laboratory}
            onChange={(event) => setLaboratory(event.target.value)}
            disabled={isLoading}
            autoComplete="off"
          />
        </label>
      </div>
    </form>
  )
}
