import { CalendarDays, Clock3, Send, Trash2 } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'

import { streamAssistant } from '../api/chat'
import { EvidenceResponse } from '../components/EvidenceResponse'

const welcome = {
  role: 'assistant',
  content: 'Puedo consultar tu calendario y mostrar datos y fragmentos oficiales de CIMA/AEMPS. No interpreto síntomas ni decido cambios de pauta.',
  sources: [],
}

export function AssistantPage() {
  const location = useLocation()
  const [messages, setMessages] = useState([welcome])
  const [input, setInput] = useState('')
  const [status, setStatus] = useState('idle')
  const [tool, setTool] = useState('')
  const messagesRef = useRef(null)
  const requestRef = useRef(null)

  useEffect(() => () => { requestRef.current?.abort(); requestRef.current = null }, [])

  function clearConversation() {
    requestRef.current?.abort()
    requestRef.current = null
    setMessages([welcome])
    setInput('')
    setStatus('idle')
    setTool('')
  }

  useEffect(() => {
    const container = messagesRef.current
    container?.scrollTo?.({ top: container.scrollHeight, behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [messages, status])

  async function sendQuestion(event, suggested) {
    event?.preventDefault()
    const content = (suggested || input).trim()
    if (!content || content.length > 6000 || requestRef.current) return
    const controller = new AbortController()
    requestRef.current = controller
    const userMessage = { role: 'user', content, sources: [] }
    const conversation = [...messages, userMessage]
    setMessages(conversation)
    setInput('')
    setStatus('loading')
    setTool('')
    let answer = ''
    let evidence = []
    try {
      await streamAssistant(
        {
          messages: [{ role: 'user', content }],
          context: {
            route: location.pathname,
            nregistro: location.state?.nregistro || null,
            treatment_id: location.state?.treatmentId || null,
            date: location.state?.date || null,
          },
        },
        (eventType, data) => {
          if (requestRef.current !== controller) return
          if (eventType === 'tool') setTool(toolLabel(data.name))
          if (eventType === 'message') {
            if (!['evidence', 'refusal'].includes(data.mode) || typeof data.content !== 'string'
                || !Array.isArray(data.evidence) || data.evidence.length > 6
                || (data.mode === 'evidence' && data.evidence.length === 0)
                || (data.mode === 'refusal' && data.evidence.length !== 0)) {
              throw new Error('La respuesta no tiene un formato verificable. Actualiza la aplicación y vuelve a intentarlo.')
            }
            answer = data.content
            evidence = data.evidence
          }
          if (eventType === 'error') throw new Error(data.message)
        },
        controller.signal,
      )
      if (requestRef.current !== controller) return
      if (!answer || !Array.isArray(evidence)) throw new Error('La respuesta del asistente no es válida.')
      setMessages((current) => [...current, { role: 'assistant', content: answer, evidence }])
      setStatus('idle')
    } catch (error) {
      if (requestRef.current !== controller || error.name === 'AbortError') return
      setMessages((current) => [...current, { role: 'assistant', content: error.message, sources: [], error: true }])
      setStatus('error')
    } finally {
      if (requestRef.current === controller) {
        requestRef.current = null
        setTool('')
        setStatus((current) => current === 'loading' ? 'idle' : current)
      }
    }
  }

  return (
    <div className="assistant-page">
      <header className="assistant-header">
        <div><h1>Asistente</h1><p>Calendario y fuentes oficiales</p></div>
        <button className="button button-quiet" type="button" onClick={clearConversation}><Trash2 />Borrar sesión</button>
      </header>

      <div className="assistant-safety">Consulta a tu médico o farmacéutico ante dudas sobre síntomas, interacciones o cambios de pauta. En una urgencia, llama al 112.</div>

      <section className="chat-window" aria-live="polite">
        <div className="chat-messages" ref={messagesRef} role="log" aria-label="Conversación de consulta" aria-busy={status === 'loading'}>
          {messages.map((message, index) => (
            <article className={`chat-message chat-message-${message.role}${message.error ? ' chat-message-error' : ''}`} key={`${message.role}-${index}`}>
              <div><small className="message-origin">{message === welcome ? 'Asistente local' : message.error ? 'Aviso de la aplicación' : message.role === 'assistant' ? 'Consulta documental, sin interpretación clínica generada' : 'Datos introducidos por ti'}</small><p>{message.content}</p><EvidenceResponse evidence={message.evidence} /></div>
            </article>
          ))}
          {status === 'loading' && <article className="chat-message chat-message-assistant"><div><p>{tool ? `Consultando ${tool}...` : 'Pensando con el modelo local...'}</p></div></article>}
        </div>

        {messages.length === 1 && <div className="prompt-suggestions"><button type="button" onClick={(event) => sendQuestion(event, '¿Cuál es mi próxima toma?')}><Clock3 aria-hidden="true" />¿Cuál es mi próxima toma?</button><button type="button" onClick={(event) => sendQuestion(event, '¿Qué tomas tengo hoy?')}><CalendarDays aria-hidden="true" />¿Qué tomas tengo hoy?</button></div>}

        <form className="chat-composer" onSubmit={sendQuestion}>
          <label htmlFor="assistant-question" className="sr-only">Pregunta al asistente</label>
          <textarea id="assistant-question" value={input} maxLength={6000} onChange={(event) => setInput(event.target.value)} placeholder="Escribe tu pregunta..." rows="1" onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) sendQuestion(event) }} />
          <button type="submit" aria-label="Enviar pregunta" disabled={!input.trim() || status === 'loading'}><Send /></button>
        </form>
        <small className="chat-footnote">La conversación no se guarda. Cada pregunta consulta sus propias fuentes.</small>
      </section>
    </div>
  )
}

function toolLabel(name) {
  if (name?.includes('medicine') || name?.includes('document')) return 'CIMA/AEMPS'
  if (name?.includes('dose') || name?.includes('schedule') || name?.includes('treatment')) return 'tu calendario'
  return 'fuentes locales'
}
