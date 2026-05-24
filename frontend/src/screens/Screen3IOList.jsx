import { useState, useEffect, useRef, useCallback } from 'react'
import { useTheme } from '../theme'
import { get, post, upload, downloadFile } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'

const TYPE_COLOR = { di: '#C41400', do: '#7c5cfc', ai: '#D97706', ao: '#16A34A' }

// Drop zone — tracks hover via enter/leave counter to avoid child-element flicker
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
  const [tab, setTab] = useState('designer')            // 'designer' | 'hw-check'
  const [data, setData] = useState(null)
  const [assignments, setAssignments] = useState({})
  const [jbConfig, setJbConfig] = useState({})
  const [cpuList, setCpuList] = useState([])           // [{name, model, ip}] engineer-defined
  const [deviceOrder, setDeviceOrder] = useState({})   // {cpu: {jb: [paths]}}
  const [spares, setSpares] = useState({})             // {cpu: {jb: N}}
  const [addCpuInput, setAddCpuInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadingCsv, setDownloadingCsv] = useState(false)
  const [newJbInputs, setNewJbInputs] = useState({})
  const saveTimer = useRef(null)
  // HW Check tab state
  const [amlData, setAmlData] = useState(null)
  const [amlLoading, setAmlLoading] = useState(false)
  const [checkResult, setCheckResult] = useState(null)
  const [checking, setChecking] = useState(false)
  const amlRef = useRef(null)

  useEffect(() => {
    setLoading(true)
    get('/io-list/designer')
      .then(d => {
        setData(d)
        setAssignments(d.assignments || {})
        setJbConfig(d.jb_config || {})
        setCpuList(d.cpus || [])
        setDeviceOrder(d.device_order || {})
        setSpares(d.spares || {})
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const triggerSave = useCallback((newA, newJ, newOrder, newSpares, newCpuList) => {
    if (saveTimer.current) clearTimeout(saveTimer.current)
    setSaving(true)
    saveTimer.current = setTimeout(() => {
      post('/io-list/assignments', {
        assignments: newA,
        jb_config: newJ,
        device_order: newOrder,
        spares: newSpares,
        cpu_list: newCpuList,
      }).finally(() => setSaving(false))
    }, 800)
  }, [])

  // Remove a device path from all positions in deviceOrder
  const removeFromOrder = (order, path) => {
    const out = {}
    for (const [cpu, jbs] of Object.entries(order)) {
      out[cpu] = {}
      for (const [jb, paths] of Object.entries(jbs))
        out[cpu][jb] = paths.filter(p => p !== path)
    }
    return out
  }

  const doAssign = (path, cpu, jb) => {
    const jbKey = jb || ''
    const newOrder = removeFromOrder(deviceOrder, path)
    const cpuMap = newOrder[cpu] || {}
    const updatedOrder = {
      ...newOrder,
      [cpu]: { ...cpuMap, [jbKey]: [...(cpuMap[jbKey] || []), path] },
    }
    const newA = { ...assignments, [path]: { cpu, jb: jb || null } }
    setAssignments(newA)
    setDeviceOrder(updatedOrder)
    triggerSave(newA, jbConfig, updatedOrder, spares, cpuList)
  }

  const doUnassign = (path) => {
    const newOrder = removeFromOrder(deviceOrder, path)
    const { [path]: _, ...newA } = assignments
    setAssignments(newA)
    setDeviceOrder(newOrder)
    triggerSave(newA, jbConfig, newOrder, spares, cpuList)
  }

  // Drag start — set reorder flag for cards already placed in a JB
  const handleDragStart = (e, path, isReorder = false) => {
    e.dataTransfer.setData('device_path', path)
    e.dataTransfer.setData('reorder', isReorder ? '1' : '0')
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

  // CPU management
  const addCpu = () => {
    const name = addCpuInput.trim()
    if (!name || cpuList.some(c => c.name === name)) return
    const next = [...cpuList, { name, model: '', ip: '' }]
    setCpuList(next)
    setAddCpuInput('')
    triggerSave(assignments, jbConfig, deviceOrder, spares, next)
  }

  const deleteCpu = (cpuName) => {
    if (Object.values(assignments).some(a => a.cpu === cpuName)) return
    const next = cpuList.filter(c => c.name !== cpuName)
    const { [cpuName]: _o, ...newOrder } = deviceOrder
    const { [cpuName]: _s, ...newSpares } = spares
    setCpuList(next)
    setDeviceOrder(newOrder)
    setSpares(newSpares)
    triggerSave(assignments, jbConfig, newOrder, newSpares, next)
  }

  const importCpusFromAml = () => {
    const existing = new Set(cpuList.map(c => c.name))
    const merged = [
      ...cpuList,
      ...(data?.aml_stations || [])
        .filter(s => !existing.has(s.name))
        .map(s => ({ name: s.name, model: s.model || '', ip: s.ip || '' })),
    ]
    setCpuList(merged)
    triggerSave(assignments, jbConfig, deviceOrder, spares, merged)
  }

  // JB management
  const addJB = (cpuName) => {
    const name = (newJbInputs[cpuName] || '').trim()
    if (!name) return
    const updated = { ...jbConfig, [cpuName]: [...(jbConfig[cpuName] || []), name] }
    setJbConfig(updated)
    setNewJbInputs(prev => ({ ...prev, [cpuName]: '' }))
    triggerSave(assignments, updated, deviceOrder, spares, cpuList)
  }

  // Spare channel controls
  const adjustSpare = (cpu, jb, delta) => {
    const jbKey = jb || ''
    const cur = (spares[cpu] || {})[jbKey] || 0
    const next = {
      ...spares,
      [cpu]: { ...(spares[cpu] || {}), [jbKey]: Math.max(0, cur + delta) },
    }
    setSpares(next)
    triggerSave(assignments, jbConfig, deviceOrder, next, cpuList)
  }

  // IO summary derived state
  const hasAml = (data?.aml_stations || []).length > 0
  const amlCap = (data?.aml_stations || []).reduce(
    (acc, s) => { for (const k of ['di','do','ai','ao']) acc[k] += s.totals?.[k] || 0; return acc },
    { di: 0, do: 0, ai: 0, ao: 0 }
  )
  const assignedIo = { di: 0, do: 0, ai: 0, ao: 0 }
  for (const [path, { cpu }] of Object.entries(assignments)) {
    if (!cpu) continue
    const dev = (data?.devices || []).find(d => d.path === path)
    if (!dev) continue
    for (const k of ['di','do','ai','ao']) assignedIo[k] += dev[k] || 0
  }

  const allCpus = cpuList
  const unassigned = (data?.devices || []).filter(d => !assignments[d.path])
  const byArea = unassigned.reduce((acc, d) => {
    const a = d.area || '(root)'; (acc[a] = acc[a] || []).push(d); return acc
  }, {})

  const handleAml = async (file) => {
    if (!file) return
    setAmlLoading(true); setError(null)
    try {
      const d = await upload('/upload/aml', file)
      setAmlData(d)
      setCheckResult(null)
    } catch (e) { setError(e.message) }
    finally { setAmlLoading(false) }
  }

  const runCheck = async () => {
    setChecking(true); setError(null)
    try {
      const result = await post('/aml-check', {})
      setCheckResult(result)
    } catch (e) { setError(e.message) }
    finally { setChecking(false) }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>

      {/* ── Tab bar ── */}
      <div style={{ display: 'flex', gap: 2, borderBottom: `1px solid ${T.border}`,
                    padding: '0 20px', flexShrink: 0 }}>
        {[['designer', 'IO List Designer'], ['hw-check', 'Hardware Check']].map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} style={{
            padding: '9px 14px', background: 'none', border: 'none',
            borderBottom: tab === id ? `2px solid ${T.accent}` : '2px solid transparent',
            color: tab === id ? T.accent : T.textSecondary,
            fontWeight: tab === id ? 700 : 500, fontSize: 12,
            cursor: 'pointer', transition: 'all 0.15s',
          }}>{label}</button>
        ))}
      </div>

      {tab === 'hw-check' && (
        <HwCheckTab
          T={T} amlData={amlData} amlLoading={amlLoading}
          checkResult={checkResult} checking={checking}
          amlRef={amlRef} onDrop={handleAml} onRun={runCheck}
          error={error}
        />
      )}

      {tab === 'designer' && (
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden', minHeight: 0 }}>

      {/* ── Designer header ── */}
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
              const used = assignedIo[k]
              const cap = amlCap[k]
              const over = hasAml && cap > 0 && used > cap
              return (
                <span key={k} style={{
                  fontSize: 11, fontWeight: 600, fontFamily: "'JetBrains Mono',monospace",
                  color: over ? T.red : TYPE_COLOR[k],
                }}>
                  {k.toUpperCase()} {used}{hasAml && cap > 0 ? `/${cap}` : ''}
                </span>
              )
            })}
            {saving && <span style={{ fontSize: 10, color: T.textMuted, marginLeft: 4 }}>saving…</span>}
          </div>
        )}

        <div style={{ display: 'flex', gap: 6 }}>
          <Btn size="sm" variant="secondary" disabled={downloadingCsv} onClick={() => {
            setDownloadingCsv(true)
            downloadFile('/io-list?format=csv', 'GET')
              .catch(e => setError(e.message))
              .finally(() => setDownloadingCsv(false))
          }}>
            <Icon name="download" size={12} color="currentColor" />
            {downloadingCsv ? 'Generating…' : 'Export CSV'}
          </Btn>
          <Btn size="sm" disabled={downloading} onClick={() => {
            setDownloading(true)
            downloadFile('/io-list', 'GET').catch(e => setError(e.message)).finally(() => setDownloading(false))
          }}>
            <Icon name="download" size={12} color="currentColor" />
            {downloading ? 'Generating…' : 'Export xlsx'}
          </Btn>
        </div>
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
        <div style={{ flex: 1, display: 'flex', overflow: 'hidden', minHeight: 0 }}>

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
                    <DeviceCard key={d.path} device={d}
                      onDragStart={(e, path) => handleDragStart(e, path, false)} />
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
                const amlStation = (data.aml_stations || []).find(s => s.name === cpu.name)
                const noJbDevices = (data.devices || []).filter(
                  d => assignments[d.path]?.cpu === cpu.name && !assignments[d.path]?.jb
                )
                const noJbSpares = (spares[cpu.name] || {})[''] || 0
                const hasAssignments = Object.values(assignments).some(a => a.cpu === cpu.name)

                return (
                  <div key={cpu.name} style={{ width: 264, flexShrink: 0, background: T.surface,
                                               border: `1px solid ${T.border}`, borderRadius: 8,
                                               display: 'flex', flexDirection: 'column', overflow: 'hidden',
                                               maxHeight: '100%' }}>
                    {/* CPU header */}
                    <div style={{ padding: '8px 12px', background: T.elevated,
                                  borderBottom: `1px solid ${T.border}`, flexShrink: 0,
                                  display: 'flex', alignItems: 'flex-start', gap: 4 }}>
                      <div style={{ flex: 1 }}>
                        <div style={{ fontSize: 13, fontWeight: 700, color: T.textPrimary }}>{cpu.name}</div>
                        {cpu.model && <div style={{ fontSize: 10, color: T.textMuted }}>{cpu.model}</div>}
                        {cpu.ip && <div style={{ fontSize: 10, color: T.textMuted,
                                                 fontFamily: "'JetBrains Mono',monospace" }}>{cpu.ip}</div>}
                        {hasAml && amlStation && (
                          <div style={{ fontSize: 10, color: T.textSecondary, marginTop: 2,
                                        fontFamily: "'JetBrains Mono',monospace" }}>
                            {['di','do','ai','ao'].filter(k => amlStation.totals?.[k] > 0)
                              .map(k => `${k.toUpperCase()}:${amlStation.totals[k]}`).join(' ')}
                          </div>
                        )}
                      </div>
                      {!hasAssignments && (
                        <button onClick={() => deleteCpu(cpu.name)}
                          title="Remove CPU"
                          style={{ padding: '2px 6px', background: 'transparent',
                                   border: `1px solid ${T.border}`, borderRadius: 3,
                                   color: T.textMuted, cursor: 'pointer', fontSize: 11,
                                   lineHeight: 1, flexShrink: 0 }}>
                          ×
                        </button>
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
                              <DeviceCard key={d.path} device={d}
                                onDragStart={(e, path) => handleDragStart(e, path, true)} />
                            ))}
                          </DropZone>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 4,
                                        padding: '2px 4px', marginTop: 2 }}>
                            <span style={{ flex: 1, fontSize: 10, color: T.textMuted }}>
                              {noJbSpares > 0 ? `${noJbSpares} spare${noJbSpares !== 1 ? 's' : ''}` : 'Spares'}
                            </span>
                            <SpareBtn onClick={() => adjustSpare(cpu.name, null, -1)} disabled={noJbSpares === 0} label="−" />
                            <SpareBtn onClick={() => adjustSpare(cpu.name, null, +1)} label="+" />
                          </div>
                        </div>
                      )}

                      {/* Empty CPU — no JBs yet, no devices */}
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
                        const jbSpares = (spares[cpu.name] || {})[jb] || 0
                        return (
                          <div key={jb} style={{ border: `1px solid ${T.border}`, borderRadius: 5,
                                                 overflow: 'hidden' }}>
                            <div style={{ padding: '4px 8px', background: T.base,
                                          borderBottom: `1px solid ${T.border}`,
                                          fontSize: 10, fontWeight: 700, color: T.textSecondary,
                                          textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                              {jb}
                            </div>
                            <DropZone onDrop={dropOnto(cpu.name, jb)} compact style={{ margin: 4 }}>
                              {jbDevices.map(d => (
                                <DeviceCard key={d.path} device={d}
                                  onDragStart={(e, path) => handleDragStart(e, path, true)} />
                              ))}
                            </DropZone>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 4,
                                          padding: '3px 8px', borderTop: `1px solid ${T.borderSubtle || T.border}` }}>
                              <span style={{ flex: 1, fontSize: 10, color: T.textMuted }}>
                                {jbSpares > 0 ? `${jbSpares} spare${jbSpares !== 1 ? 's' : ''}` : 'Spares'}
                              </span>
                              <SpareBtn onClick={() => adjustSpare(cpu.name, jb, -1)} disabled={jbSpares === 0} label="−" />
                              <SpareBtn onClick={() => adjustSpare(cpu.name, jb, +1)} label="+" />
                            </div>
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

              {/* ── Add CPU panel (always visible) ── */}
              <div style={{ width: 220, flexShrink: 0, paddingTop: 4 }}>
                {hasAml && (
                  <button onClick={importCpusFromAml} style={{
                    width: '100%', marginBottom: 8, padding: '6px 10px',
                    background: T.elevated, border: `1px solid ${T.border}`, borderRadius: 5,
                    color: T.textSecondary, cursor: 'pointer', fontSize: 11, fontFamily: 'inherit',
                    textAlign: 'center',
                  }}>
                    Import CPUs from AML
                  </button>
                )}
                <div style={{ fontSize: 10, fontWeight: 700, color: T.textSecondary,
                              textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6 }}>
                  Add CPU
                </div>
                <div style={{ display: 'flex', gap: 4 }}>
                  <input
                    value={addCpuInput}
                    placeholder="CPU name…"
                    onChange={e => setAddCpuInput(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && addCpu()}
                    style={{ flex: 1, background: T.surface, border: `1px solid ${T.border}`,
                             borderRadius: 4, padding: '5px 8px', fontSize: 12,
                             color: T.textPrimary, fontFamily: 'inherit', outline: 'none' }}
                  />
                  <button onClick={addCpu} style={{
                    padding: '5px 10px', background: T.elevated,
                    border: `1px solid ${T.border}`, borderRadius: 4,
                    color: T.textSecondary, cursor: 'pointer', fontSize: 13, fontFamily: 'inherit',
                  }}>+</button>
                </div>
                {cpuList.length === 0 && (
                  <div style={{ fontSize: 10, color: T.textMuted, marginTop: 8, lineHeight: 1.6 }}>
                    Add CPUs manually or upload an AML file to import from hardware config.
                  </div>
                )}
              </div>

            </div>
          </div>
        </div>
      )}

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

