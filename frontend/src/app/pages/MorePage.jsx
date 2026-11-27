import { ArrowRight, BellRing, Bot, Settings } from 'lucide-react'
import { Link } from 'react-router-dom'

export function MorePage() {
  const links = [
    ['/proximas-tomas', 'Próximas tomas', 'Consulta las dosis pendientes.', BellRing],
    ['/asistente', 'Asistente local', 'Pregunta por calendario y CIMA/AEMPS.', Bot],
    ['/preferencias', 'Preferencias', 'Notificaciones, PWA y seguridad.', Settings],
  ]
  return <div className="page-stack"><header className="page-title-row"><h1>Más opciones</h1></header><section className="section-panel more-links">{links.map(([path, title, text, Icon]) => <Link to={path} key={path}><span><Icon /></span><div><strong>{title}</strong><small>{text}</small></div><ArrowRight /></Link>)}</section></div>
}
