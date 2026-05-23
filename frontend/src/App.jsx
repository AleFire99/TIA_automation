import { useState, Component } from 'react'
import { ThemeProvider, useTheme } from './theme'

class ErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { err: null } }
  static getDerivedStateFromError(err) { return { err } }
  render() {
    if (this.state.err) {
      return (
        <div style={{ padding: 40, fontFamily: 'monospace', color: '#ef4444', background: '#1c1f24', minHeight: '100vh' }}>
          <div style={{ marginBottom: 12, fontSize: 16, fontWeight: 700 }}>React render error</div>
          <pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{String(this.state.err)}</pre>
        </div>
      )
    }
    return this.props.children
  }
}
import Icon from './components/Icon'
import Screen2Import  from './screens/Screen2Import'
import Screen3Resolve from './screens/Screen3Resolve'
import Screen3IOList  from './screens/Screen3IOList'
import Screen4Config  from './screens/Screen4Config'
import Screen5DocGen  from './screens/Screen5DocGen'
import Screen5Run     from './screens/Screen5Run'

const NAV = [
  { key: 'import',  label: 'Upload',    icon: 'table',    step: 1 },
  { key: 'resolve', label: 'Review',    icon: 'cpu',      step: 2 },
  { key: 'io-list', label: 'IO List',   icon: 'download', step: 3 },
  { key: 'config',  label: 'Configure', icon: 'settings', step: 4 },
  { key: 'doc-gen', label: 'Documents', icon: 'file',     step: 5 },
  { key: 'run',     label: 'Run',       icon: 'play',     step: 6 },
]

function Sidebar({ screen, onNavigate, collapsed, onToggle, xlsxLoaded }) {
  const { T, dark, setDark } = useTheme()
  const [hov, setHov] = useState(null)

  const sideW = collapsed ? 52 : 208

  // Theme-aware sidebar palette
  const S = dark ? {
    bg:         '#141720',
    border:     'rgba(255,255,255,0.07)',
    text:       '#E8ECF2',
    muted:      '#5A6478',
    hoverBg:    'rgba(255,255,255,0.06)',
    activeBg:   'rgba(196,20,0,0.18)',
    activeText: '#E8ECF2',
    hovText:    '#B0BAC8',
    stepMuted:  '#3A4155',
  } : {
    bg:         T.elevated,
    border:     T.border,
    text:       T.textPrimary,
    muted:      T.textSecondary,
    hoverBg:    'rgba(0,0,0,0.05)',
    activeBg:   'rgba(196,20,0,0.10)',
    activeText: T.textPrimary,
    hovText:    T.textPrimary,
    stepMuted:  T.textMuted,
  }

  const footerBtn = (key, icon, label, onClick) => (
    <div
      key={key}
      onMouseEnter={() => setHov(key)}
      onMouseLeave={() => setHov(null)}
      onClick={onClick}
      style={{
        display: 'flex', alignItems: 'center', gap: 10,
        padding: '8px 8px', borderRadius: 6, cursor: 'pointer',
        background: hov === key ? S.hoverBg : 'transparent',
      }}
    >
      <Icon name={icon} size={15} color={S.muted} />
      {!collapsed && <span style={{ fontSize: 12, color: S.muted, whiteSpace: 'nowrap' }}>{label}</span>}
    </div>
  )

  return (
    <div style={{
      width: sideW, minWidth: sideW, height: '100vh',
      background: S.bg,
      borderRight: `1px solid ${S.border}`,
      display: 'flex', flexDirection: 'column',
      transition: 'width 0.2s ease, min-width 0.2s ease',
      overflow: 'hidden', flexShrink: 0, userSelect: 'none',
    }}>
      {/* Logo */}
      <div style={{
        height: 52, display: 'flex', alignItems: 'center',
        padding: '0 14px', gap: 10,
        borderBottom: `1px solid ${S.border}`, flexShrink: 0,
      }}>
        <div style={{
          width: 24, height: 24, borderRadius: 6, flexShrink: 0,
          background: '#C41400', display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <Icon name="zap" size={13} color="#fff" />
        </div>
        {!collapsed && (
          <div style={{ overflow: 'hidden' }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: S.text, whiteSpace: 'nowrap', lineHeight: 1.2 }}>
              NTE Process
            </div>
            <div style={{ fontSize: 10, color: S.muted, whiteSpace: 'nowrap', letterSpacing: '0.04em' }}>
              Configurator
            </div>
          </div>
        )}
      </div>

      {/* Nav items */}
      <nav style={{ flex: 1, padding: '8px 0', display: 'flex', flexDirection: 'column', gap: 2 }}>
        {NAV.map(item => {
          const active = screen === item.key
          const locked = item.key !== 'import' && !xlsxLoaded
          return (
            <div key={item.key}
              onMouseEnter={() => !locked && setHov(item.key)}
              onMouseLeave={() => setHov(null)}
              onClick={() => !locked && onNavigate(item.key)}
              title={locked ? 'Upload an IO list first' : undefined}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                padding: '9px 14px', margin: '0 6px', borderRadius: 7,
                cursor: locked ? 'not-allowed' : 'pointer',
                opacity: locked ? 0.4 : 1,
                background: active ? S.activeBg : hov === item.key ? S.hoverBg : 'transparent',
                transition: 'background 0.15s',
              }}
            >
              <Icon
                name={item.icon} size={16}
                color={active ? '#C41400' : hov === item.key ? S.hovText : S.muted}
              />
              {!collapsed && (
                <span style={{
                  fontSize: 13, fontWeight: active ? 600 : 400,
                  color: active ? S.activeText : hov === item.key ? S.hovText : S.muted,
                  whiteSpace: 'nowrap',
                }}>
                  {item.label}
                </span>
              )}
              {!collapsed && item.step !== null && (
                <span style={{
                  marginLeft: 'auto', fontSize: 10, fontWeight: 600,
                  color: active ? '#C41400' : S.stepMuted,
                  fontFamily: "'JetBrains Mono', monospace",
                }}>
                  {item.step}
                </span>
              )}
            </div>
          )
        })}
      </nav>

      {/* Footer */}
      <div style={{
        padding: '8px 10px', borderTop: `1px solid ${S.border}`,
        display: 'flex', flexDirection: 'column', gap: 2,
      }}>
        {footerBtn('wiki', 'book', 'Library docs',
          () => window.open('http://127.0.0.1:8000', '_blank'))}
        {footerBtn('theme', dark ? 'zap' : 'circle', dark ? 'Dark mode' : 'Light mode',
          () => setDark(!dark))}
        {footerBtn('collapse', collapsed ? 'chevronRight' : 'chevronLeft', 'Collapse',
          onToggle)}
      </div>
    </div>
  )
}

