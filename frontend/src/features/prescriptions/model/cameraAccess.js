export function cameraAccessError(error) {
  const fallback = 'Puedes subir una foto o PDF, o introducir los datos manualmente.'
  const messages = {
    InsecureContextError: ['La cámara necesita una conexión segura', 'Abre la URL privada HTTPS de la app. En el mismo PC también puedes usar http://localhost:8080.'],
    CameraUnavailableError: ['Este navegador no ofrece acceso a la cámara', 'Prueba en una ventana normal de un navegador actualizado.'],
    NotAllowedError: ['Permiso de cámara bloqueado', 'Permite la cámara en los permisos de este sitio. Revisa también Privacidad y seguridad > Cámara en Windows y el acceso de las aplicaciones de escritorio.'],
    SecurityError: ['El navegador ha bloqueado la cámara', 'Revisa los permisos del sitio y las restricciones del navegador o del equipo.'],
    NotFoundError: ['No se encontró una cámara', 'Conecta o activa una cámara y comprueba el dispositivo seleccionado en el navegador.'],
    NotReadableError: ['La cámara no está disponible', 'Puede estar ocupada o bloqueada por el sistema. Cierra otras aplicaciones que la usen, revisa su interruptor físico y los permisos de cámara de Windows, y vuelve a intentarlo.'],
    OverconstrainedError: ['La cámara no admite la captura solicitada', 'Prueba con otra cámara o revisa el dispositivo seleccionado en el navegador.'],
    AbortError: ['La cámara no pudo iniciarse', 'Vuelve a intentarlo. Si persiste, cierra otras aplicaciones que usen la cámara y comprueba sus permisos.'],
  }
  const code = Object.hasOwn(messages, error?.name) ? error.name : null
  const [title, detail] = messages[code] || ['No se pudo abrir la cámara', 'Comprueba los permisos del sitio, el dispositivo y si otra aplicación lo está usando.']
  return { title, detail: `${detail} ${fallback}` }
}
