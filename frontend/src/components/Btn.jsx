import { useState } from 'react'
import { useTheme } from '../theme'
import Icon from './Icon'

export default function Btn({ children, onClick, disabled, variant = 'primary', size = 'md', icon }) {
  const { T } = useTheme()
  const [hov, setHov] = useState(false)

  const styles = {
    primary:   { bg: disabled ? '#5a2020' : hov ? T.accentHover : T.accent, color: disabled ? '#8a5050' : '#fff', border: 'none' },
    secondary: { bg: hov ? T.elevated : 'transparent', color: disabled ? T.textMuted : T.textSecondary, border: `1px solid ${T.border}` },
    ghost:     { bg: hov ? 'rgba(128,128,128,0.08)' : 'transparent', color: T.textSecondary, border: 'none' },
    danger:    { bg: hov ? '#c53030' : '#991b1b', color: '#fff', border: 'none' },
  }
  const st = styles[variant] || styles.primary
  const pad = size === 'sm' ? '5px 12px' : size === 'lg' ? '11px 24px' : '8px 16px'

  return (
    <button
      onClick={disabled ? undefined : onClick}
      onMouseEnter={() => setHov(true)}
      onMouseLeave={() => setHov(false)}
      style={{
        display: 'inline-flex', alignItems: 'center', gap: 6,
        padding: pad, borderRadius: 6, fontSize: size === 'sm' ? 12 : 13,
        fontWeight: 600, cursor: disabled ? 'not-allowed' : 'pointer',
        background: st.bg, color: st.color, border: st.border,
        fontFamily: 'inherit', transition: 'all 0.15s', opacity: disabled ? 0.6 : 1,
        letterSpacing: '0.01em',
      }}
    >
      {icon && <Icon name={icon} size={14} color="currentColor" />}
      {children}
    </button>
  )
}
