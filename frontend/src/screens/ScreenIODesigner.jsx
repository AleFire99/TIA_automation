import { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { useTheme } from '../theme'
import { get, post, downloadFile } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'

const TYPE_COLOR = { di: '#C41400', do: '#7c5cfc', ai: '#D97706', ao: '#16A34A' }
const IO_PREFIXES = { DI: '%I', DO: '%Q', AI: '%IW', AO: '%QW' }

const UDT_LABELS = {
  UDT_SS_Valve:         'SS Butterfly Valve',
  UDT_DS_Valve:         'DS Butterfly Valve',
  UDT_Pinch_Valve:      'Pinch Valve',
  UDT_Solenoid_valve:   'Solenoid Valve',
  UDT_Gate_Door:        'Gate / Door',
  UDT_Pinch_diverter:   'Pinch Diverter',
  UDT_PTD_IO:           'Plug-Type Diverter',
  UDT_Filter_1_sleeve:  'Filter (1-sleeve)',
  UDT_Filter_2_sleeves: 'Filter (2-sleeves)',
  UDT_Load_cells:       'Load Cells',
  UDT_Nolvac:           'Nolvac',
}
function deviceTypeLabel(udt) {
  return udt ? (UDT_LABELS[udt] ?? udt.replace(/^UDT_/, '').replace(/_/g, ' ')) : '—'
}

// ── helpers ───────────────────────────────────────────────────────────────────

// startBytes: { DI: number, DO: number, AI: number, AO: number } — per-CPU start offsets
function autoAssignAddresses(signals, startBytes) {
  const counters = {}
  const result = {}
  for (const sig of signals) {
    const t = sig.io_type.toUpperCase()
    if (!(t in counters)) {
      const start = parseInt(startBytes[t] ?? '0', 10) || 0
      counters[t] = (t === 'DI' || t === 'DO') ? { byte: start, bit: 0 } : { byte: start }
    }
    const c = counters[t]
    if (t === 'DI' || t === 'DO') {
      result[sig.tag_name] = `${t === 'DI' ? '%I' : '%Q'}${c.byte}.${c.bit}`
      if (++c.bit > 7) { c.bit = 0; c.byte++ }
    } else {
      result[sig.tag_name] = `${t === 'AI' ? '%IW' : '%QW'}${c.byte}`
      c.byte += 2
    }
  }
  return result
}

function groupByDevice(signals) {
  const map = {}
  for (const sig of signals) {
    const dev = sig.tag_name.split('.').slice(0, -1).join('.') || sig.tag_name
    ;(map[dev] = map[dev] || []).push(sig)
  }
  return Object.entries(map)
}

// ── sub-components ────────────────────────────────────────────────────────────

function DropZone({ onDrop, children, style, compact }) {
  const { T } = useTheme()
  const [over, setOver] = useState(false)
  const counter = useRef(0)
  return (
    <div
      style={{
        minHeight: compact ? 36 : 52, borderRadius: 6, padding: 6,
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

function DeviceCard({ device, onDragStart, addresses, dupTagNames }) {
  const { T } = useTheme()
  const ioTags = ['di', 'do', 'ai', 'ao']
    .filter(k => device[k] > 0)
    .map(k => `${k.toUpperCase()}:${device[k]}`)
    .join('  ')
  const addressedSigs = (device.signals || []).filter(s => addresses?.[s.tag_name])
  const hasDup = addressedSigs.some(s => dupTagNames?.has(s.tag_name))
  return (
    <div
      draggable
      onDragStart={(e) => onDragStart(e, device.path)}
      style={{
        padding: '9px 12px', background: T.elevated, borderRadius: 6,
        border: `1px solid ${hasDup ? '#ef4444' : T.border}`, cursor: 'grab', userSelect: 'none',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: T.textPrimary }}>{device.path}</span>
        {device.status !== 'Resolved' && (
          <span style={{ fontSize: 10, color: T.amber, fontWeight: 700 }}>?</span>
        )}
      </div>
      {device.description && (
        <div style={{ fontSize: 10, color: T.textMuted, marginTop: 2, lineHeight: 1.3 }}>
          {device.description}
        </div>
      )}
      <div style={{ fontSize: 10, color: T.textMuted, marginTop: 1 }}>{deviceTypeLabel(device.udt)}</div>
      {ioTags && (
        <div style={{ fontSize: 10, color: T.textSecondary, marginTop: 4,
                      fontFamily: "'JetBrains Mono',monospace" }}>
          {ioTags}
        </div>
      )}
      {addressedSigs.length > 0 && (
        <div style={{ marginTop: 5, paddingTop: 5, borderTop: `1px solid ${T.border}` }}>
          {addressedSigs.map(sig => {
            const sigDup = dupTagNames?.has(sig.tag_name)
            return (
              <div key={sig.tag_name} style={{ display: 'flex', alignItems: 'center',
                                                gap: 5, marginBottom: 2 }}>
                <span style={{ fontSize: 9, fontWeight: 700,
                               color: TYPE_COLOR[sig.io_type.toLowerCase()],
                               minWidth: 20, textAlign: 'center' }}>
                  {sig.io_type}
                </span>
                <span style={{ flex: 1, fontSize: 9, color: T.textMuted,
                               fontFamily: "'JetBrains Mono',monospace" }}>
                  {sig.device_type}{sig.device_n}
                </span>
                <span style={{ fontSize: 9, fontFamily: "'JetBrains Mono',monospace",
                               color: sigDup ? '#ef4444' : T.textSecondary,
                               fontWeight: sigDup ? 700 : 400 }}>
                  {addresses[sig.tag_name]}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function GhostBtn({ onClick, title, children, danger }) {
  const { T } = useTheme()
  const [hov, setHov] = useState(false)
  return (
    <button
      onClick={onClick} title={title}
      onMouseEnter={() => setHov(true)}
      onMouseLeave={() => setHov(false)}
      style={{
        background: 'none', border: 'none', padding: 4, borderRadius: 4,
        cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: hov && danger ? T.red : T.textMuted,
        opacity: hov ? 1 : 0.45,
        transition: 'opacity 0.15s, color 0.15s',
      }}
    >
      {children}
    </button>
  )
}

function AddressModal({ cpu, jb, signals, addresses, dupTagNames, autoByteInputs, onFill, onAddress, onAutoByteChange, onClose }) {
  const { T } = useTheme()
  const inputs = signals.filter(s => s.io_type === 'DI' || s.io_type === 'AI')
  const outputs = signals.filter(s => s.io_type === 'DO' || s.io_type === 'AO')
  const allTypes = [...new Set(signals.map(s => s.io_type))]
  const label = jb === null ? 'All panels' : (jb || 'Main panel')

  const AutoRow = () => (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center',
                  padding: '12px 16px', background: T.base, borderRadius: 6, marginBottom: 20 }}>
      {allTypes.map(t => {
        const bKey = `${cpu}__${t}`
        const isWord = t === 'AI' || t === 'AO'
        return (
          <div key={t} style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <span style={{ fontSize: 10, fontWeight: 700, color: TYPE_COLOR[t.toLowerCase()] }}>
              {t} {isWord ? 'word' : 'byte'}
            </span>
            <input
              type="number" min="0"
              value={autoByteInputs[bKey] ?? '0'}
              onChange={e => onAutoByteChange(bKey, e.target.value)}
              style={{
                width: 48, background: T.surface, border: `1px solid ${T.border}`,
                borderRadius: 4, padding: '3px 6px', fontSize: 11,
                color: T.textPrimary, fontFamily: "'JetBrains Mono',monospace", outline: 'none',
              }}
            />
          </div>
        )
      })}
      <Btn size="sm" onClick={() => onFill(signals)}>
        <Icon name="zap" size={12} color="currentColor" />
        Auto-fill
      </Btn>
    </div>
  )

  const SignalGroup = ({ sigs }) => {
    const groups = groupByDevice(sigs)
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {groups.map(([dev, devSigs]) => (
          <div key={dev}>
            <div style={{ fontSize: 10, fontWeight: 700, color: T.textMuted,
                          textTransform: 'uppercase', letterSpacing: '0.07em',
                          marginBottom: 5 }}>
              {dev.split('.').pop()}
            </div>
            {devSigs.map(sig => {
              const color = TYPE_COLOR[sig.io_type.toLowerCase()] || T.textSecondary
              const isDup = dupTagNames?.has(sig.tag_name)
              return (
                <div key={sig.tag_name} style={{ display: 'flex', alignItems: 'center',
                                                  gap: 8, marginBottom: 4 }}>
                  <span style={{
                    fontSize: 9, fontWeight: 700, color, background: `${color}18`,
                    padding: '2px 5px', borderRadius: 3, flexShrink: 0, minWidth: 24,
                    textAlign: 'center', fontFamily: "'JetBrains Mono',monospace",
                  }}>
                    {sig.io_type}
                  </span>
                  <span style={{
                    flex: 1, fontSize: 11, color: T.textSecondary,
                    fontFamily: "'JetBrains Mono',monospace",
                    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    minWidth: 0,
                  }}>
                    {sig.device_type}{sig.device_n}
                  </span>
                  <input
                    value={addresses[sig.tag_name] || ''}
                    placeholder={IO_PREFIXES[sig.io_type] || '%I'}
                    onChange={e => onAddress(sig.tag_name, e.target.value)}
                    style={{
                      width: 88, background: T.base, borderRadius: 4, padding: '3px 7px', fontSize: 11,
                      color: isDup ? '#ef4444' : T.textPrimary,
                      border: `1px solid ${isDup ? '#ef4444' : T.border}`,
                      fontFamily: "'JetBrains Mono',monospace",
                      outline: 'none', flexShrink: 0,
                    }}
                  />
                </div>
              )
            })}
          </div>
        ))}
        {sigs.length === 0 && (
          <div style={{ fontSize: 11, color: T.textMuted, paddingTop: 8 }}>—</div>
        )}
      </div>
    )
  }

  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000,
      }}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: T.surface, borderRadius: 10, border: `1px solid ${T.border}`,
          padding: 24, width: 720, maxWidth: '92vw',
          maxHeight: '80vh', display: 'flex', flexDirection: 'column',
          boxShadow: '0 12px 40px rgba(0,0,0,0.2)',
        }}
      >
        {/* Modal header */}
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, marginBottom: 16, flexShrink: 0 }}>
          <div style={{ fontSize: 15, fontWeight: 700, color: T.textPrimary }}>
            Addresses
          </div>
          <div style={{ fontSize: 12, color: T.textMuted }}>
            {cpu} / {label} · {signals.length} signals
          </div>
          <div style={{ flex: 1 }} />
          <GhostBtn onClick={onClose} title="Close">
            <Icon name="x" size={18} color="currentColor" />
          </GhostBtn>
        </div>

        <AutoRow />

        {/* Split columns */}
        <div style={{ display: 'flex', gap: 20, overflow: 'auto', flex: 1, minHeight: 0 }}>
          {/* Inputs */}
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 10, fontWeight: 700, color: T.textMuted,
                          textTransform: 'uppercase', letterSpacing: '0.08em',
                          marginBottom: 10, paddingBottom: 6,
                          borderBottom: `1px solid ${T.border}` }}>
              Inputs · DI / AI
            </div>
            <SignalGroup sigs={inputs} />
          </div>
          {/* Divider */}
          <div style={{ width: 1, background: T.border, flexShrink: 0 }} />
          {/* Outputs */}
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 10, fontWeight: 700, color: T.textMuted,
                          textTransform: 'uppercase', letterSpacing: '0.08em',
                          marginBottom: 10, paddingBottom: 6,
                          borderBottom: `1px solid ${T.border}` }}>
              Outputs · DO / AO
            </div>
            <SignalGroup sigs={outputs} />
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', paddingTop: 16, flexShrink: 0 }}>
          <Btn onClick={onClose}>Close</Btn>
        </div>
      </div>
    </div>
  )
}

