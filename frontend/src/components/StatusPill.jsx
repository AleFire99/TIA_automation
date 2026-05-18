import { useTheme } from '../theme'

export default function StatusPill({ status }) {
  const { T } = useTheme()
  const map = {
    OK:         { bg: T.greenDim,  color: T.green,        label: 'OK' },
    Error:      { bg: T.redDim,    color: T.red,          label: 'Error' },
    Draft:      { bg: 'rgba(139,148,158,0.12)', color: T.textSecondary, label: 'Draft' },
    Resolved:   { bg: T.greenDim,  color: T.green,        label: 'Resolved' },
    Ambiguous:  { bg: T.amberDim,  color: T.amber,        label: 'Ambiguous' },
    Unresolved: { bg: T.redDim,    color: T.red,          label: 'Unresolved' },
    Running:    { bg: T.accentDim, color: T.accent,       label: 'Running' },
  }
  const m = map[status] || map.Draft
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 5,
      padding: '2px 8px', borderRadius: 4,
      background: m.bg, color: m.color,
      fontSize: 11, fontWeight: 600, letterSpacing: '0.04em', whiteSpace: 'nowrap',
    }}>
      <span style={{ width: 5, height: 5, borderRadius: '50%', background: m.color, flexShrink: 0 }} />
      {m.label}
    </span>
  )
}
