import { useState, useEffect, useRef, useCallback } from 'react'
import { useTheme } from '../theme'
import { get, post, downloadFile } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'

const TYPE_COLOR = { di: '#C41400', do: '#7c5cfc', ai: '#D97706', ao: '#16A34A' }

// Self-contained drop zone — tracks hover via enter/leave counter to avoid child-element flicker
function DropZone({ onDrop, children, style, compact }) {
  const { T } = useTheme()
  const [over, setOver] = useState(false)
  const counter = useRef(0)
  return (
    <div
      style={{
        minHeight: compact ? 40 : 56, borderRadius: 6, padding: 6,
        background: over ? 'rgba(196,20,0,0.06)' : 'transparent',
        border: `2px dashed ${over ? T.accent : T.border}`,
        transition: 'all 0.1s', ...style,
      }}
      onDragEnter={(e) => { e.preventDefault(); counter.current++; setOver(true) }}
      onDragLeave={() => { counter.current--; if (counter.current === 0) setOver(false) }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); counter.current = 0; setOver(false); onDrop(e) }}
    >
      {children}
    </div>
  )
}

function DeviceCard({ device, onDragStart }) {
  const { T } = useTheme()
  const ioTags = ['di', 'do', 'ai', 'ao']
    .filter(k => device[k] > 0)
    .map(k => `${k.toUpperCase()}:${device[k]}`)
    .join('  ')
  return (
    <div
      draggable
      onDragStart={(e) => onDragStart(e, device.path)}
      style={{
        padding: '8px 10px', background: T.elevated, borderRadius: 5,
        border: `1px solid ${T.border}`, cursor: 'grab', userSelect: 'none',
        marginBottom: 3,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: T.textPrimary }}>{device.path}</span>
        {device.status !== 'Resolved' && (
          <span style={{ fontSize: 9, color: T.amber, fontWeight: 700, marginLeft: 4 }}>?</span>
        )}
      </div>
      <div style={{ fontSize: 10, color: T.textMuted, marginTop: 1 }}>{device.udt || '—'}</div>
      {ioTags && (
        <div style={{ fontSize: 10, color: T.textSecondary, marginTop: 3,
                      fontFamily: "'JetBrains Mono',monospace" }}>
          {ioTags}
        </div>
      )}
    </div>
  )
}

