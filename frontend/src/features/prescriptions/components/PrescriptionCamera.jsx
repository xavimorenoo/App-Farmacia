import { useEffect, useRef, useState } from 'react'
import { Camera, Plus, X } from 'lucide-react'
import { cameraAccessError } from '../model/cameraAccess'

export function PrescriptionCamera({ onCapture, onManualEntry, disabled = false, children }) {
  const [active, setActive] = useState(false)
  const [starting, setStarting] = useState(false)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState(null)
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const request = useRef(0)
  const mounted = useRef(true)
  const blocked = useRef(disabled)
  blocked.current = disabled

  useEffect(() => {
    if (active && videoRef.current && streamRef.current) {
      try { videoRef.current.srcObject = streamRef.current }
      catch { stop(); setError(cameraAccessError({ name: 'NotReadableError' })) }
    }
  }, [active])
  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false; request.current += 1; stopStream(streamRef) }
  }, [])
  useEffect(() => { if (disabled) stop() }, [disabled])

  async function start() {
    if (disabled || starting) return
    const revision = ++request.current
    setStarting(true)
    setError(null)
    try {
      if (window.isSecureContext === false) throw new DOMException('', 'InsecureContextError')
      if (!navigator.mediaDevices?.getUserMedia) throw new DOMException('', 'CameraUnavailableError')
      let stream
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      } catch (nextError) {
        if (nextError.name !== 'OverconstrainedError' || !mounted.current || revision !== request.current || blocked.current) throw nextError
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      }
      if (!mounted.current || revision !== request.current || blocked.current) { stream.getTracks().forEach((track) => track.stop()); return }
      streamRef.current = stream
      setReady(false)
      setActive(true)
    } catch (nextError) {
      if (mounted.current && revision === request.current) setError(cameraAccessError(nextError))
    } finally { if (mounted.current && revision === request.current) setStarting(false) }
  }

  function stop() {
    request.current += 1
    stopStream(streamRef)
    setActive(false)
    setStarting(false)
    setReady(false)
  }

  function capture() {
    const video = videoRef.current
    if (!video || !video.videoWidth || !video.videoHeight || !ready) return
    const revision = request.current
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const drawing = canvas.getContext('2d')
    if (!drawing) { setError(cameraAccessError()); return }
    drawing.drawImage(video, 0, 0)
    canvas.toBlob((blob) => {
      if (!mounted.current || revision !== request.current) return
      if (!blob) { setError({ title: 'No se pudo capturar la imagen', detail: 'Vuelve a intentarlo o sube una foto o PDF.' }); return }
      stop()
      onCapture(new File([blob], 'captura-receta.png', { type: 'image/png' }))
    }, 'image/png')
  }

  return <>
    <div className="camera-actions">
      {!active ? <><button type="button" className="primary-action" disabled={disabled || starting} onClick={start}><Camera />{starting ? 'Abriendo cámara...' : 'Usar cámara'}</button>{children}<button type="button" className="secondary-action" disabled={disabled || starting} onClick={onManualEntry}><Plus />Introducir manualmente</button>{starting && <button type="button" className="secondary-action" onClick={stop}><X />Cancelar cámara</button>}</> : <><button type="button" className="secondary-action" disabled={!ready || disabled} onClick={capture}><Camera />Capturar receta</button><button type="button" className="secondary-action" onClick={stop}><X />Cancelar cámara</button></>}
    </div>
    {error && <div className="inline-alert inline-alert-error" role="alert"><strong>{error.title}</strong><p>{error.detail}</p></div>}
    {active && <video className="camera-preview" ref={videoRef} autoPlay playsInline muted onLoadedData={() => setReady(true)} onError={() => { stop(); setError(cameraAccessError({ name: 'NotReadableError' })) }} />}
  </>
}

function stopStream(streamRef) {
  streamRef.current?.getTracks().forEach((track) => track.stop())
  streamRef.current = null
}