function ConfirmDeleteModal({ info, onConfirm, onCancel }) {
  const { T } = useTheme()
  return (
    <div
      onClick={onCancel}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000,
      }}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: T.surface, borderRadius: 10, border: `1px solid ${T.border}`,
          padding: 24, width: 360, boxShadow: '0 12px 40px rgba(0,0,0,0.25)',
        }}
      >
        <div style={{ fontSize: 15, fontWeight: 700, color: T.textPrimary, marginBottom: 10 }}>
          Delete {info.type === 'cpu' ? 'PLC' : 'JB'} "{info.name}"?
        </div>
        {info.assignedCount > 0 && (
          <div style={{ fontSize: 12, color: T.amber, marginBottom: 16, lineHeight: 1.5 }}>
            {info.assignedCount} device{info.assignedCount !== 1 ? 's' : ''} assigned here will be unassigned.
          </div>
        )}
        {info.assignedCount === 0 && (
          <div style={{ fontSize: 12, color: T.textMuted, marginBottom: 16 }}>
            This action can be undone.
          </div>
        )}
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <Btn variant="ghost" onClick={onCancel}>Cancel</Btn>
          <Btn variant="danger" onClick={onConfirm}>Delete</Btn>
        </div>
      </div>
    </div>
  )
}

function SpareAdvisoryModal({ totals, pct, onPctChange, onClose }) {
  const { T } = useTheme()
  const types = ['DI', 'DO', 'AI', 'AO'].filter(t => totals[t.toLowerCase()] > 0)
  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000,
      }}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: T.surface, borderRadius: 10, border: `1px solid ${T.border}`,
          padding: 24, width: 380, boxShadow: '0 12px 40px rgba(0,0,0,0.2)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 20 }}>
          <Icon name="lightbulb" size={16} color={T.amber} />
          <div style={{ fontSize: 15, fontWeight: 700, color: T.textPrimary }}>Spare Capacity Advisory</div>
          <div style={{ flex: 1 }} />
          <GhostBtn onClick={onClose} title="Close">
            <Icon name="x" size={18} color="currentColor" />
          </GhostBtn>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
          <span style={{ fontSize: 12, color: T.textSecondary }}>Reserve</span>
          <input
            type="number" min="0" max="100" value={pct}
            onChange={e => onPctChange(Number(e.target.value) || 0)}
            style={{
              width: 56, background: T.base, border: `1px solid ${T.border}`,
              borderRadius: 4, padding: '4px 8px', fontSize: 13, fontWeight: 700,
              color: T.textPrimary, fontFamily: "'JetBrains Mono',monospace",
              textAlign: 'center', outline: 'none',
            }}
          />
          <span style={{ fontSize: 12, color: T.textSecondary }}>% spare capacity per type</span>
        </div>

        <div style={{ borderRadius: 6, overflow: 'hidden', border: `1px solid ${T.border}` }}>
          <div style={{
            display: 'grid', gridTemplateColumns: '1fr 1fr 1fr',
            background: T.elevated, padding: '6px 12px',
            fontSize: 10, fontWeight: 700, color: T.textMuted,
            textTransform: 'uppercase', letterSpacing: '0.07em',
          }}>
            <span>Type</span>
            <span style={{ textAlign: 'right' }}>In use</span>
            <span style={{ textAlign: 'right' }}>Spare needed</span>
          </div>
          {types.map((t, i) => {
            const count = totals[t.toLowerCase()]
            const spare = Math.ceil(count * pct / 100)
            return (
              <div key={t} style={{
                display: 'grid', gridTemplateColumns: '1fr 1fr 1fr',
                padding: '8px 12px',
                background: i % 2 === 0 ? T.surface : T.base,
                borderTop: `1px solid ${T.border}`,
              }}>
                <span style={{ fontSize: 12, fontWeight: 700, color: TYPE_COLOR[t.toLowerCase()] }}>{t}</span>
                <span style={{ fontSize: 12, color: T.textSecondary, textAlign: 'right',
                               fontFamily: "'JetBrains Mono',monospace" }}>{count}</span>
                <span style={{ fontSize: 12, color: T.textPrimary, fontWeight: 600, textAlign: 'right',
                               fontFamily: "'JetBrains Mono',monospace" }}>+{spare}</span>
              </div>
            )
          })}
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', paddingTop: 16 }}>
          <Btn onClick={onClose}>Close</Btn>
        </div>
      </div>
    </div>
  )
}

