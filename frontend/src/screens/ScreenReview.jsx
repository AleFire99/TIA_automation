import { useState, useEffect, useRef, useMemo, useCallback, Fragment } from 'react'
import { useTheme } from '../theme'
import { get, patch, upload, del } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'
import StatusPill from '../components/StatusPill'
import { Th, Td } from '../components/Table'

const TYPE_COLOR = { DI: '#C41400', DO: '#7c5cfc', AI: '#D97706', AO: '#16A34A' }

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

const areaOf = (d) => d.area || (d.path?.includes('.') ? d.path.split('.')[0] : '')

function countManifestSignals(udtName, udts, ancestors = new Set()) {
  if (ancestors.has(udtName)) return 0
  const udt = udts[udtName]
  if (!udt) return 1
  const devs = udt.devices || {}
  if (udt.has_out && !Object.keys(devs).length) return 1
  const next = new Set([...ancestors, udtName])
  return Object.values(devs).reduce(
    (sum, entry) => {
      const t = entry.type
      return sum + (t && t.startsWith('UDT_') ? countManifestSignals(t, udts, next) : 1)
    },
    0
  )
}

export default function ScreenReview({ onNavigate, plantLoaded, onPlantLoaded }) {
  const { T } = useTheme()

  // Upload state
  const [plantData, setPlantData]     = useState(null)
  const [uploading, setUploading]     = useState(false)
  const [uploadError, setUploadError] = useState(null)
  const [dragging, setDragging]       = useState(false)
  const fileRef = useRef(null)

  // Device state
  const [devices, setDevices]     = useState([])
  const [udtMap, setUdtMap]       = useState({})
  const [loading, setLoading]     = useState(false)
  const [editing, setEditing]     = useState(null)
  const [editBuf, setEditBuf]     = useState({})
  const [sigModal, setSigModal]   = useState(null)
  const [filter, setFilter]       = useState({ area: '', udt: '', status: '' })
  const [sort, setSort]           = useState({ col: null, dir: 'asc' })
  const [openAreas, setOpenAreas]               = useState(new Set())
  const [areaDescriptions, setAreaDescriptions] = useState({})
  const [deviceDescriptions, setDeviceDescriptions] = useState({})
  const [search, setSearch]                     = useState('')

  useEffect(() => {
    if (!plantLoaded) return
    setLoading(true)
    Promise.all([
      get('/devices'),
      get('/manifest/udts').catch(() => ({})),
      get('/plant').catch(() => null),
    ]).then(([devs, udts, plant]) => {
      setDevices(devs)
      setUdtMap(udts)
      setOpenAreas(new Set(devs.map(areaOf)))
      if (plant) {
        const areas = plant.project?.areas || []
        const deviceCount = areas.reduce((s, a) => s + (a.devices?.length || 0), 0)
        const signalCount = areas.reduce((s, a) =>
          s + (a.devices || []).reduce((ss, d) =>
            ss + (d.signals?.length || 0) +
            (d.child_devices || []).reduce((sss, c) => sss + (c.signals?.length || 0), 0), 0), 0)
        setPlantData(pd => pd ?? {
          project_name: plant.project?.name || '',
          area_count:   areas.length,
          device_count: deviceCount,
          signal_count: signalCount,
        })
        const descMap = {}
        const devDescMap = {}
        for (const area of areas) {
          const areaName = area.name ?? ''
          descMap[areaName] = area.description || ''
          for (const dev of area.devices || []) {
            const key = areaName ? `${areaName}.${dev.tag}` : dev.tag
            devDescMap[key] = dev.description || ''
            for (const child of dev.child_devices || []) {
              const childKey = areaName ? `${areaName}.${child.tag}` : child.tag
              devDescMap[childKey] = child.description || ''
            }
          }
        }
        setAreaDescriptions(descMap)
        setDeviceDescriptions(devDescMap)
      }
    }).finally(() => setLoading(false))
  }, [plantLoaded])

  const handleUpload = async (file) => {
    if (!file) return
    setUploading(true); setUploadError(null)
    try {
      const data = await upload('/plant', file)
      setPlantData(data)
      onPlantLoaded(true)
    } catch (e) {
      setUploadError('Failed to parse plant.json: ' + e.message)
    } finally { setUploading(false) }
  }

  const handleReset = async () => {
    try { await del('/plant') } catch {}
    setPlantData(null); setUploadError(null)
    setDevices([])
    onPlantLoaded(false)
  }

  const udtNames    = Object.keys(udtMap)
  const areaOptions = useMemo(() =>
    [...new Set(devices.map(areaOf))].filter(Boolean).sort(), [devices])
  const udtOptions  = useMemo(() =>
    [...new Set(devices.map(d => d.udt).filter(Boolean))].sort(), [devices])

  const devicesByArea = useMemo(() => {
    const areaOrder = [...new Set(devices.map(areaOf))]

    let filtered = devices
    if (search.trim()) {
      const q = search.trim().toLowerCase()
      filtered = filtered.filter(d =>
        d.tag?.toLowerCase().includes(q) ||
        (deviceDescriptions[d.path] || d.description || '').toLowerCase().includes(q) ||
        areaOf(d).toLowerCase().includes(q) ||
        (areaDescriptions[areaOf(d)] || '').toLowerCase().includes(q) ||
        deviceTypeLabel(d.udt).toLowerCase().includes(q) ||
        (d.udt || '').toLowerCase().includes(q)
      )
    }
    if (filter.udt    !== '') filtered = filtered.filter(d => d.udt === filter.udt)
    if (filter.status !== '') filtered = filtered.filter(d => d.status === filter.status)

    const groupMap = new Map(areaOrder.map(a => [a, []]))
    for (const d of filtered) groupMap.get(areaOf(d)).push(d)

    if (sort.col) {
      for (const devs of groupMap.values()) {
        devs.sort((a, b) => {
          if (sort.col === 'sigs') {
            const va = a.sigs ?? 0, vb = b.sigs ?? 0
            return sort.dir === 'asc' ? va - vb : vb - va
          }
          const va = a[sort.col] ?? '', vb = b[sort.col] ?? ''
          return sort.dir === 'asc'
            ? String(va).localeCompare(String(vb))
            : String(vb).localeCompare(String(va))
        })
      }
    }

    return areaOrder
      .map(area => ({ area, devices: groupMap.get(area) }))
      .filter(g => g.devices.length > 0)
      .filter(g => filter.area === '' || g.area === filter.area)
  }, [devices, filter, sort, search, deviceDescriptions])

  const getExpected = useCallback(
    (udt) => udt ? countManifestSignals(udt, udtMap) : null,
    [udtMap]
  )

  function toggleSort(col) {
    setSort(s => s.col === col
      ? { col, dir: s.dir === 'asc' ? 'desc' : 'asc' }
      : { col, dir: 'asc' })
  }

  function toggleArea(area) {
    setOpenAreas(prev => {
      const next = new Set(prev)
      if (next.has(area)) next.delete(area)
      else next.add(area)
      return next
    })
  }

  function sortArrow(col) {
    if (sort.col !== col) return null
    return <span style={{ marginLeft: 4, opacity: 0.7 }}>{sort.dir === 'asc' ? '↑' : '↓'}</span>
  }

  const startEdit  = (d) => { setEditing(d.idx); setEditBuf({ tag: d.tag, udt: d.udt }) }
  const cancelEdit = () => { setEditing(null); setEditBuf({}) }

  const saveEdit = async (d) => {
    const tag  = editBuf.tag || d.tag
    const area = areaOf(d)
    const path = area ? `${area}.${tag}` : tag
    try {
      const updated = await patch(`/devices/${d.idx}`, { ...editBuf, tag, path })
      setDevices(prev => prev.map(x => x.idx === d.idx ? updated : x))
    } catch {}
    setEditing(null); setEditBuf({})
  }

  const confirmResolved = async (d) => {
    try {
      const updated = await patch(`/devices/${d.idx}`, { status: 'Resolved' })
      setDevices(prev => prev.map(x => x.idx === d.idx ? updated : x))
    } catch {}
  }

  const patchUdt = async (d, udt) => {
    try {
      const updated = await patch(`/devices/${d.idx}`, { udt })
      setDevices(prev => prev.map(x => x.idx === d.idx ? updated : x))
    } catch {}
  }

  const resolved   = devices.filter(d => d.status === 'Resolved').length
  const attention  = devices.length - resolved
  const canProceed = attention === 0 && devices.length > 0

  const rowBg = {
    Resolved:   'transparent',
    Ambiguous:  'rgba(200,140,0,0.04)',
    Unresolved: 'rgba(220,38,38,0.04)',
  }

  const sortThStyle = (col) => ({
    padding: '8px 14px', textAlign: 'left',
    fontSize: 11, fontWeight: 600,
    color: col !== null && sort.col === col ? T.accent : T.textMuted,
    letterSpacing: '0.06em', textTransform: 'uppercase',
    borderBottom: `1px solid ${T.borderSubtle}`, background: T.base,
    whiteSpace: 'nowrap', cursor: col !== null ? 'pointer' : 'default', userSelect: 'none',
  })

  const filterSelectStyle = (active) => ({
    background: T.elevated,
    border: `1px solid ${active ? T.accent : T.border}`,
    borderRadius: 6,
    color: active ? T.textPrimary : T.textMuted,
    fontSize: 12, fontFamily: 'inherit',
    padding: '6px 10px', cursor: 'pointer', outline: 'none',
    height: 32,
  })

  if (!plantLoaded) return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 720 }}>
      <div>
        <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Plant Configuration
        </div>
        <div style={{ fontSize: 13, color: T.textSecondary }}>
          Upload plant.json exported from Autodesk Plant 3D to begin.
        </div>
      </div>

      <input ref={fileRef} type="file" accept=".json" style={{ display: 'none' }}
             onChange={e => { handleUpload(e.target.files[0]); e.target.value = '' }} />

      <div
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); handleUpload(e.dataTransfer.files[0]) }}
        onClick={() => fileRef.current?.click()}
        style={{
          border: `2px dashed ${dragging ? T.accent : T.border}`, borderRadius: 10,
          padding: '48px 20px', display: 'flex', flexDirection: 'column',
          alignItems: 'center', gap: 12, cursor: uploading ? 'wait' : 'pointer',
          transition: 'all 0.2s', background: dragging ? T.accentDim : T.elevated,
        }}
      >
        {uploading
          ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
              <Icon name="loader" size={24} color={T.accent} />
            </div>
          : <Icon name="globe" size={24} color={dragging ? T.accent : T.textMuted} />
        }
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4,
                        color: dragging ? T.accent : T.textPrimary }}>
            {uploading ? 'Uploading…' : 'Drop plant.json here'}
          </div>
          <div style={{ fontSize: 12, color: T.textSecondary }}>or click to browse</div>
        </div>
      </div>

      {uploadError && (
        <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="x" size={14} color={T.red} />
          <span style={{ fontSize: 12, color: T.red }}>{uploadError}</span>
        </div>
      )}
    </div>
  )

  if (loading) return (
    <div style={{ padding: '40px 48px', display: 'flex', alignItems: 'center', gap: 8,
                  color: T.textMuted, fontSize: 13 }}>
      <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
        <Icon name="loader" size={16} color={T.textMuted} />
      </div>
      Loading devices…
    </div>
  )

  return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column',
                  gap: 20, height: '100%', boxSizing: 'border-box' }}>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end' }}>
        <div>
          <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
            Plant Configuration
          </div>
          <div style={{ fontSize: 13, color: T.textSecondary }}>
            Auto-matched device instances to library UDTs. Review ambiguous and unresolved entries.
          </div>
          {plantData && (
            <div style={{ display: 'flex', gap: 16, marginTop: 6, flexWrap: 'wrap' }}>
              {[
                { label: 'Project',  value: plantData.project_name },
                { label: 'Areas',    value: plantData.area_count   },
                { label: 'Devices',  value: plantData.device_count },
                { label: 'Signals',  value: plantData.signal_count },
              ].map(({ label, value }) => (
                <span key={label} style={{ fontSize: 11, color: T.textMuted }}>
                  <span style={{ fontWeight: 600, color: T.textSecondary }}>{label}:</span>{' '}
                  <span style={{ fontFamily: "'JetBrains Mono',monospace", color: T.textPrimary }}>{value}</span>
                </span>
              ))}
            </div>
          )}
        </div>
        <div style={{ display: 'flex', gap: 24, alignItems: 'center' }}>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 22, fontWeight: 700, color: T.green }}>{resolved}</div>
            <div style={{ fontSize: 11, color: T.textMuted, letterSpacing: '0.04em' }}>RESOLVED</div>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 22, fontWeight: 700,
                          color: attention > 0 ? T.amber : T.textMuted }}>{attention}</div>
            <div style={{ fontSize: 11, color: T.textMuted, letterSpacing: '0.04em' }}>NEED ATTENTION</div>
          </div>
          <button onClick={handleReset} style={{ background: 'none', border: 'none',
                             fontSize: 12, color: T.textMuted, cursor: 'pointer',
                             padding: '4px 0', fontFamily: 'inherit' }}>
            Change project
          </button>
        </div>
      </div>

      {devices.length === 0 && (
        <div style={{ padding: '14px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.2)`, borderRadius: 6,
                      fontSize: 13, color: T.amber }}>
          No devices found in plant.json.
        </div>
      )}
      {attention > 0 && devices.length > 0 && (
        <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.2)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="info" size={14} color={T.amber} />
          <span style={{ fontSize: 12, color: T.amber }}>
            {attention} device(s) need manual UDT assignment before you can generate sources.
          </span>
        </div>
      )}

      {/* Filter + search bar */}
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <div style={{ position: 'relative', flex: '1 1 200px', maxWidth: 280 }}>
          <Icon name="search" size={13} color={T.textMuted}
                style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none' }} />
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search devices…"
            style={{
              width: '100%', boxSizing: 'border-box',
              paddingLeft: 32, paddingRight: 10, height: 32,
              background: T.elevated, border: `1px solid ${search ? T.accent : T.border}`,
              borderRadius: 6, color: T.textPrimary, fontSize: 12,
              fontFamily: 'inherit', outline: 'none',
            }}
          />
        </div>
        <select value={filter.area} onChange={e => setFilter(f => ({ ...f, area: e.target.value }))}
                style={filterSelectStyle(filter.area !== '')}>
          <option value="">All areas</option>
          {areaOptions.map(a => <option key={a} value={a}>{a}</option>)}
        </select>
        <select value={filter.udt} onChange={e => setFilter(f => ({ ...f, udt: e.target.value }))}
                style={filterSelectStyle(filter.udt !== '')}>
          <option value="">All device types</option>
          {udtOptions.map(u => <option key={u} value={u}>{deviceTypeLabel(u)}</option>)}
        </select>
        <select value={filter.status} onChange={e => setFilter(f => ({ ...f, status: e.target.value }))}
                style={filterSelectStyle(filter.status !== '')}>
          <option value="">All statuses</option>
          <option value="Resolved">Resolved</option>
          <option value="Ambiguous">Ambiguous</option>
          <option value="Unresolved">Unresolved</option>
        </select>
        {(search || filter.area || filter.udt || filter.status) && (
          <button
            onClick={() => { setSearch(''); setFilter({ area: '', udt: '', status: '' }) }}
            style={{ height: 32, padding: '0 10px', background: 'none',
                     border: `1px solid ${T.border}`, borderRadius: 6,
                     color: T.textMuted, fontSize: 12, fontFamily: 'inherit',
                     cursor: 'pointer', whiteSpace: 'nowrap' }}>
            ✕ Clear
          </button>
        )}
      </div>

      <Card style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <div style={{ overflowY: 'auto', flex: 1 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}>
            <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
              <tr>
                <th style={{ ...sortThStyle('tag'), width: 90 }} onClick={() => toggleSort('tag')}>
                  Device{sortArrow('tag')}
                </th>
                <th style={sortThStyle(null)}>Description</th>
                <th style={{ ...sortThStyle('udt'), width: 175 }} onClick={() => toggleSort('udt')}>
                  Device type{sortArrow('udt')}
                </th>
                <th style={{ ...sortThStyle('sigs'), textAlign: 'right', width: 80 }} onClick={() => toggleSort('sigs')}>
                  Signals{sortArrow('sigs')}
                </th>
                <th style={{ ...sortThStyle(null), cursor: 'default', width: 140 }}>Status</th>
                <th style={{ ...sortThStyle(null), cursor: 'default', width: 160 }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {devicesByArea.map(({ area, devices: groupDevices }) => {
                const isOpen        = openAreas.has(area)
                const grpResolved   = groupDevices.filter(d => d.status === 'Resolved').length
                const grpAmbiguous  = groupDevices.filter(d => d.status === 'Ambiguous').length
                const grpUnresolved = groupDevices.filter(d => d.status === 'Unresolved').length
                return (
                  <Fragment key={area}>
                    <tr
                      onClick={() => toggleArea(area)}
                      style={{ cursor: 'pointer', userSelect: 'none', background: T.elevated }}
                    >
                      <td colSpan={6} style={{
                        padding: '6px 14px',
                        borderBottom: `1px solid ${T.border}`,
                        borderTop: `1px solid ${T.border}`,
                      }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <Icon
                              name={isOpen ? 'chevronDown' : 'chevronRight'}
                              size={12}
                              color={T.textMuted}
                            />
                            <span style={{ fontSize: 11, fontWeight: 700, color: T.textPrimary,
                                           letterSpacing: '0.06em', textTransform: 'uppercase' }}>
                              {area || 'Root'}
                            </span>
                            {areaDescriptions[area] && (
                              <span style={{ fontSize: 11, fontWeight: 400, color: T.textSecondary,
                                             textTransform: 'none', letterSpacing: 0 }}>
                                — {areaDescriptions[area]}
                              </span>
                            )}
                          </div>
                          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                            {grpResolved > 0 && (
                              <span style={{ fontSize: 10, color: T.green, fontWeight: 600,
                                             letterSpacing: '0.04em' }}>
                                {grpResolved} resolved
                              </span>
                            )}
                            {grpAmbiguous > 0 && (
                              <span style={{ fontSize: 10, color: T.amber, fontWeight: 600,
                                             letterSpacing: '0.04em' }}>
                                {grpAmbiguous} ambiguous
                              </span>
                            )}
                            {grpUnresolved > 0 && (
                              <span style={{ fontSize: 10, color: T.red, fontWeight: 600,
                                             letterSpacing: '0.04em' }}>
                                {grpUnresolved} unresolved
                              </span>
                            )}
                          </div>
                        </div>
                      </td>
                    </tr>

                    {isOpen && groupDevices.map(d => {
                      const isEditing      = editing === d.idx
                      const sigs           = d.signals || []
                      const ioMismatch     = d.sigs > 0 && sigs.length === 0
                      const exp            = getExpected(d.udt)
                      const manifestMismatch = exp !== null && d.sigs !== exp
                      return (
                        <tr key={d.idx} style={{ background: rowBg[d.status] || 'transparent' }}>
                          <Td mono>
                            {isEditing
                              ? <input value={editBuf.tag || ''} placeholder="e.g. XV01"
                                  onChange={e => setEditBuf(b => ({ ...b, tag: e.target.value }))}
                                  style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                           background: T.elevated, border: `1px solid ${T.accent}`,
                                           borderRadius: 4, color: T.textPrimary,
                                           padding: '3px 7px', outline: 'none',
                                           width: '100%', boxSizing: 'border-box' }} />
                              : <span style={{ color: d.tag ? T.textPrimary : T.textMuted }}>
                                  {d.tag || '—'}
                                </span>
                            }
                          </Td>
                          <td style={{ padding: '9px 14px', fontSize: 12,
                                       color: (deviceDescriptions[d.path] || d.description) ? T.textSecondary : T.textMuted,
                                       borderBottom: `1px solid ${T.borderSubtle}`, overflow: 'hidden',
                                       textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 0 }}>
                            {deviceDescriptions[d.path] || d.description || ''}
                          </td>
                          <Td>
                            {isEditing || d.status === 'Unresolved' ? (() => {
                              const matchingUdts = udtNames.filter(u => countManifestSignals(u, udtMap) === d.sigs)
                              const otherUdts    = udtNames.filter(u => countManifestSignals(u, udtMap) !== d.sigs)
                              return (
                                <select
                                  value={isEditing ? (editBuf.udt || '') : (d.udt || '')}
                                  onChange={e => {
                                    const udt = e.target.value
                                    if (isEditing) setEditBuf(b => ({ ...b, udt }))
                                    else patchUdt(d, udt)
                                  }}
                                  style={{
                                    background: T.elevated, border: `1px solid ${T.border}`,
                                    borderRadius: 4, color: T.textPrimary,
                                    fontFamily: 'inherit', fontSize: 12,
                                    padding: '3px 6px', cursor: 'pointer', outline: 'none',
                                    width: '100%', boxSizing: 'border-box',
                                  }}
                                >
                                  <option value="">— select type —</option>
                                  {matchingUdts.length > 0 && (
                                    <optgroup label="Matching types">
                                      {matchingUdts.map(u => (
                                        <option key={u} value={u}>{deviceTypeLabel(u)}</option>
                                      ))}
                                    </optgroup>
                                  )}
                                  {otherUdts.length > 0 && (
                                    <optgroup label="Other">
                                      {otherUdts.map(u => (
                                        <option key={u} value={u}>{deviceTypeLabel(u)}</option>
                                      ))}
                                    </optgroup>
                                  )}
                                </select>
                              )
                            })() : (
                              <span style={{ fontSize: 13, color: T.textPrimary }}>
                                {deviceTypeLabel(d.udt)}
                              </span>
                            )}
                          </Td>
                          <Td mono right>
                            {(() => {
                              const color  = ioMismatch ? '#DC2626' : manifestMismatch ? T.amber : T.accent
                              const bg     = ioMismatch     ? 'rgba(220,38,38,0.12)'
                                           : manifestMismatch ? 'rgba(200,140,0,0.10)'
                                           : T.accentDim
                              const border = ioMismatch     ? '1px solid rgba(220,38,38,0.4)'
                                           : manifestMismatch ? `1px solid rgba(200,140,0,0.35)`
                                           : 'none'
                              const title  = ioMismatch
                                ? `${d.sigs} signal(s) reported but none resolved in IO list`
                                : manifestMismatch
                                  ? `Signal count mismatch: device has ${d.sigs}, library expects ${exp} for ${d.udt}`
                                  : undefined
                              return (
                                <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                                  <button
                                    onClick={() => setSigModal({ device: d, signals: sigs, ioMismatch, exp, manifestMismatch })}
                                    title={title}
                                    style={{ background: bg, border, borderRadius: 4,
                                             color, fontFamily: "'JetBrains Mono',monospace",
                                             fontSize: 11, fontWeight: 700, padding: '2px 8px', cursor: 'pointer',
                                             display: 'flex', alignItems: 'center', gap: 4 }}>
                                    {(ioMismatch || manifestMismatch) && (
                                      <Icon name="warning" size={10} color={color} />
                                    )}
                                    {d.sigs}
                                  </button>
                                </div>
                              )
                            })()}
                          </Td>
                          <Td><StatusPill status={d.status} /></Td>
                          <Td>
                            {isEditing ? (
                              <div style={{ display: 'flex', gap: 6 }}>
                                <Btn size="sm" onClick={() => saveEdit(d)}>Save</Btn>
                                <Btn size="sm" variant="secondary" onClick={cancelEdit}>Cancel</Btn>
                              </div>
                            ) : d.status === 'Ambiguous' ? (
                              <div style={{ display: 'flex', gap: 6 }}>
                                <Btn size="sm" onClick={() => confirmResolved(d)}>Confirm</Btn>
                                <Btn size="sm" variant="secondary" onClick={() => startEdit(d)}>Edit</Btn>
                              </div>
                            ) : d.status === 'Resolved' ? (
                              <Btn size="sm" variant="ghost" icon="settings" onClick={() => startEdit(d)}>
                                Edit
                              </Btn>
                            ) : (
                              <Btn size="sm" variant="secondary" icon="settings" onClick={() => startEdit(d)}>
                                Edit
                              </Btn>
                            )}
                          </Td>
                        </tr>
                      )
                    })}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </div>

        <div style={{ padding: '12px 16px', borderTop: `1px solid ${T.border}`,
                      display: 'flex', justifyContent: 'flex-end', alignItems: 'center' }}>
          <Btn disabled={!canProceed} onClick={() => onNavigate('io-designer')}>
            IO Layout
            {!canProceed && devices.length > 0 ? ` (${attention} unresolved)` : ''}
            <Icon name="chevronRight" size={13} color="currentColor" />
          </Btn>
        </div>
      </Card>

      {sigModal && (
        <div onClick={() => setSigModal(null)} style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 100,
        }}>
          <div onClick={e => e.stopPropagation()} style={{
            background: T.surface, border: `1px solid ${T.border}`, borderRadius: 10,
            width: 560, maxHeight: '70vh', display: 'flex', flexDirection: 'column',
            boxShadow: '0 16px 48px rgba(0,0,0,0.3)',
          }}>
            <div style={{ padding: '16px 20px', borderBottom: `1px solid ${T.border}`,
                          display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
                  Signals —{' '}
                  <span style={{ fontFamily: "'JetBrains Mono',monospace" }}>
                    {sigModal.device.path}
                  </span>
                </div>
                <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                  {sigModal.device.tag && (
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11, color: T.accent }}>
                      {sigModal.device.tag}
                    </span>
                  )}
                  {sigModal.device.udt && (
                    <span style={{ fontSize: 11, color: T.textMuted }}>→ {sigModal.device.udt}</span>
                  )}
                  {sigModal.exp !== null && (
                    <span style={{
                      fontSize: 11,
                      color: sigModal.manifestMismatch ? T.amber : T.textMuted,
                      fontFamily: "'JetBrains Mono',monospace",
                    }}>
                      {sigModal.manifestMismatch
                        ? `⚠ ${sigModal.device.sigs} signals (library expects ${sigModal.exp})`
                        : `${sigModal.device.sigs} / ${sigModal.exp} signals ✓`}
                    </span>
                  )}
                </div>
              </div>
              <button onClick={() => setSigModal(null)}
                      style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 2 }}>
                <Icon name="x" size={16} color={T.textMuted} />
              </button>
            </div>

            <div style={{ overflowY: 'auto' }}>
              {sigModal.ioMismatch && (
                <div style={{ margin: '12px 20px 0', padding: '8px 12px',
                              background: 'rgba(220,38,38,0.08)',
                              border: '1px solid rgba(220,38,38,0.25)', borderRadius: 6,
                              fontSize: 12, color: '#DC2626', display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                  <Icon name="warning" size={14} color="#DC2626" style={{ flexShrink: 0, marginTop: 1 }} />
                  <span>
                    Backend counted {sigModal.device.sigs} signal(s) for this device, but none matched
                    in the loaded IO list. The instance path may be mismatched — verify the
                    <code style={{ fontFamily: "'JetBrains Mono',monospace", margin: '0 4px' }}>Instance</code>
                    column for rows assigned to <code style={{ fontFamily: "'JetBrains Mono',monospace" }}>{sigModal.device.path}</code>.
                  </span>
                </div>
              )}
              {sigModal.manifestMismatch && !sigModal.ioMismatch && (
                <div style={{ margin: '12px 20px 0', padding: '8px 12px',
                              background: 'rgba(200,140,0,0.08)',
                              border: '1px solid rgba(200,140,0,0.25)', borderRadius: 6,
                              fontSize: 12, color: T.amber, display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                  <Icon name="warning" size={14} color={T.amber} style={{ flexShrink: 0, marginTop: 1 }} />
                  <span>
                    Signal count mismatch: plant.json has {sigModal.device.sigs} signal(s) but the library
                    expects {sigModal.exp} for{' '}
                    <code style={{ fontFamily: "'JetBrains Mono',monospace", margin: '0 2px' }}>{sigModal.device.udt}</code>.
                    Check device wiring in plant.json or update the UDT assignment.
                  </span>
                </div>
              )}
              {sigModal.signals.length === 0
                ? <div style={{ padding: 20, textAlign: 'center', color: T.textMuted, fontSize: 12 }}>
                    No signal detail available.
                  </div>
                : <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr>
                        <Th>Type</Th><Th mono>Tag name</Th><Th>Comment</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {sigModal.signals.map((s, i) => (
                        <tr key={i}>
                          <Td>
                            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                           fontWeight: 700,
                                           color: TYPE_COLOR[s.io_type] || T.textSecondary }}>
                              {s.io_type}
                            </span>
                          </Td>
                          <Td mono>{s.tag_name}</Td>
                          <Td muted>{s.comment}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
              }
            </div>

            <div style={{ padding: '10px 20px', borderTop: `1px solid ${T.border}`, textAlign: 'right' }}>
              <Btn variant="secondary" size="sm" onClick={() => setSigModal(null)}>Close</Btn>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
