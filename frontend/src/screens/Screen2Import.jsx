import { useState, useRef } from 'react'
import { useTheme } from '../theme'
import { upload, del } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'
import StatusPill from '../components/StatusPill'
import { Th, Td } from '../components/Table'

const TYPE_COLOR = { DI: '#C41400', DO: '#7c5cfc', AI: '#D97706', AO: '#16A34A' }

function DropZone({ label, hint, accept, loaded, loading, dragging, onDragOver, onDragLeave, onDrop, onClick, filename, icon }) {
  const { T } = useTheme()
  return (
    <div style={{ flex: 1 }}>
      <div style={{ fontSize: 11, fontWeight: 600, color: T.textSecondary,
                    letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 8 }}>
        {label}
      </div>
      {loaded ? (
        <div onClick={onClick} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '12px 14px',
                      background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`, borderRadius: 8,
                      cursor: 'pointer' }}
             title="Click to replace file">
          <Icon name="check" size={15} color={T.green} />
          <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                         color: T.textPrimary, flex: 1 }}>{filename}</span>
          <Icon name="refresh" size={13} color={T.textMuted} />
        </div>
      ) : (
        <div
          onDragOver={e => { e.preventDefault(); onDragOver() }}
          onDragLeave={onDragLeave}
          onDrop={e => { e.preventDefault(); onDrop(e.dataTransfer.files[0]) }}
          onClick={onClick}
          style={{
            border: `2px dashed ${dragging ? T.accent : T.border}`, borderRadius: 8,
            padding: '28px 20px', display: 'flex', flexDirection: 'column',
            alignItems: 'center', gap: 10, cursor: loading ? 'wait' : 'pointer',
            transition: 'all 0.2s', background: dragging ? T.accentDim : T.elevated,
          }}
        >
          {loading
            ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
                <Icon name="loader" size={22} color={T.accent} />
              </div>
            : <Icon name={icon} size={22} color={dragging ? T.accent : T.textMuted} />
          }
          <div style={{ textAlign: 'center' }}>
            <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 3,
                          color: dragging ? T.accent : T.textPrimary }}>
              {loading ? 'Uploading…' : `Drop ${accept} here`}
            </div>
            <div style={{ fontSize: 11, color: T.textSecondary }}>{hint}</div>
          </div>
        </div>
      )}
    </div>
  )
}

const STATUS_COLOR  = { Resolved: '#16A34A', Unresolved: '#DC2626', Ambiguous: '#D97706' }
const CAT_COLOR = {
  DI: '#C41400', DO: '#7c5cfc', AI: '#D97706', AO: '#16A34A',
  BusAdapter: '#0891b2', Siwarex: '#ca8a04', Mixed: '#6b7280', Other: '#9ca3af',
}
function CatPill({ cat }) {
  const color = CAT_COLOR[cat] || '#9ca3af'
  return (
    <span style={{
      fontFamily: "'JetBrains Mono',monospace", fontSize: 10, fontWeight: 700,
      color, background: `${color}18`, padding: '2px 8px', borderRadius: 4,
    }}>{cat}</span>
  )
}
function IoCount({ value, color }) {
  if (!value) return <span style={{ color: '#6b7280', fontSize: 11 }}>—</span>
  return <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11, fontWeight: 700, color }}>{value}</span>
}

export default function Screen2Import({ onNavigate, onXlsxLoaded, onPlantLoaded }) {
  const { T } = useTheme()
  const [plantData, setPlantData]   = useState(null)
  const [xlsxData, setXlsxData]     = useState(null)
  const [plantLoading, setPlantLoading] = useState(false)
  const [xlsxLoading, setXlsxLoading]  = useState(false)
  const [error, setError]           = useState(null)
  const [draggingPlant, setDraggingPlant] = useState(false)
  const [draggingXlsx, setDraggingXlsx]   = useState(false)
  const [activeTab, setActiveTab]   = useState('plant')
  const plantRef = useRef(null)
  const xlsxRef  = useRef(null)

  const plantMode  = !!plantData
  const xlsxMode   = !!xlsxData && !plantData
  const canContinue = plantMode || xlsxMode

  const handlePlant = async (file) => {
    if (!file) return
    setPlantLoading(true); setError(null)
    try {
      const data = await upload('/plant', file)
      setPlantData(data)
      onPlantLoaded(true)
      setActiveTab('plant')
    } catch (e) {
      setError('Failed to parse plant.json: ' + e.message)
    } finally { setPlantLoading(false) }
  }

  const handleXlsx = async (file) => {
    if (!file) return
    setXlsxLoading(true); setError(null)
    try {
      const data = await upload('/upload/xlsx', file)
      setXlsxData(data)
      onXlsxLoaded(data.rows || [])
      setActiveTab('io_list')
    } catch (e) {
      setError('Failed to parse IO list: ' + e.message)
    } finally { setXlsxLoading(false) }
  }

  const handleReset = async () => {
    try { await del('/plant') } catch {}
    try { await del('/upload') } catch {}
    setPlantData(null); setXlsxData(null); setError(null)
    onXlsxLoaded([]); onPlantLoaded(false)
  }

  return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column',
                  gap: 24, height: '100%', boxSizing: 'border-box' }}>
      <div>
        <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Upload Source Files
        </div>
        <div style={{ fontSize: 13, color: T.textSecondary }}>
          Upload <strong>plant.json</strong> to start. For legacy projects, load an IO list (xlsx/csv) — hardware check is done in the IO List step.
        </div>
      </div>

      <div style={{ display: 'flex', gap: 16 }}>
        <input ref={plantRef} type="file" accept=".json" style={{ display: 'none' }}
               onChange={e => { handlePlant(e.target.files[0]); e.target.value = '' }} />
        <input ref={xlsxRef}  type="file" accept=".xlsx,.xls,.csv" style={{ display: 'none' }}
               onChange={e => { handleXlsx(e.target.files[0]); e.target.value = '' }} />

        <DropZone label="Plant model — plant.json" hint="Structured export from Plant 3D via SQL extractor" accept=".json" icon="globe"
          loaded={!!plantData} loading={plantLoading} dragging={draggingPlant}
          filename={plantData ? `${plantData.project_name}.json` : null}
          onDragOver={() => setDraggingPlant(true)} onDragLeave={() => setDraggingPlant(false)}
          onDrop={handlePlant}
          onClick={() => plantRef.current?.click()} />

        <DropZone label="IO list — Excel / CSV (legacy)" hint="Excel: sheet PLC_TAGS required · CSV: same columns" accept=".xlsx,.csv" icon="table"
          loaded={!!xlsxData} loading={xlsxLoading} dragging={draggingXlsx}
          filename={xlsxData?.filename}
          onDragOver={() => setDraggingXlsx(true)} onDragLeave={() => setDraggingXlsx(false)}
          onDrop={handleXlsx}
          onClick={() => xlsxRef.current?.click()} />
      </div>

      {error && (
        <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="x" size={14} color={T.red} />
          <span style={{ fontSize: 12, color: T.red }}>{error}</span>
        </div>
      )}

      {!canContinue && !error && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: T.textMuted }}>
          <span style={{ color: plantData ? T.green : T.textMuted }}>● plant.json</span>
          <span style={{ color: T.textMuted, opacity: 0.4 }}>or</span>
          <span style={{ color: xlsxData ? T.green : T.textMuted }}>● IO list (legacy)</span>
          <span>— required to continue</span>
        </div>
      )}

      {xlsxData?.raw_signals > 0 && (
        <div style={{ display: 'flex', gap: 8, padding: '8px 12px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="warning" size={14} color={T.amber} />
          <span style={{ fontSize: 12, color: T.amber }}>
            <strong>{xlsxData.raw_signals} signals</strong> have no Instance path — mapped as raw signals.
          </span>
        </div>
      )}

      {/* Panels — each appears as soon as its file is loaded */}
      {(plantData || xlsxData) && (() => {
        const tabs = [
          plantData && ['plant', 'globe', `Plant Model — ${plantData.project_name}`],
          xlsxData  && ['io_list', 'table', `IO List (${xlsxData.total})`],
        ].filter(Boolean)
        const safeTab = tabs.find(([id]) => id === activeTab) ? activeTab : tabs[0]?.[0]

        return (
          <>
            {/* Tab switcher */}
            <div style={{ display: 'flex', gap: 2, borderBottom: `1px solid ${T.border}`, marginBottom: -1 }}>
              {tabs.map(([id, icon, label]) => (
                <button key={id} onClick={() => setActiveTab(id)} style={{
                  display: 'flex', alignItems: 'center', gap: 6,
                  padding: '7px 14px', background: 'none', border: 'none',
                  borderBottom: safeTab === id ? `2px solid ${T.accent}` : '2px solid transparent',
                  color: safeTab === id ? T.accent : T.textSecondary,
                  fontWeight: safeTab === id ? 700 : 500, fontSize: 12,
                  cursor: 'pointer', transition: 'all 0.15s',
                }}>
                  <Icon name={icon} size={13} color="currentColor" />
                  {label}
                </button>
              ))}
            </div>

            <Card style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
              {safeTab === 'plant' && plantData && (
                <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 20 }}>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
                    {[
                      { label: 'Project', value: plantData.project_name },
                      { label: 'Areas', value: plantData.area_count },
                      { label: 'Devices', value: plantData.device_count },
                      { label: 'Signals', value: plantData.signal_count },
                      { label: 'Resolved', value: (plantData.devices || []).filter(d => d.status === 'Resolved').length },
                      { label: 'Unresolved', value: (plantData.devices || []).filter(d => d.status !== 'Resolved').length },
                    ].map(({ label, value }) => (
                      <div key={label} style={{ padding: '12px 16px', background: T.base, borderRadius: 8,
                                                border: `1px solid ${T.border}` }}>
                        <div style={{ fontSize: 10, fontWeight: 600, color: T.textMuted,
                                      textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 4 }}>
                          {label}
                        </div>
                        <div style={{ fontSize: 20, fontWeight: 700, color: T.textPrimary,
                                      fontFamily: "'JetBrains Mono',monospace" }}>
                          {value}
                        </div>
                      </div>
                    ))}
                  </div>
                  {(plantData.devices || []).length > 0 && (
                    <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                      <thead>
                        <tr>
                          <Th>Path</Th><Th>UDT</Th><Th>#&nbsp;Signals</Th><Th>Status</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {plantData.devices.map((d, i) => (
                          <tr key={i}>
                            <Td mono>{d.path}</Td>
                            <Td mono muted>{d.udt || '—'}</Td>
                            <Td mono>{d.sigs}</Td>
                            <Td>
                              <span style={{ fontSize: 11, fontWeight: 700,
                                             color: d.status === 'Resolved' ? T.green : T.red }}>
                                {d.status}
                              </span>
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
              {safeTab === 'io_list' && xlsxData && (
                <div style={{ overflowX: 'auto', overflowY: 'auto', flex: 1 }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 800 }}>
                    <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
                      <tr>
                        <Th>CPU</Th><Th>IO Type</Th><Th mono>Address</Th><Th mono>Tag Name</Th>
                        <Th>Tag Table</Th><Th mono>Instance</Th><Th>Comment</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {xlsxData.rows.map((r, i) => (
                        <tr key={i} style={{ background: !r.instance ? 'rgba(200,140,0,0.04)' : 'transparent' }}>
                          <Td mono muted>{r.cpu}</Td>
                          <Td>
                            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                           fontWeight: 700, color: TYPE_COLOR[r.io_type] || T.textSecondary }}>
                              {r.io_type}
                            </span>
                          </Td>
                          <Td mono>{r.address}</Td>
                          <Td mono>{r.tag_name}</Td>
                          <Td muted>{r.tag_table}</Td>
                          <Td mono warning={!r.instance}>
                            {r.instance || <span style={{ color: T.amber, opacity: 0.7 }}>— raw signal —</span>}
                          </Td>
                          <Td muted>{r.comment}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div style={{ padding: '10px 16px', borderTop: `1px solid ${T.border}`,
                            display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: T.textMuted }}>
                  {safeTab === 'plant' && plantData
                    ? `${plantData.device_count} devices · ${plantData.signal_count} signals`
                    : safeTab === 'io_list' && xlsxData
                    ? `Showing ${xlsxData.total} rows`
                    : ''}
                </span>
                {canContinue
                  ? <Btn onClick={() => onNavigate('resolve')}>
                      Continue <Icon name="chevronRight" size={13} color="currentColor" />
                    </Btn>
                  : <span style={{ fontSize: 12, color: T.textMuted }}>
                      Load plant.json or legacy IO list to continue
                    </span>
                }
              </div>
            </Card>
          </>
        )
      })()}
    </div>
  )
}
