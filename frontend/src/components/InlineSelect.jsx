import { useTheme } from '../theme'
import { T_DARK } from '../theme'

export default function InlineSelect({ value, onChange, options }) {
  const { T } = useTheme()
  return (
    <select
      value={value}
      onChange={e => onChange(e.target.value)}
      style={{
        background: T.elevated, border: `1px solid ${T.border}`, borderRadius: 4,
        color: T.textPrimary, fontFamily: "'JetBrains Mono', monospace",
        fontSize: 11, padding: '3px 8px', cursor: 'pointer', outline: 'none',
        colorScheme: T.base === T_DARK.base ? 'dark' : 'light',
      }}
    >
      {options.map(o => (
        <option key={o} value={o} style={{ background: T.elevated, color: T.textPrimary }}>{o}</option>
      ))}
    </select>
  )
}
