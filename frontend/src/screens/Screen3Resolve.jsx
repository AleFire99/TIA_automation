import { useState, useEffect } from 'react'
import { useTheme } from '../theme'
import { get, patch } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'
import StatusPill from '../components/StatusPill'
import InlineSelect from '../components/InlineSelect'
import { Th, Td } from '../components/Table'

const TYPE_COLOR = { DI: '#C41400', DO: '#7c5cfc', AI: '#D97706', AO: '#16A34A' }

export default function Screen3Resolve({ onNavigate, rows }) {
  const { T } = useTheme()
  const [devices, setDevices] = useState([])
  const [udtMap, setUdtMap]   = useState({})
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)   // device idx being edited
  const [editBuf, setEditBuf] = useState({})
  const [sigModal, setSigModal] = useState(null)

  useEffect(() => {
    Promise.all([
      get('/devices'),
      get('/manifest/udts').catch(() => ({})),
    ]).then(([devs, udts]) => {
      setDevices(devs)
      setUdtMap(udts)
    }).finally(() => setLoading(false))
  }, [])

  const udtNames = Object.keys(udtMap)

  const signalsFor = (path) => {
    if (!rows?.length) return []
    // top device name = last segment of "Area.Dev" path, same as instance.split('.')[0]
    const topDev = path.split('.').pop()
    return rows
      .filter(r => r.instance && r.instance.split('.')[0] === topDev)
      .map(r => ({ type: r.io_type, addr: r.address, tag: r.tag_name, comment: r.comment }))
  }

  const startEdit = (d) => {
    setEditing(d.idx)
    setEditBuf({ path: d.path, tag: d.tag, udt: d.udt })
  }
  const cancelEdit = () => { setEditing(null); setEditBuf({}) }

  const saveEdit = async (d) => {
    try {
      const updated = await patch(`/devices/${d.idx}`, editBuf)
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

  const resolved  = devices.filter(d => d.status === 'Resolved').length
  const attention = devices.length - resolved
  const canProceed = attention === 0 && devices.length > 0

  const rowBg = {
    Resolved:   'transparent',
    Ambiguous:  'rgba(200,140,0,0.04)',
    Unresolved: 'rgba(220,38,38,0.04)',
  }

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

      {/* Header row */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end' }}>
        <div>
          <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
            Device Resolution
          </div>
          <div style={{ fontSize: 13, color: T.textSecondary }}>
            Auto-matched device instances to library UDTs. Review ambiguous and unresolved entries.
          </div>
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
        </div>
      </div>

      {/* Warnings */}
      {devices.length === 0 && (
        <div style={{ padding: '14px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.2)`, borderRadius: 6,
                      fontSize: 13, color: T.amber }}>
          No devices loaded — go back and upload files first.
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

      {/* Table */}
      <Card style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <div style={{ overflowY: 'auto', flex: 1 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
              <tr>
                <Th mono>Instance path</Th><Th mono>Tag name</Th><Th>UDT</Th>
                <Th right>Signals</Th><Th>Status</Th><Th>Action</Th>
              </tr>
            </thead>
            <tbody>
              {devices.map(d => {
                const isEditing = editing === d.idx
                return (
                  <tr key={d.idx} style={{ background: rowBg[d.status] || 'transparent' }}>

                    {/* Instance path */}
                    <Td mono>
                      {isEditing
                        ? <input value={editBuf.path || ''}
                            onChange={e => setEditBuf(b => ({ ...b, path: e.target.value }))}
                            style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                     background: T.elevated, border: `1px solid ${T.accent}`,
                                     borderRadius: 4, color: T.textPrimary,
                                     padding: '3px 7px', outline: 'none', width: '100%' }} />
                        : d.path}
                    </Td>

                    {/* Tag name */}
                    <Td mono>
                      {isEditing
                        ? <input value={editBuf.tag || ''} placeholder="e.g. XV01"
                            onChange={e => setEditBuf(b => ({ ...b, tag: e.target.value }))}
                            style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                     background: T.elevated, border: `1px solid ${T.accent}`,
                                     borderRadius: 4, color: T.textPrimary,
                                     padding: '3px 7px', outline: 'none' }} />
                        : <span style={{ color: d.tag ? T.textPrimary : T.textMuted }}>
                            {d.tag || '—'}
                          </span>
                      }
                    </Td>

                    {/* UDT */}
                    <Td>
                      {isEditing || d.status === 'Unresolved' ? (
                        <InlineSelect
                          value={isEditing ? (editBuf.udt || '— select UDT —') : (d.udt || '— select UDT —')}
                          onChange={v => {
                            const udt = v === '— select UDT —' ? '' : v
                            if (isEditing) setEditBuf(b => ({ ...b, udt }))
                            else patchUdt(d, udt)
                          }}
                          options={['— select UDT —', ...udtNames]}
                        />
                      ) : (
                        <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11 }}>
                          {d.udt}
                        </span>
                      )}
                    </Td>

                    {/* Signals count — opens modal */}
                    <Td mono right>
                      {(() => {
                        const sigs = signalsFor(d.path)
                        const mismatch = d.sigs > 0 && sigs.length === 0
                        return (
                          <button
                            onClick={() => setSigModal({ device: d, signals: sigs, mismatch })}
                            title={mismatch ? `Backend reports ${d.sigs} signal(s) but none resolved in frontend — check instance path` : undefined}
                            style={{ background: mismatch ? 'rgba(220,38,38,0.12)' : T.accentDim,
                                     border: mismatch ? '1px solid rgba(220,38,38,0.4)' : 'none',
                                     borderRadius: 4,
                                     color: mismatch ? '#DC2626' : T.accent,
                                     fontFamily: "'JetBrains Mono',monospace",
                                     fontSize: 11, fontWeight: 700, padding: '2px 8px', cursor: 'pointer',
                                     display: 'flex', alignItems: 'center', gap: 4 }}>
                            {mismatch && <Icon name="warning" size={10} color="#DC2626" />}
                            {d.sigs}
                          </button>
                        )
                      })()}
                    </Td>

                    {/* Status */}
                    <Td><StatusPill status={d.status} /></Td>

                    {/* Action */}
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
            </tbody>
          </table>
        </div>

        <div style={{ padding: '12px 16px', borderTop: `1px solid ${T.border}`,
                      display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Btn variant="secondary" icon="chevronLeft" onClick={() => onNavigate('import')}>Back</Btn>
          <Btn disabled={!canProceed} onClick={() => onNavigate('config')} icon="settings">
            Configure pipeline
            {!canProceed && devices.length > 0 ? ` (${attention} unresolved)` : ''}
          </Btn>
        </div>
      </Card>

      {/* Signal detail modal */}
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
                <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                  {sigModal.device.tag && (
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11, color: T.accent }}>
                      {sigModal.device.tag}
                    </span>
                  )}
                  {sigModal.device.udt && (
                    <span style={{ fontSize: 11, color: T.textMuted }}>→ {sigModal.device.udt}</span>
                  )}
                </div>
              </div>
              <button onClick={() => setSigModal(null)}
                      style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 2 }}>
                <Icon name="x" size={16} color={T.textMuted} />
              </button>
            </div>

            <div style={{ overflowY: 'auto' }}>
              {sigModal.mismatch && (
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
              {sigModal.signals.length === 0
                ? <div style={{ padding: 20, textAlign: 'center', color: T.textMuted, fontSize: 12 }}>
                    No signal detail available.
                  </div>
                : <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr>
                        <Th>Type</Th><Th mono>Address</Th><Th mono>Tag name</Th><Th>Comment</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {sigModal.signals.map((s, i) => (
                        <tr key={i}>
                          <Td>
                            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                           fontWeight: 700,
                                           color: TYPE_COLOR[s.type] || T.textSecondary }}>
                              {s.type}
                            </span>
                          </Td>
                          <Td mono>{s.addr}</Td>
                          <Td mono>{s.tag}</Td>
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
