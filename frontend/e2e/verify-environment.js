import { execFileSync } from 'node:child_process'
import path from 'node:path'

export default async function verifyEnvironment(config) {
  const project = process.env.APP_MEDICA_TEST_PROJECT || ''
  const compose = process.env.COMPOSE_FILE || ''
  if (!/^app-medica-test-[a-f0-9]{12}$/.test(project)
      || process.env.COMPOSE_PROJECT_NAME !== project || path.basename(compose) !== 'compose.test.yml') {
    throw new Error('Usa python scripts/verify.py desde la raíz: los E2E requieren un proyecto desechable, no la app habitual.')
  }
  const url = new URL(config.projects[0].use.baseURL)
  if (url.hostname !== 'localhost' || url.protocol !== 'http:' || !url.port || ['8080', '8001', '8081', '5432', '5173'].includes(url.port)) {
    throw new Error('Los E2E solo admiten el origen localhost separado del ejecutor de pruebas.')
  }
  const identifiers = execFileSync('docker', ['compose', '-f', compose, '-p', project, 'ps', '-q', 'frontend', 'postgres'], { encoding: 'utf8' }).trim().split(/\r?\n/).filter(Boolean)
  if (identifiers.length !== 2) throw new Error('El entorno desechable no está arrancado.')
  const containers = JSON.parse(execFileSync('docker', ['inspect', ...identifiers], { encoding: 'utf8' }))
  const frontend = containers.find((item) => item.Config.Labels['com.docker.compose.service'] === 'frontend')
  const postgres = containers.find((item) => item.Config.Labels['com.docker.compose.service'] === 'postgres')
  if (containers.some((item) => item.Config.Labels['com.docker.compose.project'] !== project)
      || !postgres?.HostConfig.Tmpfs?.['/var/lib/postgresql/data']
      || !frontend?.NetworkSettings.Ports['8080/tcp']?.some((entry) => entry.HostIp === '127.0.0.1' && entry.HostPort === url.port)) {
    throw new Error('No se puede verificar que el navegador y PostgreSQL pertenezcan al entorno temporal.')
  }
}