function Shell() {
  const { T } = useTheme()
  const [screen, setScreen]         = useState('import')
  const [collapsed, setCollapsed]   = useState(false)
  const [rows, setRows]             = useState([])
  const [plantLoaded, setPlantLoaded] = useState(false)
  const [visited, setVisited]       = useState(() => new Set(['import']))

  const navigate = (key) => {
    setScreen(key)
    setVisited(v => { const n = new Set(v); n.add(key); return n })
  }

  const dataLoaded = plantLoaded || rows.length > 0

  return (
    <div style={{ display: 'flex', height: '100vh', overflow: 'hidden', background: T.base }}>
      <Sidebar
        screen={screen}
        onNavigate={navigate}
        collapsed={collapsed}
        onToggle={() => setCollapsed(c => !c)}
        xlsxLoaded={dataLoaded}
      />
      <main style={{ flex: 1, overflow: 'hidden', minWidth: 0, position: 'relative' }}>
        {visited.has('import')  && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'import'  ? 'block' : 'none' }}><Screen2Import  onNavigate={navigate} onXlsxLoaded={setRows} onPlantLoaded={setPlantLoaded} /></div>}
        {visited.has('resolve') && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'resolve' ? 'block' : 'none' }}><Screen3Resolve onNavigate={navigate} rows={rows} /></div>}
        {visited.has('io-list') && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'io-list' ? 'block' : 'none' }}><Screen3IOList  onNavigate={navigate} /></div>}
        {visited.has('config')  && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'config'  ? 'block' : 'none' }}><Screen4Config  onNavigate={navigate} /></div>}
        {visited.has('doc-gen') && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'doc-gen' ? 'block' : 'none' }}><Screen5DocGen  onNavigate={navigate} /></div>}
        {visited.has('run')     && <div style={{ position: 'absolute', inset: 0, overflow: 'auto', display: screen === 'run'     ? 'block' : 'none' }}><Screen5Run     onNavigate={navigate} /></div>}
      </main>
    </div>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <Shell />
      </ThemeProvider>
    </ErrorBoundary>
  )
}