export default function Screen3IOList({ onNavigate }) {
  const { T } = useTheme()
  const [data, setData] = useState(null)
  const [assignments, setAssignments] = useState({})
  const [jbConfig, setJbConfig] = useState({})
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [downloading, setDownloading] = useState(false)
  const [newJbInputs, setNewJbInputs] = useState({})
  const [manualCpuInput, setManualCpuInput] = useState('')
  const [extraCpus, setExtraCpus] = useState([])
  const saveTimer = useRef(null)

  useEffect(() => {
    setLoading(true)
    get('/io-list/designer')
      .then(d => {
        setData(d)
        setAssignments(d.assignments || {})
        setJbConfig(d.jb_config || {})
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const triggerSave = useCallback((newA, newJ) => {
    if (saveTimer.current) clearTimeout(saveTimer.current)
    setSaving(true)
    saveTimer.current = setTimeout(() => {
      post('/io-list/assignments', { assignments: newA, jb_config: newJ })
        .finally(() => setSaving(false))
    }, 800)
  }, [])

  const doAssign = (path, cpu, jb) => {
    setAssignments(prev => {
      const next = { ...prev, [path]: { cpu, jb: jb || null } }
      triggerSave(next, jbConfig)
      return next
    })
  }

  const doUnassign = (path) => {
    setAssignments(prev => {
      const { [path]: _, ...next } = prev
      triggerSave(next, jbConfig)
      return next
    })
  }

  const handleDragStart = (e, path) => {
    e.dataTransfer.setData('device_path', path)
    e.dataTransfer.effectAllowed = 'move'
  }

  const dropOnto = (cpu, jb) => (e) => {
    const path = e.dataTransfer.getData('device_path')
    if (path) doAssign(path, cpu, jb)
  }

  const dropUnassigned = (e) => {
    const path = e.dataTransfer.getData('device_path')
    if (path) doUnassign(path)
  }

  const addJB = (cpuName) => {
    const name = (newJbInputs[cpuName] || '').trim()
    if (!name) return
    const updated = { ...jbConfig, [cpuName]: [...(jbConfig[cpuName] || []), name] }
    setJbConfig(updated)
    setNewJbInputs(prev => ({ ...prev, [cpuName]: '' }))
    triggerSave(assignments, updated)
  }

  const addCpu = () => {
    const name = manualCpuInput.trim()
    const existing = [...(data?.cpus || []).map(c => c.name), ...extraCpus]
    if (!name || existing.includes(name)) return
    setExtraCpus(prev => [...prev, name])
    setManualCpuInput('')
  }

  // IO summary
  const amlCap = (data?.cpus || []).reduce(
    (acc, c) => { for (const k of ['di','do','ai','ao']) acc[k] += c.totals?.[k] || 0; return acc },
    { di: 0, do: 0, ai: 0, ao: 0 }
  )
  const assignedIo = { di: 0, do: 0, ai: 0, ao: 0 }
  for (const [path, { cpu }] of Object.entries(assignments)) {
    if (!cpu) continue
    const dev = (data?.devices || []).find(d => d.path === path)
    if (!dev) continue
    for (const k of ['di','do','ai','ao']) assignedIo[k] += dev[k] || 0
  }

  const allCpus = [
    ...(data?.cpus || []),
    ...extraCpus.map(n => ({ name: n, model: '', ip: '', totals: {} })),
  ]
  const unassigned = (data?.devices || []).filter(d => !assignments[d.path])
  const byArea = unassigned.reduce((acc, d) => {
    const a = d.area || '(root)'; (acc[a] = acc[a] || []).push(d); return acc
  }, {})

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>

      {/* ── Header ── */}
      <div style={{ padding: '12px 20px', borderBottom: `1px solid ${T.border}`,
                    display: 'flex', alignItems: 'center', gap: 16, flexShrink: 0 }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 14, fontWeight: 700, color: T.textPrimary }}>IO List Designer</div>
          <div style={{ fontSize: 11, color: T.textSecondary }}>
            Drag device modules to CPU / JB columns · auto-saved
          </div>
        </div>

        {data && (
          <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
            {['di','do','ai','ao'].map(k => {
              const used = assignedIo[k], cap = amlCap[k]
              const over = cap > 0 && used > cap
              return (
                <span key={k} style={{
                  fontSize: 11, fontWeight: 600, fontFamily: "'JetBrains Mono',monospace",
                  color: over ? T.red : cap > 0 ? TYPE_COLOR[k] : T.textMuted,
                }}>
                  {k.toUpperCase()} {used}{cap > 0 ? `/${cap}` : ''}
                </span>
              )
            })}
            {saving && <span style={{ fontSize: 10, color: T.textMuted, marginLeft: 4 }}>saving…</span>}
          </div>
        )}

        <Btn size="sm" variant="secondary" disabled={downloading} onClick={() => {
          setDownloading(true)
          downloadFile('/io-list', 'GET').catch(e => setError(e.message)).finally(() => setDownloading(false))
        }}>
          <Icon name="download" size={12} color="currentColor" />
          {downloading ? 'Generating…' : 'Export xlsx'}
        </Btn>
      </div>

      {loading && (
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
                      color: T.textMuted, fontSize: 13 }}>
          Loading…
        </div>
      )}

      {error && (
        <div style={{ margin: '12px 20px', padding: '8px 12px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6,
                      fontSize: 12, color: T.red }}>
          {error}
        </div>
      )}

      {data && (
        <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>

          {/* ── Unassigned panel ── */}
          <div style={{ width: 256, flexShrink: 0, borderRight: `1px solid ${T.border}`,
                        display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            <div style={{ padding: '8px 12px', borderBottom: `1px solid ${T.border}`, flexShrink: 0 }}>
              <span style={{ fontSize: 10, fontWeight: 700, color: T.textSecondary,
                             textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                Unassigned
              </span>
              <span style={{ marginLeft: 6, fontSize: 11, color: T.textMuted }}>
                ({unassigned.length})
              </span>
            </div>
            <DropZone onDrop={dropUnassigned} style={{ flex: 1, margin: 8, overflowY: 'auto',
                                                       minHeight: 0, border: 'none',
                                                       background: 'transparent' }}>
              {Object.entries(byArea).sort(([a],[b]) => a.localeCompare(b)).map(([area, devs]) => (
                <div key={area} style={{ marginBottom: 10 }}>
                  <div style={{ fontSize: 9, fontWeight: 700, color: T.accent,
                                textTransform: 'uppercase', letterSpacing: '0.08em',
                                marginBottom: 4, paddingLeft: 2 }}>
                    {area}
                  </div>
                  {devs.map(d => (
                    <DeviceCard key={d.path} device={d} onDragStart={handleDragStart} />
                  ))}
                </div>
              ))}
              {unassigned.length === 0 && (
                <div style={{ textAlign: 'center', color: T.textMuted, fontSize: 11, paddingTop: 20 }}>
                  All devices assigned
                </div>
              )}
            </DropZone>
          </div>

          {/* ── CPU columns ── */}
          <div style={{ flex: 1, overflowX: 'auto', overflowY: 'hidden' }}>
            <div style={{ display: 'flex', gap: 10, padding: 12, height: '100%',
                          alignItems: 'flex-start', minWidth: 'max-content' }}>

              {allCpus.map(cpu => {
                const jbs = jbConfig[cpu.name] || []
                const noJbDevices = (data.devices || []).filter(
                  d => assignments[d.path]?.cpu === cpu.name && !assignments[d.path]?.jb
                )
                return (
                  <div key={cpu.name} style={{ width: 264, flexShrink: 0, background: T.surface,
                                               border: `1px solid ${T.border}`, borderRadius: 8,
                                               display: 'flex', flexDirection: 'column', overflow: 'hidden',
                                               maxHeight: '100%' }}>
                    {/* CPU header */}
                    <div style={{ padding: '8px 12px', background: T.elevated,
                                  borderBottom: `1px solid ${T.border}`, flexShrink: 0 }}>
                      <div style={{ fontSize: 13, fontWeight: 700, color: T.textPrimary }}>{cpu.name}</div>
                      {cpu.model && <div style={{ fontSize: 10, color: T.textMuted }}>{cpu.model}</div>}
                      {cpu.ip && <div style={{ fontSize: 10, color: T.textMuted, fontFamily: "'JetBrains Mono',monospace" }}>{cpu.ip}</div>}
                      {cpu.totals && Object.values(cpu.totals).some(v => v > 0) && (
                        <div style={{ fontSize: 10, color: T.textSecondary, marginTop: 2,
                                      fontFamily: "'JetBrains Mono',monospace" }}>
                          cap: {['di','do','ai','ao'].filter(k => cpu.totals[k] > 0)
                            .map(k => `${k.toUpperCase()}:${cpu.totals[k]}`).join(' ')}
                        </div>
                      )}
                    </div>

                    <div style={{ flex: 1, overflowY: 'auto', padding: '6px 8px',
                                  display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {/* No-JB zone */}
                      {(jbs.length > 0 || noJbDevices.length > 0) && (
                        <div>
                          {jbs.length > 0 && (
                            <div style={{ fontSize: 9, fontWeight: 700, color: T.textMuted,
                                          textTransform: 'uppercase', letterSpacing: '0.07em',
                                          marginBottom: 3 }}>
                              No JB
                            </div>
                          )}
                          <DropZone onDrop={dropOnto(cpu.name, null)} compact>
                            {noJbDevices.map(d => (
                              <DeviceCard key={d.path} device={d} onDragStart={handleDragStart} />
                            ))}
                          </DropZone>
                        </div>
                      )}

                      {/* No-JB zone when no JBs yet */}
                      {jbs.length === 0 && noJbDevices.length === 0 && (
                        <DropZone onDrop={dropOnto(cpu.name, null)}>
                          <div style={{ fontSize: 10, color: T.textMuted, textAlign: 'center', paddingTop: 6 }}>
                            Drop devices here
                          </div>
                        </DropZone>
                      )}

                      {/* JB sections */}
                      {jbs.map(jb => {
                        const jbDevices = (data.devices || []).filter(
                          d => assignments[d.path]?.cpu === cpu.name && assignments[d.path]?.jb === jb
                        )
                        return (
                          <div key={jb} style={{ border: `1px solid ${T.border}`, borderRadius: 5,
                                                 overflow: 'hidden' }}>
                            <div style={{ padding: '4px 8px', background: T.base,
                                          borderBottom: `1px solid ${T.border}`,
                                          fontSize: 10, fontWeight: 700, color: T.textSecondary,
                                          textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                              {jb}
                            </div>
                            <DropZone onDrop={dropOnto(cpu.name, jb)} compact
                                      style={{ margin: 4 }}>
                              {jbDevices.map(d => (
                                <DeviceCard key={d.path} device={d} onDragStart={handleDragStart} />
                              ))}
                            </DropZone>
                          </div>
                        )
                      })}

                      {/* Add JB row */}
                      <div style={{ display: 'flex', gap: 4, paddingTop: 2, flexShrink: 0 }}>
                        <input
                          value={newJbInputs[cpu.name] || ''}
                          placeholder="JB name…"
                          onChange={e => setNewJbInputs(p => ({ ...p, [cpu.name]: e.target.value }))}
                          onKeyDown={e => e.key === 'Enter' && addJB(cpu.name)}
                          style={{ flex: 1, background: T.base, border: `1px solid ${T.border}`,
                                   borderRadius: 4, padding: '4px 7px', fontSize: 11,
                                   color: T.textPrimary, fontFamily: 'inherit', outline: 'none' }}
                        />
                        <button onClick={() => addJB(cpu.name)} style={{
                          padding: '4px 8px', background: T.elevated,
                          border: `1px solid ${T.border}`, borderRadius: 4,
                          color: T.textSecondary, cursor: 'pointer', fontSize: 11, fontFamily: 'inherit',
                        }}>
                          + JB
                        </button>
                      </div>
                    </div>
                  </div>
                )
              })}

              {/* Add CPU manually */}
              <div style={{ width: 200, flexShrink: 0, paddingTop: 4 }}>
                <div style={{ fontSize: 10, fontWeight: 600, color: T.textMuted,
                              textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6 }}>
                  {allCpus.length === 0 ? 'No CPUs loaded' : 'Add CPU'}
                </div>
                <div style={{ display: 'flex', gap: 4 }}>
                  <input
                    value={manualCpuInput}
                    placeholder="CPU name…"
                    onChange={e => setManualCpuInput(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && addCpu()}
                    style={{ flex: 1, background: T.surface, border: `1px solid ${T.border}`,
                             borderRadius: 4, padding: '5px 8px', fontSize: 12,
                             color: T.textPrimary, fontFamily: 'inherit', outline: 'none' }}
                  />
                  <button onClick={addCpu} style={{
                    padding: '5px 8px', background: T.elevated,
                    border: `1px solid ${T.border}`, borderRadius: 4,
                    color: T.textSecondary, cursor: 'pointer', fontSize: 12, fontFamily: 'inherit',
                  }}>+</button>
                </div>
                {data.cpus.length === 0 && (
                  <div style={{ fontSize: 10, color: T.textMuted, marginTop: 6, lineHeight: 1.5 }}>
                    Upload an AML file to auto-populate CPUs from hardware config.
                  </div>
                )}
              </div>

            </div>
          </div>
        </div>
      )}

      {/* ── Navigation ── */}
      <div style={{ padding: '10px 20px', borderTop: `1px solid ${T.border}`, flexShrink: 0,
                    display: 'flex', justifyContent: 'space-between' }}>
        <Btn variant="ghost" onClick={() => onNavigate('resolve')}>
          <Icon name="chevronLeft" size={13} color="currentColor" /> Back
        </Btn>
        <Btn onClick={() => onNavigate('config')}>
          Continue <Icon name="chevronRight" size={13} color="currentColor" />
        </Btn>
      </div>
    </div>
  )
}
