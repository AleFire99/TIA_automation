import { useTheme } from '../theme'

export default function Card({ children, style }) {
  const { T } = useTheme()
  return (
    <div style={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 8, ...style }}>
      {children}
    </div>
  )
}
