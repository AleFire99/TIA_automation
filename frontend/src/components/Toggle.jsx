import { useTheme } from '../theme'

export default function Toggle({ value, onChange, label, hint }) {
  const { T } = useTheme()
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, cursor: 'pointer' }}
         onClick={() => onChange(!value)}>
      <div style={{
        width: 36, height: 20, borderRadius: 10, flexShrink: 0, marginTop: 2,
        background: value ? T.accent : T.border, position: 'relative', transition: 'background 0.2s',
      }}>
        <div style={{
          position: 'absolute', top: 3, left: value ? 19 : 3,
          width: 14, height: 14, borderRadius: '50%',
          background: '#fff', transition: 'left 0.2s', boxShadow: '0 1px 3px rgba(0,0,0,0.4)',
        }} />
      </div>
      <div>
        <div style={{ fontSize: 13, color: T.textPrimary, fontWeight: 500 }}>{label}</div>
        {hint && <div style={{ fontSize: 11, color: T.textMuted, marginTop: 2 }}>{hint}</div>}
      </div>
    </div>
  )
}
