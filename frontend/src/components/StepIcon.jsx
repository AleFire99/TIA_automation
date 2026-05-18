import { useTheme } from '../theme'
import Icon from './Icon'

export default function StepIcon({ status }) {
  const { T } = useTheme()
  const map = {
    pending: { color: T.textMuted, icon: 'circle',  bg: 'transparent' },
    running: { color: T.accent,    icon: 'loader',  bg: T.accentDim },
    done:    { color: T.green,     icon: 'check',   bg: T.greenDim },
    error:   { color: T.red,       icon: 'x',       bg: T.redDim },
    warning: { color: T.amber,     icon: 'warning', bg: T.amberDim },
  }
  const m = map[status] || map.pending
  return (
    <div style={{
      width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: m.bg, border: `2px solid ${status === 'pending' ? T.border : m.color}`,
    }}>
      <div style={status === 'running' ? { animation: 'spin 1s linear infinite', display: 'flex' } : {}}>
        <Icon name={m.icon} size={13} color={m.color} />
      </div>
    </div>
  )
}
