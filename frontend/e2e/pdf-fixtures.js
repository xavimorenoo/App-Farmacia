import { execFileSync } from 'node:child_process'

export function prescriptionFixtures(scenario) {
  const data = execFileSync(
    'docker',
    ['compose', 'exec', '-T', '-e', 'PYTHONPATH=/app', 'backend', 'python', 'tests/pdf_fixtures.py', scenario],
    { cwd: '..', encoding: 'utf8' },
  )
  return JSON.parse(data)
}