const CAT_COLOR = { DI: '#C41400', DO: '#7c5cfc', AI: '#D97706', AO: '#16A34A' }

function AmlFileZone({ loaded, loading, filename, onDrop, onClickRef }) {
  const { T } = useTheme()
  const [over, setOver] = useState(false)
  const counter = useRef(0)
  if (loaded) {
    return (
      <div onClick={() => onClickRef.current?.click()}
           style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '12px 14px',
                    background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`,
                    borderRadius: 8, cursor: 'pointer' }}
           title="Click to replace">
        <Icon name="check" size={15} color={T.green} />
        <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                       color: T.textPrimary, flex: 1 }}>{filename}</span>
        <Icon name="refresh" size={13} color={T.textMuted} />
      </div>
    )
  }
  return (
    <div
      onDragEnter={e => { e.preventDefault(); counter.current++; setOver(true) }}
      onDragLeave={() => { counter.current--; if (counter.current === 0) setOver(false) }}
      onDragOver={e => e.preventDefault()}
      onDrop={e => { e.preventDefault(); counter.current = 0; setOver(false); onDrop(e.dataTransfer.files[0]) }}
      onClick={() => onClickRef.current?.click()}
      style={{
        border: `2px dashed ${over ? T.accent : T.border}`, borderRadius: 8,
        padding: '28px 20px', display: 'flex', flexDirection: 'column',
        alignItems: 'center', gap: 10, cursor: loading ? 'wait' : 'pointer',
        transition: 'all 0.2s', background: over ? T.accentDim : T.elevated,
      }}
    >
      {loading
        ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
            <Icon name="loader" size={22} color={T.accent} />
          </div>
        : <Icon name="cpu" size={22} color={over ? T.accent : T.textMuted} />
      }
      <div style={{ textAlign: 'center' }}>
        <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 3,
                      color: over ? T.accent : T.textPrimary }}>
          {loading ? 'Uploading…' : 'Drop .aml here'}
        </div>
        <div style={{ fontSize: 11, color: T.textSecondary }}>Exported from TIA Portal hardware catalog</div>
      </div>
    </div>
  )
}

function CheckResultPanel({ result }) {
  const { T } = useTheme()
  const [showInfo, setShowInfo] = useState(false)
  const ok = result.ok
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{
        padding: '10px 14px', borderRadius: 6, display: 'flex', alignItems: 'center', gap: 8,
        background: ok ? T.greenDim : T.redDim,
        border: `1px solid ${ok ? 'rgba(22,163,74,0.25)' : 'rgba(220,38,38,0.25)'}`,
      }}>
        <Icon name={ok ? 'check' : 'x'} size={14} color={ok ? T.green : T.red} />
        <span style={{ fontSize: 13, fontWeight: 700, color: ok ? T.green : T.red }}>
          {ok ? 'Hardware check passed' : `${result.error_count} error${result.error_count !== 1 ? 's' : ''}`}
        </span>
        {result.warning_count > 0 && (
          <span style={{ fontSize: 12, color: T.amber, marginLeft: 4 }}>
            · {result.warning_count} warning{result.warning_count !== 1 ? 's' : ''}
          </span>
        )}
      </div>
      {result.errors.map((e, i) => (
        <div key={i} style={{ padding: '7px 12px', background: T.redDim,
                              border: `1px solid rgba(220,38,38,0.2)`, borderRadius: 5,
                              fontSize: 12, color: T.red, fontFamily: "'JetBrains Mono',monospace" }}>
          {e}
        </div>
      ))}
      {result.warnings.map((w, i) => (
        <div key={i} style={{ padding: '7px 12px', background: T.amberDim,
                              border: `1px solid rgba(200,140,0,0.2)`, borderRadius: 5,
                              fontSize: 12, color: T.amber, fontFamily: "'JetBrains Mono',monospace" }}>
          {w}
        </div>
      ))}
      {result.info.length > 0 && (
        <div>
          <button onClick={() => setShowInfo(v => !v)} style={{
            background: 'none', border: 'none', color: T.textMuted, fontSize: 11,
            cursor: 'pointer', padding: '2px 0', fontFamily: 'inherit',
          }}>
            {showInfo ? '▾' : '▸'} {result.info.length} info message{result.info.length !== 1 ? 's' : ''}
          </button>
          {showInfo && result.info.map((m, i) => (
            <div key={i} style={{ padding: '4px 10px', fontSize: 11, color: T.textSecondary,
                                  fontFamily: "'JetBrains Mono',monospace", whiteSpace: 'pre' }}>
              {m}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function HwCheckTab({ T, amlData, amlLoading, checkResult, checking, amlRef, onDrop, onRun, error }) {
  return (
    <div style={{ flex: 1, overflowY: 'auto', padding: '24px 28px',
                  display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <div style={{ fontSize: 13, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Hardware Check
        </div>
        <div style={{ fontSize: 12, color: T.textSecondary }}>
          Upload the AML hardware config to verify CPU assignments and module capacity against your IO list.
        </div>
      </div>

      <input ref={amlRef} type="file" accept=".aml" style={{ display: 'none' }}
             onChange={e => { onDrop(e.target.files[0]); e.target.value = '' }} />

      <AmlFileZone
        loaded={!!amlData} loading={amlLoading}
        filename={amlData?.filename}
        onDrop={onDrop} onClickRef={amlRef}
      />

      {amlData && (
        <div style={{ padding: '10px 14px', background: T.elevated,
                      border: `1px solid ${T.border}`, borderRadius: 6 }}>
          <div style={{ fontSize: 11, fontWeight: 600, color: T.textSecondary,
                        marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Stations
          </div>
          {(amlData.stations || []).map((s, i) => (
            <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8,
                                   padding: '5px 0', borderBottom: i < amlData.stations.length - 1
                                     ? `1px solid ${T.border}` : 'none' }}>
              <Icon name="cpu" size={12} color={T.accent} />
              <span style={{ fontSize: 12, fontWeight: 600, color: T.textPrimary,
                             fontFamily: "'JetBrains Mono',monospace" }}>
                {s.cpu?.name || s.name}
              </span>
              {s.cpu?.type_name && (
                <span style={{ fontSize: 11, color: T.textMuted }}>{s.cpu.type_name}</span>
              )}
              <span style={{ marginLeft: 'auto', fontSize: 11, fontFamily: "'JetBrains Mono',monospace",
                             color: T.textSecondary }}>
                {['DI','DO','AI','AO'].filter(k => s.totals?.[k.toLowerCase()] > 0)
                  .map(k => (
                    <span key={k} style={{ marginLeft: 8, color: CAT_COLOR[k] }}>
                      {k} {s.totals[k.toLowerCase()]}
                    </span>
                  ))}
              </span>
            </div>
          ))}
          {(!amlData.stations || amlData.stations.length === 0) && (
            <div style={{ fontSize: 12, color: T.textMuted }}>No stations found in AML.</div>
          )}
        </div>
      )}

      {amlData && (
        <Btn onClick={onRun} disabled={checking}>
          {checking ? 'Checking…' : 'Run Hardware Check'}
        </Btn>
      )}

      {checkResult && <CheckResultPanel result={checkResult} />}

      {error && (
        <div style={{ padding: '8px 12px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6,
                      fontSize: 12, color: T.red }}>
          {error}
        </div>
      )}
    </div>
  )
}

function SpareBtn({ onClick, disabled, label }) {
  const { T } = useTheme()
  return (
    <button onClick={onClick} disabled={disabled} style={{
      width: 20, height: 20, padding: 0, lineHeight: '18px', textAlign: 'center',
      background: disabled ? T.base : T.elevated,
      border: `1px solid ${T.border}`, borderRadius: 3,
      color: disabled ? T.textMuted : T.textSecondary,
      cursor: disabled ? 'default' : 'pointer', fontSize: 13, fontFamily: 'inherit',
    }}>
      {label}
    </button>
  )
}
