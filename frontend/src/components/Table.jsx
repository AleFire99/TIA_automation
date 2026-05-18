import { useTheme } from '../theme'

export function Th({ children, mono, right, width }) {
  const { T } = useTheme()
  return (
    <th style={{
      padding: '8px 14px', textAlign: right ? 'right' : 'left',
      fontSize: 11, fontWeight: 600, color: T.textMuted,
      letterSpacing: '0.06em', textTransform: 'uppercase',
      borderBottom: `1px solid ${T.border}`, background: T.base,
      whiteSpace: 'nowrap', width,
      fontFamily: mono ? "'JetBrains Mono', monospace" : 'inherit',
    }}>{children}</th>
  )
}

export function Td({ children, mono, muted, right, warning }) {
  const { T } = useTheme()
  return (
    <td style={{
      padding: '9px 14px', textAlign: right ? 'right' : 'left',
      fontSize: mono ? 11 : 13,
      color: warning ? T.amber : muted ? T.textSecondary : T.textPrimary,
      fontFamily: mono ? "'JetBrains Mono', monospace" : 'inherit',
      borderBottom: `1px solid ${T.borderSubtle}`, whiteSpace: 'nowrap',
    }}>{children}</td>
  )
}
