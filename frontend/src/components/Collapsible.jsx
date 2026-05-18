import { useState } from 'react'
import { useTheme } from '../theme'
import Icon from './Icon'

export default function Collapsible({ title, children, defaultOpen = true }) {
  const { T } = useTheme()
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div>
      <div onClick={() => setOpen(!open)} style={{
        display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer',
        padding: '10px 0', borderBottom: `1px solid ${T.border}`,
        marginBottom: open ? 16 : 0, userSelect: 'none',
      }}>
        <Icon name={open ? 'chevronDown' : 'chevronRight'} size={14} color={T.textSecondary} />
        <span style={{ fontSize: 12, fontWeight: 600, color: T.textSecondary,
                       letterSpacing: '0.06em', textTransform: 'uppercase' }}>
          {title}
        </span>
      </div>
      {open && children}
    </div>
  )
}
