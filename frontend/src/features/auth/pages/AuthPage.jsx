import { AccessPanel } from '../components/AccessPanel'
import { RecoveryFlow } from '../components/RecoveryFlow'

export function AuthPage({ mode = 'login' }) {
  return mode === 'recover' ? <RecoveryFlow /> : <AccessPanel mode={mode} />
}
