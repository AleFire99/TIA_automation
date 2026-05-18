import { useTheme } from '../theme'

export default function Field({ label, value, onChange, onBrowse, placeholder, mono, suffix, width }) {
  const { T } = useTheme()
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, width }}>
      {label && (
        <label style={{ fontSize: 11, color: T.textSecondary, fontWeight: 600,
                        letterSpacing: '0.06em', textTransform: 'uppercase' }}>
          {label}
        </label>
      )}
      <div style={{ display: 'flex', alignItems: 'stretch' }}>
        <input
          value={value}
          onChange={e => onChange?.(e.target.value)}
          placeholder={placeholder}
          style={{
            flex: 1, background: T.elevated, border: `1px solid ${T.border}`,
            borderRadius: suffix ? '6px 0 0 6px' : 6, color: T.textPrimary,
            fontFamily: mono ? "'JetBrains Mono', monospace" : 'inherit',
            fontSize: mono ? 12 : 13, padding: '8px 12px',
            outline: 'none', transition: 'border-color 0.15s',
          }}
          onFocus={e => e.target.style.borderColor = T.accent}
          onBlur={e => e.target.style.borderColor = T.border}
        />
        {suffix && (
          <button
            onClick={onBrowse}
            style={{
              background: T.elevated, border: `1px solid ${T.border}`, borderLeft: 'none',
              borderRadius: '0 6px 6px 0', padding: '8px 12px',
              color: T.textSecondary, fontSize: 12, cursor: 'pointer', whiteSpace: 'nowrap',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = T.border }}
            onMouseLeave={e => { e.currentTarget.style.background = T.elevated }}
          >
            {suffix}
          </button>
        )}
      </div>
    </div>
  )
}