// ── main screen ───────────────────────────────────────────────────────────────

export default function ScreenIODesigner({ onNavigate }) {
  const { T } = useTheme()
  const [data, setData] = useState(null)
  const [assignments, setAssignments] = useState({})
  const [jbConfig, setJbConfig] = useState({})
  const [cpuList, setCpuList] = useState([])
  const [deviceOrder, setDeviceOrder] = useState({})
  const [spares, setSpares] = useState({})
  const [addresses, setAddresses] = useState({})
  const [addrModal, setAddrModal] = useState(null)       // { cpu, jb }
  const [autoByteInputs, setAutoByteInputs] = useState({})
  const [addCpuInput, setAddCpuInput] = useState('')
  const [editingCpu, setEditingCpu] = useState(null)
  const [editCpuValue, setEditCpuValue] = useState('')
  const [unassignedSearch, setUnassignedSearch] = useState('')
  const [plcSearch, setPlcSearch] = useState({})
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadingCsv, setDownloadingCsv] = useState(false)
  const [newJbInputs, setNewJbInputs] = useState({})
  const [spareModal, setSpareModal] = useState(null)  // null | { totals }
  const [sparePct, setSparePct] = useState(20)
  const [collapsedJbs, setCollapsedJbs] = useState({})
  const [deleteModal, setDeleteModal] = useState(null)   // { type:'cpu'|'jb', name, assignedCount, cpu? }
  const [undoSnack, setUndoSnack] = useState(null)       // { label, snap }
  const [editingJb, setEditingJb] = useState(null)       // { cpu, jb }
  const [editJbValue, setEditJbValue] = useState('')
  const [activeCpu, setActiveCpu] = useState(null)
  const [showAddTab, setShowAddTab] = useState(false)
  const saveTimer = useRef(null)
  const editInputRef = useRef(null)
  const jbEditRef = useRef(null)
  const undoTimer = useRef(null)
  const addTabRef = useRef(null)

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
        setAddresses(d.addresses || {})
        if (d.cpus?.length) setActiveCpu(d.cpus[0].name)
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (editingCpu && editInputRef.current) editInputRef.current.focus()
  }, [editingCpu])

  useEffect(() => {
    if (editingJb && jbEditRef.current) jbEditRef.current.focus()
  }, [editingJb])

  useEffect(() => {
    if (showAddTab && addTabRef.current) addTabRef.current.focus()
  }, [showAddTab])

  // All signals in a CPU in panel order (main panel first, then each JB)
  const getCpuAllSignals = useCallback((cpuName) => {
    const panels = ['', ...(jbConfig[cpuName] || [])]
    return panels.flatMap(panel => {
      const paths = (deviceOrder[cpuName] || {})[panel] || []
      return paths.flatMap(path => (data?.devices || []).find(d => d.path === path)?.signals || [])
    })
  }, [jbConfig, deviceOrder, data])

  const getStartBytes = useCallback((cpuName) => {
    const result = {}
    for (const t of ['DI', 'DO', 'AI', 'AO'])
      result[t] = parseInt(autoByteInputs[`${cpuName}__${t}`] ?? '0', 10) || 0
    return result
  }, [autoByteInputs])

  // Tag names that share an address with another signal in the same CPU
  const dupTagNames = useMemo(() => {
    if (!data) return new Set()
    const result = new Set()
    for (const cpu of cpuList) {
      const seen = {}
      const cpuSigs = (data.devices || [])
        .filter(d => assignments[d.path]?.cpu === cpu.name)
        .flatMap(d => d.signals || [])
      for (const sig of cpuSigs) {
        const addr = addresses[sig.tag_name]
        if (!addr) continue
        if (seen[addr] !== undefined) {
          result.add(sig.tag_name)
          result.add(seen[addr])
        } else {
          seen[addr] = sig.tag_name
        }
      }
    }
    return result
  }, [data, cpuList, assignments, addresses])

  const triggerSave = useCallback((newA, newJ, newOrder, newSp, newCpus, newAddr) => {
    if (saveTimer.current) clearTimeout(saveTimer.current)
    setSaving(true)
    saveTimer.current = setTimeout(() => {
      post('/io-list/assignments', {
        assignments: newA, jb_config: newJ, device_order: newOrder,
        spares: newSp, cpu_list: newCpus, addresses: newAddr,
      }).finally(() => setSaving(false))
    }, 800)
  }, [])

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
    const updatedOrder = { ...newOrder, [cpu]: { ...cpuMap, [jbKey]: [...(cpuMap[jbKey] || []), path] } }
    const newA = { ...assignments, [path]: { cpu, jb: jb || null } }
    setAssignments(newA); setDeviceOrder(updatedOrder)
    triggerSave(newA, jbConfig, updatedOrder, spares, cpuList, addresses)
  }

  const doUnassign = (path) => {
    const newOrder = removeFromOrder(deviceOrder, path)
    const { [path]: _, ...newA } = assignments
    setAssignments(newA); setDeviceOrder(newOrder)
    triggerSave(newA, jbConfig, newOrder, spares, cpuList, addresses)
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

  const addCpu = () => {
    const name = addCpuInput.trim()
    if (!name || cpuList.some(c => c.name === name)) return
    const next = [...cpuList, { name, model: '', ip: '' }]
    setCpuList(next); setAddCpuInput(''); setActiveCpu(name); setShowAddTab(false)
    triggerSave(assignments, jbConfig, deviceOrder, spares, next, addresses)
  }

  const showUndo = (label, snap) => {
    if (undoTimer.current) clearTimeout(undoTimer.current)
    setUndoSnack({ label, snap })
    undoTimer.current = setTimeout(() => setUndoSnack(null), 5000)
  }

  const doUndo = () => {
    if (!undoSnack) return
    const { snap } = undoSnack
    setAssignments(snap.assignments); setJbConfig(snap.jbConfig)
    setDeviceOrder(snap.deviceOrder); setSpares(snap.spares); setCpuList(snap.cpuList)
    triggerSave(snap.assignments, snap.jbConfig, snap.deviceOrder, snap.spares, snap.cpuList, addresses)
    if (undoTimer.current) clearTimeout(undoTimer.current)
    setUndoSnack(null)
  }

  const deleteCpu = (cpuName) => {
    const n = Object.values(assignments).filter(a => a.cpu === cpuName).length
    setDeleteModal({ type: 'cpu', name: cpuName, assignedCount: n })
  }

  const commitDeleteCpu = (cpuName) => {
    const snap = { assignments, jbConfig, deviceOrder, spares, cpuList }
    const newA = Object.fromEntries(Object.entries(assignments).filter(([, a]) => a.cpu !== cpuName))
    const next = cpuList.filter(c => c.name !== cpuName)
    const { [cpuName]: _o, ...newOrder } = deviceOrder
    const { [cpuName]: _s, ...newSp } = spares
    const { [cpuName]: _j, ...newJb } = jbConfig
    setAssignments(newA); setCpuList(next); setDeviceOrder(newOrder); setSpares(newSp); setJbConfig(newJb)
    if (activeCpu === cpuName) setActiveCpu(next[0]?.name || null)
    triggerSave(newA, newJb, newOrder, newSp, next, addresses)
    showUndo(`PLC '${cpuName}' deleted`, snap)
  }

  const deleteJb = (cpuName, jb) => {
    const n = Object.values(assignments).filter(a => a.cpu === cpuName && a.jb === jb).length
    setDeleteModal({ type: 'jb', name: jb, assignedCount: n, cpu: cpuName })
  }

  const commitDeleteJb = (cpuName, jb) => {
    const snap = { assignments, jbConfig, deviceOrder, spares, cpuList }
    const newJb = { ...jbConfig, [cpuName]: (jbConfig[cpuName] || []).filter(j => j !== jb) }
    const newA = Object.fromEntries(
      Object.entries(assignments).filter(([, a]) => !(a.cpu === cpuName && a.jb === jb))
    )
    const cpuOrder = { ...(deviceOrder[cpuName] || {}) }
    delete cpuOrder[jb]
    const newOrder = { ...deviceOrder, [cpuName]: cpuOrder }
    setJbConfig(newJb); setAssignments(newA); setDeviceOrder(newOrder)
    triggerSave(newA, newJb, newOrder, spares, cpuList, addresses)
    showUndo(`JB '${jb}' deleted`, snap)
  }

  const commitRenameJb = () => {
    if (!editingJb) return
    const { cpu, jb: oldJb } = editingJb
    const newJbName = editJbValue.trim()
    setEditingJb(null)
    if (!newJbName || newJbName === oldJb || (jbConfig[cpu] || []).includes(newJbName)) return
    const updatedJbs = (jbConfig[cpu] || []).map(j => j === oldJb ? newJbName : j)
    const newJbCfg = { ...jbConfig, [cpu]: updatedJbs }
    const cpuOrder = { ...(deviceOrder[cpu] || {}) }
    if (cpuOrder[oldJb] !== undefined) { cpuOrder[newJbName] = cpuOrder[oldJb]; delete cpuOrder[oldJb] }
    const newOrder = { ...deviceOrder, [cpu]: cpuOrder }
    const newA = Object.fromEntries(
      Object.entries(assignments).map(([p, a]) =>
        [p, (a.cpu === cpu && a.jb === oldJb) ? { ...a, jb: newJbName } : a]
      )
    )
    setJbConfig(newJbCfg); setDeviceOrder(newOrder); setAssignments(newA)
    triggerSave(newA, newJbCfg, newOrder, spares, cpuList, addresses)
  }

  const startRenameCpu = (name) => { setEditingCpu(name); setEditCpuValue(name) }

  const commitRenameCpu = () => {
    const oldName = editingCpu
    const newName = editCpuValue.trim()
    setEditingCpu(null)
    if (!newName || newName === oldName || cpuList.some(c => c.name === newName)) return
    const next = cpuList.map(c => c.name === oldName ? { ...c, name: newName } : c)
    const mv = (obj) => Object.fromEntries(Object.entries(obj).map(([k, v]) => [k === oldName ? newName : k, v]))
    const newA = Object.fromEntries(
      Object.entries(assignments).map(([p, a]) => [p, a.cpu === oldName ? { ...a, cpu: newName } : a])
    )
    const newJb = mv(jbConfig), newOrder = mv(deviceOrder), newSp = mv(spares)
    setCpuList(next); setJbConfig(newJb); setDeviceOrder(newOrder); setSpares(newSp); setAssignments(newA)
    if (activeCpu === oldName) setActiveCpu(newName)
    triggerSave(newA, newJb, newOrder, newSp, next, addresses)
  }

  const addJB = (cpuName) => {
    const name = (newJbInputs[cpuName] || '').trim()
    if (!name) return
    const updated = { ...jbConfig, [cpuName]: [...(jbConfig[cpuName] || []), name] }
    setJbConfig(updated); setNewJbInputs(prev => ({ ...prev, [cpuName]: '' }))
    triggerSave(assignments, updated, deviceOrder, spares, cpuList, addresses)
  }

  const toggleJb = (cpuName, jb) => {
    const key = `${cpuName}__${jb}`
    setCollapsedJbs(p => ({ ...p, [key]: !p[key] }))
  }

  const quickFill = (cpuName) => {
    const allCpuSigs = getCpuAllSignals(cpuName)
    if (!allCpuSigs.length) return
    const allFilled = autoAssignAddresses(allCpuSigs, getStartBytes(cpuName))
    const next = { ...addresses, ...allFilled }
    setAddresses(next)
    triggerSave(assignments, jbConfig, deviceOrder, spares, cpuList, next)
  }

  const renderDeviceGroup = (devices, plcQ) => {
    const filtered = devices.filter(d => !plcQ || d.path.toLowerCase().includes(plcQ))
    const areas = [...new Set(filtered.map(d => d.area || '(root)'))]
    const showHeaders = areas.length > 1
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 6 }}>
        {areas.flatMap(area => {
          const areaDevs = filtered.filter(d => (d.area || '(root)') === area)
          return [
            showHeaders && (
              <div key={`hdr-${area}`} style={{
                gridColumn: '1 / -1', fontSize: 9, fontWeight: 700, color: T.accent,
                textTransform: 'uppercase', letterSpacing: '0.08em',
                marginBottom: 2, marginTop: 4, paddingLeft: 2,
              }}>
                {area}
              </div>
            ),
            ...areaDevs.map(d => (
              <DeviceCard key={d.path} device={d} onDragStart={handleDragStart} addresses={addresses} dupTagNames={dupTagNames} />
            )),
          ].filter(Boolean)
        })}
      </div>
    )
  }

  const updateAddress = useCallback((tagName, value) => {
    setAddresses(prev => {
      const next = { ...prev, [tagName]: value }
      if (saveTimer.current) clearTimeout(saveTimer.current)
      setSaving(true)
      saveTimer.current = setTimeout(() => {
        post('/io-list/assignments', {
          assignments, jb_config: jbConfig, device_order: deviceOrder,
          spares, cpu_list: cpuList, addresses: next,
        }).finally(() => setSaving(false))
      }, 800)
      return next
    })
  }, [assignments, jbConfig, deviceOrder, spares, cpuList])

  const getJbSignals = (cpuName, jbKey) => {
    if (jbKey === null) return getCpuAllSignals(cpuName)
    const paths = (deviceOrder[cpuName] || {})[jbKey] || []
    return paths.flatMap(path => (data?.devices || []).find(d => d.path === path)?.signals || [])
  }

  const handleFill = (signals) => {
    if (!addrModal) return
    const { cpu } = addrModal
    const allCpuSigs = getCpuAllSignals(cpu)
    const allFilled = autoAssignAddresses(allCpuSigs, getStartBytes(cpu))
    const targetTagSet = new Set(signals.map(s => s.tag_name))
    const filled = Object.fromEntries(Object.entries(allFilled).filter(([k]) => targetTagSet.has(k)))
    const next = { ...addresses, ...filled }
    setAddresses(next)
    triggerSave(assignments, jbConfig, deviceOrder, spares, cpuList, next)
  }

  // Filtered unassigned
  const q = unassignedSearch.toLowerCase()
  const unassigned = (data?.devices || []).filter(d =>
    !assignments[d.path] && (!q || d.path.toLowerCase().includes(q) || (d.udt || '').toLowerCase().includes(q))
  )
  const byArea = unassigned.reduce((acc, d) => {
    const a = d.area || '(root)'; (acc[a] = acc[a] || []).push(d); return acc
  }, {})

  // ── render ─────────────────────────────────────────────────────────────────

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>

      {/* Header */}
      <div style={{ padding: '12px 20px', borderBottom: `1px solid ${T.border}`,
                    display: 'flex', alignItems: 'center', gap: 20, flexShrink: 0 }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 14, fontWeight: 700, color: T.textPrimary }}>IO List Designer</div>
          <div style={{ fontSize: 11, color: T.textSecondary }}>
            Drag device modules to PLC / JB columns · auto-saved
          </div>
        </div>

        {saving && <span style={{ fontSize: 10, color: T.textMuted }}>saving…</span>}

        <div style={{ display: 'flex', gap: 6 }}>
          <Btn size="sm" variant="secondary" disabled={downloadingCsv} onClick={() => {
            setDownloadingCsv(true)
            downloadFile('/io-list?format=csv', 'GET')
              .catch(e => setError(e.message)).finally(() => setDownloadingCsv(false))
          }}>
            <Icon name="download" size={13} color="currentColor" />
            {downloadingCsv ? 'Generating…' : 'Export CSV'}
          </Btn>
          <Btn size="sm" disabled={downloading} onClick={() => {
            setDownloading(true)
            downloadFile('/io-list', 'GET').catch(e => setError(e.message)).finally(() => setDownloading(false))
          }}>
            <Icon name="download" size={13} color="currentColor" />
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

      {/* Tab layout */}
      {data && (
        <div style={{ display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden' }}>

          {/* ── Tab bar ── */}
          <div style={{ display: 'flex', alignItems: 'stretch', borderBottom: `1px solid ${T.border}`,
                        background: T.elevated, flexShrink: 0, overflowX: 'auto' }}>
            {cpuList.map(cpu => (
              <button key={cpu.name} onClick={() => setActiveCpu(cpu.name)}
                style={{
                  padding: '0 18px', height: 38, background: 'none', border: 'none',
                  borderBottom: activeCpu === cpu.name ? `2px solid ${T.accent}` : '2px solid transparent',
                  color: activeCpu === cpu.name ? T.textPrimary : T.textMuted,
                  fontSize: 12, fontWeight: activeCpu === cpu.name ? 700 : 500,
                  cursor: 'pointer', flexShrink: 0, whiteSpace: 'nowrap',
                }}
              >
                {cpu.name}
              </button>
            ))}
            {showAddTab ? (
              <input
                ref={addTabRef}
                value={addCpuInput}
                placeholder="PLC name…"
                onChange={e => setAddCpuInput(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') addCpu()
                  if (e.key === 'Escape') { setShowAddTab(false); setAddCpuInput('') }
                }}
                onBlur={() => { setShowAddTab(false); setAddCpuInput('') }}
                style={{
                  height: 38, padding: '0 12px', background: 'none',
                  border: 'none', borderBottom: `2px solid ${T.accent}`,
                  color: T.textPrimary, fontSize: 12, outline: 'none',
                  fontFamily: 'inherit', width: 140,
                }}
              />
            ) : (
              <button onClick={() => setShowAddTab(true)} title="Add PLC"
                style={{
                  padding: '0 16px', height: 38, background: 'none', border: 'none',
                  borderBottom: '2px solid transparent', color: T.textMuted,
                  fontSize: 20, cursor: 'pointer', lineHeight: 1,
                }}
              >+</button>
            )}
          </div>

          {/* ── Two-column body ── */}
          <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>

            {/* Unassigned — fixed 420px */}
            <div style={{
              width: 420, flexShrink: 0, borderRight: `1px solid ${T.border}`,
              background: T.surface, display: 'flex', flexDirection: 'column', overflow: 'hidden',
            }}>
              <div style={{ padding: '12px 14px 10px', background: T.elevated,
                            borderBottom: `1px solid ${T.border}`, flexShrink: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', marginBottom: 8 }}>
                  <span style={{ fontSize: 13, fontWeight: 700, color: T.textPrimary }}>Unassigned</span>
                  <span style={{ marginLeft: 6, fontSize: 11, color: T.textMuted }}>({unassigned.length})</span>
                </div>
                <input
                  value={unassignedSearch}
                  onChange={e => setUnassignedSearch(e.target.value)}
                  placeholder="Filter devices…"
                  style={{
                    width: '100%', boxSizing: 'border-box', background: T.base,
                    border: `1px solid ${T.border}`, borderRadius: 5,
                    padding: '5px 10px', fontSize: 11, color: T.textPrimary,
                    fontFamily: 'inherit', outline: 'none',
                  }}
                />
              </div>
              <DropZone onDrop={dropUnassigned} style={{
                flex: 1, margin: 8, overflowY: 'auto', minHeight: 0,
                border: 'none', background: 'transparent',
              }}>
                {Object.entries(byArea).sort(([a],[b]) => a.localeCompare(b)).map(([area, devs]) => (
                  <div key={area} style={{ marginBottom: 10 }}>
                    <div style={{ fontSize: 9, fontWeight: 700, color: T.accent,
                                  textTransform: 'uppercase', letterSpacing: '0.08em',
                                  marginBottom: 5, paddingLeft: 2 }}>
                      {area}
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 6 }}>
                      {devs.map(d => (
                        <DeviceCard key={d.path} device={d} onDragStart={handleDragStart} addresses={addresses} />
                      ))}
                    </div>
                  </div>
                ))}
                {unassigned.length === 0 && (
                  <div style={{ textAlign: 'center', color: T.textMuted, fontSize: 11, paddingTop: 24 }}>
                    {unassignedSearch ? 'No matches' : 'All devices assigned'}
                  </div>
                )}
              </DropZone>
            </div>

            {/* Active PLC — flex: 1 */}
            {activeCpu ? (() => {
              const cpu = cpuList.find(c => c.name === activeCpu)
              if (!cpu) return null
              const jbs = jbConfig[cpu.name] || []
              const noJbDevices = (data.devices || []).filter(
                d => assignments[d.path]?.cpu === cpu.name && !assignments[d.path]?.jb
              )
              const plcQ = (plcSearch[cpu.name] || '').toLowerCase()
              const cpuTotals = { di: 0, do: 0, ai: 0, ao: 0 }
              for (const dev of (data.devices || []).filter(d => assignments[d.path]?.cpu === cpu.name))
                for (const k of ['di', 'do', 'ai', 'ao']) cpuTotals[k] += dev[k] || 0

              return (
                <div style={{ flex: 1, background: T.surface, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>

                  {/* PLC header */}
                  <div style={{ padding: '12px 14px 10px', background: T.elevated,
                                borderBottom: `1px solid ${T.border}`, flexShrink: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 2, marginBottom: 4 }}>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        {editingCpu === cpu.name ? (
                          <input
                            ref={editInputRef}
                            value={editCpuValue}
                            onChange={e => setEditCpuValue(e.target.value)}
                            onBlur={commitRenameCpu}
                            onKeyDown={e => {
                              if (e.key === 'Enter') commitRenameCpu()
                              if (e.key === 'Escape') setEditingCpu(null)
                            }}
                            style={{
                              width: '100%', background: T.base, border: `1px solid ${T.accent}`,
                              borderRadius: 4, padding: '3px 7px', fontSize: 14, fontWeight: 700,
                              color: T.textPrimary, fontFamily: 'inherit', outline: 'none',
                            }}
                          />
                        ) : (
                          <div style={{ fontSize: 14, fontWeight: 700, color: T.textPrimary,
                                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {cpu.name}
                          </div>
                        )}
                      </div>
                      <GhostBtn onClick={() => startRenameCpu(cpu.name)} title="Rename PLC">
                        <Icon name="pencil" size={14} color="currentColor" />
                      </GhostBtn>
                      <GhostBtn onClick={() => deleteCpu(cpu.name)} title="Delete PLC" danger>
                        <Icon name="x" size={16} color="currentColor" />
                      </GhostBtn>
                    </div>
                    {cpu.model && <div style={{ fontSize: 10, color: T.textMuted }}>{cpu.model}</div>}
                    {cpu.ip && <div style={{ fontSize: 10, color: T.textMuted,
                                             fontFamily: "'JetBrains Mono',monospace" }}>{cpu.ip}</div>}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 6 }}>
                      {['di', 'do', 'ai', 'ao'].map(k => cpuTotals[k] > 0 && (
                        <span key={k} style={{ fontSize: 10, fontWeight: 700, color: TYPE_COLOR[k],
                                               fontFamily: "'JetBrains Mono',monospace" }}>
                          {k.toUpperCase()} {cpuTotals[k]}
                        </span>
                      ))}
                      {Object.values(cpuTotals).some(v => v > 0) && (
                        <GhostBtn onClick={() => setSpareModal({ totals: { ...cpuTotals } })} title="Spare capacity advisory">
                          <Icon name="lightbulb" size={12} color={T.amber} />
                        </GhostBtn>
                      )}
                      <div style={{ flex: 1 }} />
                      <GhostBtn onClick={() => quickFill(cpu.name)} title="Auto-fill all addresses">
                        <Icon name="zap" size={12} color="currentColor" />
                      </GhostBtn>
                      <GhostBtn onClick={() => setAddrModal({ cpu: cpu.name, jb: null })} title="Edit addresses">
                        <Icon name="table" size={12} color="currentColor" />
                      </GhostBtn>
                    </div>
                  </div>

                  {/* PLC body */}
                  <div style={{ flex: 1, overflowY: 'auto', minHeight: 0, padding: '8px 8px 6px',
                                display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <input
                      value={plcSearch[cpu.name] || ''}
                      onChange={e => setPlcSearch(p => ({ ...p, [cpu.name]: e.target.value }))}
                      placeholder="Filter…"
                      style={{
                        width: '100%', boxSizing: 'border-box', background: T.base,
                        border: `1px solid ${T.border}`, borderRadius: 5,
                        padding: '5px 9px', fontSize: 11, color: T.textPrimary,
                        fontFamily: 'inherit', outline: 'none', flexShrink: 0,
                      }}
                    />

                    {/* Main panel */}
                    {(() => {
                      const isMainCollapsed = !!collapsedJbs[`${cpu.name}__`]
                      return (
                        <div style={{ border: `1px solid ${T.border}`, borderRadius: 6,
                                      overflow: 'hidden', flexShrink: 0 }}>
                          <div style={{ padding: '4px 6px', background: T.base,
                                        borderBottom: isMainCollapsed ? 'none' : `1px solid ${T.border}`,
                                        display: 'flex', alignItems: 'center', gap: 2 }}>
                            <GhostBtn onClick={() => toggleJb(cpu.name, '')}
                              title={isMainCollapsed ? 'Expand' : 'Collapse'}>
                              <Icon name={isMainCollapsed ? 'chevronRight' : 'chevronDown'} size={12} color="currentColor" />
                            </GhostBtn>
                            <span style={{ flex: 1, fontSize: 11, fontWeight: 700,
                                           color: T.textSecondary, textTransform: 'uppercase',
                                           letterSpacing: '0.06em' }}>
                              Main panel
                              {isMainCollapsed && noJbDevices.length > 0 && (
                                <span style={{ marginLeft: 6, fontSize: 10, color: T.textMuted,
                                               fontWeight: 400, textTransform: 'none', letterSpacing: 0 }}>
                                  ({noJbDevices.length})
                                </span>
                              )}
                            </span>
                          </div>
                          {!isMainCollapsed && (
                            <DropZone onDrop={dropOnto(cpu.name, null)} compact style={{ margin: 5 }}>
                              {noJbDevices.length === 0
                                ? <div style={{ fontSize: 11, color: T.textMuted, textAlign: 'center', paddingTop: 4 }}>Drop devices here</div>
                                : renderDeviceGroup(noJbDevices, plcQ)}
                            </DropZone>
                          )}
                        </div>
                      )
                    })()}

                    {/* JB buckets */}
                    {jbs.map(jb => {
                      const jbDevices = (data.devices || []).filter(
                        d => assignments[d.path]?.cpu === cpu.name && assignments[d.path]?.jb === jb
                      )
                      const isEditingThisJb = editingJb?.cpu === cpu.name && editingJb?.jb === jb
                      const isCollapsed = !!collapsedJbs[`${cpu.name}__${jb}`]
                      return (
                        <div key={jb} style={{ border: `1px solid ${T.border}`, borderRadius: 6,
                                               overflow: 'hidden', flexShrink: 0 }}>
                          <div style={{ padding: '4px 6px', background: T.base,
                                        borderBottom: isCollapsed ? 'none' : `1px solid ${T.border}`,
                                        display: 'flex', alignItems: 'center', gap: 2 }}>
                            <GhostBtn onClick={() => toggleJb(cpu.name, jb)}
                              title={isCollapsed ? 'Expand' : 'Collapse'}>
                              <Icon name={isCollapsed ? 'chevronRight' : 'chevronDown'} size={12} color="currentColor" />
                            </GhostBtn>
                            {isEditingThisJb ? (
                              <input
                                ref={jbEditRef}
                                value={editJbValue}
                                onChange={e => setEditJbValue(e.target.value)}
                                onBlur={commitRenameJb}
                                onKeyDown={e => {
                                  if (e.key === 'Enter') commitRenameJb()
                                  if (e.key === 'Escape') setEditingJb(null)
                                }}
                                style={{
                                  flex: 1, background: T.surface, border: `1px solid ${T.accent}`,
                                  borderRadius: 4, padding: '2px 6px', fontSize: 11, fontWeight: 700,
                                  color: T.textPrimary, fontFamily: 'inherit', outline: 'none',
                                  textTransform: 'uppercase', letterSpacing: '0.06em',
                                }}
                              />
                            ) : (
                              <span style={{ flex: 1, fontSize: 11, fontWeight: 700,
                                             color: T.textSecondary, textTransform: 'uppercase',
                                             letterSpacing: '0.06em', cursor: 'default' }}>
                                {jb}
                                {isCollapsed && jbDevices.length > 0 && (
                                  <span style={{ marginLeft: 6, fontSize: 10, color: T.textMuted,
                                                 fontWeight: 400, textTransform: 'none', letterSpacing: 0 }}>
                                    ({jbDevices.length})
                                  </span>
                                )}
                              </span>
                            )}
                            <GhostBtn
                              onClick={() => { setEditingJb({ cpu: cpu.name, jb }); setEditJbValue(jb) }}
                              title="Rename JB">
                              <Icon name="pencil" size={11} color="currentColor" />
                            </GhostBtn>
                            <GhostBtn onClick={() => deleteJb(cpu.name, jb)} title="Delete JB" danger>
                              <Icon name="x" size={12} color="currentColor" />
                            </GhostBtn>
                          </div>
                          {!isCollapsed && (
                            <DropZone onDrop={dropOnto(cpu.name, jb)} compact style={{ margin: 5 }}>
                              {renderDeviceGroup(jbDevices, plcQ)}
                            </DropZone>
                          )}
                        </div>
                      )
                    })}

                    {/* Add JB */}
                    <div style={{ display: 'flex', gap: 4, paddingTop: 2, flexShrink: 0 }}>
                      <input
                        value={newJbInputs[cpu.name] || ''}
                        placeholder="JB name…"
                        onChange={e => setNewJbInputs(p => ({ ...p, [cpu.name]: e.target.value }))}
                        onKeyDown={e => e.key === 'Enter' && addJB(cpu.name)}
                        style={{ flex: 1, background: T.base, border: `1px solid ${T.border}`,
                                 borderRadius: 5, padding: '5px 8px', fontSize: 11,
                                 color: T.textPrimary, fontFamily: 'inherit', outline: 'none' }}
                      />
                      <button onClick={() => addJB(cpu.name)} style={{
                        padding: '5px 10px', background: T.elevated, border: `1px solid ${T.border}`,
                        borderRadius: 5, color: T.textSecondary, cursor: 'pointer',
                        fontSize: 11, fontFamily: 'inherit',
                      }}>+ JB</button>
                    </div>
                  </div>
                </div>
              )
            })() : (
              <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
                            color: T.textMuted, fontSize: 13 }}>
                {cpuList.length === 0 ? 'Add a PLC to start assigning devices' : 'Select a PLC tab'}
              </div>
            )}

          </div>
        </div>
      )}

      {/* Address modal */}
      {addrModal && (() => {
        const { cpu, jb } = addrModal
        const signals = getJbSignals(cpu, jb)
        return (
          <AddressModal
            cpu={cpu} jb={jb} signals={signals}
            addresses={addresses}
            dupTagNames={dupTagNames}
            autoByteInputs={autoByteInputs}
            onFill={handleFill}
            onAddress={updateAddress}
            onAutoByteChange={(bKey, val) => setAutoByteInputs(p => ({ ...p, [bKey]: val }))}
            onClose={() => setAddrModal(null)}
          />
        )
      })()}

      {/* Confirm delete modal */}
      {deleteModal && (
        <ConfirmDeleteModal
          info={deleteModal}
          onCancel={() => setDeleteModal(null)}
          onConfirm={() => {
            setDeleteModal(null)
            if (deleteModal.type === 'cpu') commitDeleteCpu(deleteModal.name)
            else commitDeleteJb(deleteModal.cpu, deleteModal.name)
          }}
        />
      )}

      {/* Undo snackbar */}
      {undoSnack && (
        <div style={{
          position: 'fixed', bottom: 68, left: '50%', transform: 'translateX(-50%)',
          background: T.elevated, border: `1px solid ${T.border}`, borderRadius: 8,
          padding: '10px 18px', display: 'flex', alignItems: 'center', gap: 16,
          boxShadow: '0 4px 20px rgba(0,0,0,0.2)', zIndex: 500, whiteSpace: 'nowrap',
        }}>
          <span style={{ fontSize: 12, color: T.textSecondary }}>{undoSnack.label}</span>
          <button
            onClick={doUndo}
            style={{
              fontSize: 12, fontWeight: 700, color: T.accent,
              background: 'none', border: 'none', cursor: 'pointer',
              padding: 0, fontFamily: 'inherit',
            }}
          >
            Undo
          </button>
        </div>
      )}

      {/* Spare advisory modal */}
      {spareModal && (
        <SpareAdvisoryModal
          totals={spareModal.totals}
          pct={sparePct}
          onPctChange={setSparePct}
          onClose={() => setSpareModal(null)}
        />
      )}

      {/* Navigation */}
      <div style={{ padding: '10px 20px', borderTop: `1px solid ${T.border}`, flexShrink: 0,
                    display: 'flex', justifyContent: 'space-between' }}>
        <Btn variant="ghost" onClick={() => onNavigate('review')}>
          <Icon name="chevronLeft" size={14} color="currentColor" /> Back
        </Btn>
        <Btn onClick={() => onNavigate('documents')}>
          Documents <Icon name="chevronRight" size={14} color="currentColor" />
        </Btn>
      </div>

    </div>
  )
}
