import { createRequire } from 'node:module'
import { mkdir, writeFile } from 'node:fs/promises'
const require = createRequire(new URL('../frontend/package.json', import.meta.url))
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')
const icons = require('lucide-react')
const root = 'docs/assets/checkpoint-4/proposal/icons'
await mkdir(root, { recursive: true })
for (const name of ['HeartPulse', 'Home', 'Pill', 'ScanLine', 'CalendarDays', 'MoreHorizontal', 'Bell', 'Bot', 'Settings', 'ClipboardList', 'ArrowRight', 'ChevronLeft', 'ChevronRight', 'Plus', 'Search', 'Upload', 'Camera', 'FileText', 'ShieldCheck', 'Wifi', 'Check', 'CircleOff', 'Clock3', 'CircleAlert', 'Send', 'X', 'ExternalLink', 'Trash2', 'UserRound', 'LogOut']) {
  await writeFile(`${root}/${name}.svg`, renderToStaticMarkup(React.createElement(icons[name], { color: '#087f8c', size: 20, strokeWidth: 1.75, 'aria-hidden': true })))
}
