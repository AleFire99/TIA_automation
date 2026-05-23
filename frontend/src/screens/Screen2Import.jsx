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
  const [amlData,  setAmlData]      = useState(null)
  const [plantLoading, setPlantLoading] = useState(false)
  const [xlsxLoading, setXlsxLoading]  = useState(false)
  const [amlLoading,  setAmlLoading]   = useState(false)
  const [error, setError]           = useState(null)
  const [draggingPlant, setDraggingPlant] = useState(false)
  const [draggingXlsx, setDraggingXlsx]   = useState(false)
  const [draggingAml,  setDraggingAml]    = useState(false)
  const [activeTab, setActiveTab]   = useState('plant')
  const plantRef = useRef(null)
  const xlsxRef  = useRef(null)
  const amlRef   = useRef(null)

  // plant.json mode: primary path. xlsx mode: legacy fallback.
  const plantMode  = !!plantData
  const xlsxMode   = !!xlsxData && !plantData
  const bothLoaded = !!xlsxData && !!amlData && !plantData
  const canContinue = plantMode || bothLoaded

  // CPU name consistency (xlsx mode only)
  const xlsxCpus = xlsxData
    ? [...new Set(xlsxData.rows.map(r => r.cpu).filter(Boolean))]
    : []
  const amlStationNames = (amlData?.stations || []).map(s => s.name)
  const unknownCpus    = bothLoaded ? xlsxCpus.filter(c => !amlStationNames.some(n => n.toLowerCase() === c.toLowerCase())) : []
  const unusedStations = bothLoaded ? amlStationNames.filter(n => !xlsxCpus.some(c => c.toLowerCase() === n.toLowerCase())) : []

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

  const handleAml = async (file) => {
    if (!file) return
    setAmlLoading(true); setError(null)
    try {
      const data = await upload('/upload/aml', file)
      setAmlData(data)
      setActiveTab('hardware')
    } catch (e) {
      setError('Failed to parse AML file: ' + e.message)
    } finally { setAmlLoading(false) }
  }

  const handleReset = async () => {
    try { await del('/plant') } catch {}
    try { await del('/upload') } catch {}
    setPlantData(null); setXlsxData(null); setAmlData(null); setError(null)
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
          Upload a <strong>plant.json</strong> (primary) — or fall back to Excel IO list + AML hardware config.
        </div>
      </div>

      <div style={{ display: 'flex', gap: 16 }}>
        <input ref={plantRef} type="file" accept=".json" style={{ display: 'none' }}
               onChange={e => { handlePlant(e.target.files[0]); e.target.value = '' }} />
        <input ref={xlsxRef}  type="file" accept=".xlsx,.xls,.csv" style={{ display: 'none' }}
               onChange={e => { handleXlsx(e.target.files[0]); e.target.value = '' }} />
        <input ref={amlRef}   type="file" accept=".aml" style={{ display: 'none' }}
               onChange={e => { handleAml(e.target.files[0]); e.target.value = '' }} />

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

        <DropZone label="Hardware config — AML" hint="Exported from TIA Portal hardware catalog" accept=".aml" icon="cpu"
          loaded={!!amlData} loading={amlLoading} dragging={draggingAml}
          filename={amlData?.filename}
          onDragOver={() => setDraggingAml(true)} onDragLeave={() => setDraggingAml(false)}
          onDrop={handleAml}
          onClick={() => amlRef.current?.click()} />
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
          <span style={{ color: xlsxData ? T.green : T.textMuted }}>● IO list</span>
          <span>+</span>
          <span style={{ color: amlData ? T.green : T.textMuted }}>● AML config</span>
          <span>— plant.json or both legacy files required to continue</span>
        </div>
      )}

      {/* Warnings — visible as soon as both files are loaded */}
      {xlsxData?.raw_signals > 0 && (
        <div style={{ display: 'flex', gap: 8, padding: '8px 12px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="warning" size={14} color={T.amber} />
          <span style={{ fontSize: 12, color: T.amber }}>
            <strong>{xlsxData.raw_signals} signals</strong> have no Instance path — mapped as raw signals.
          </span>
        </div>
      )}
      {unknownCpus.length > 0 && (
        <div style={{ display: 'flex', gap: 8, padding: '8px 12px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center', flexWrap: 'wrap' }}>
          <Icon name="x" size={14} color={T.red} />
          <span style={{ fontSize: 12, color: T.red }}>
            <strong>CPU name mismatch</strong> — IO list references{' '}
            {unknownCpus.map((c, i) => (
              <span key={c}>
                <code style={{ fontFamily: "'JetBrains Mono',monospace", background: 'rgba(220,38,38,0.12)',
                               padding: '1px 5px', borderRadius: 3 }}>{c}</code>
                {i < unknownCpus.length - 1 ? ', ' : ''}
              </span>
            ))}{' '}
            not found in AML stations ({amlStationNames.join(', ')}).
          </span>
        </div>
      )}
      {unusedStations.length > 0 && (
        <div style={{ display: 'flex', gap: 8, padding: '8px 12px', background: T.amberDim,
                      border: `1px solid rgba(200,140,0,0.25)`, borderRadius: 6, alignItems: 'center', flexWrap: 'wrap' }}>
          <Icon name="warning" size={14} color={T.amber} />
          <span style={{ fontSize: 12, color: T.amber }}>
            AML station{unusedStations.length > 1 ? 's' : ''}{' '}
            {unusedStations.map((n, i) => (
              <span key={n}>
                <code style={{ fontFamily: "'JetBrains Mono',monospace", background: 'rgba(200,140,0,0.12)',
                               padding: '1px 5px', borderRadius: 3 }}>{n}</code>
                {i < unusedStations.length - 1 ? ', ' : ''}
              </span>
            ))}{' '}
            not referenced in IO list.
          </span>
        </div>
      )}

      {/* Panels — each appears as soon as its file is loaded */}
      {(plantData || xlsxData || amlData) && (() => {
        const tabs = [
          plantData && ['plant', 'globe', `Plant Model — ${plantData.project_name}`],
          xlsxData  && ['io_list', 'table', `IO List (${xlsxData.total})`],
          amlData   && ['hardware', 'cpu',   `Hardware Config (${(amlData.stations || []).length} station${(amlData.stations || []).length !== 1 ? 's' : ''})`],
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
                      {xlsxData.rows.map((r, i) => {
                        const cpuMismatch = bothLoaded && unknownCpus.includes(r.cpu)
                        return (
                          <tr key={i} style={{ background: !r.instance ? 'rgba(200,140,0,0.04)' : 'transparent' }}>
                            <Td mono muted>
                              <span style={{ color: cpuMismatch ? T.red : undefined }}>{r.cpu}</span>
                            </Td>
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
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {safeTab === 'hardware' && amlData && (
                <div style={{ overflowY: 'auto', flex: 1 }}>
                  {/* Grand totals bar */}
                  {amlData.grand_totals && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '10px 16px',
                                  borderBottom: `1px solid ${T.border}`, background: T.elevated, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 11, color: T.textSecondary, fontWeight: 600 }}>TOTAL</span>
                      {[['DI', 'di'], ['DO', 'do'], ['AI', 'ai'], ['AO', 'ao']].map(([label, key]) => (
                        <span key={key} style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                          <CatPill cat={label} />
                          <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                                         fontWeight: 700, color: amlData.grand_totals[key] ? T.textPrimary : T.textMuted }}>
                            {amlData.grand_totals[key]}
                          </span>
                        </span>
                      ))}
                    </div>
                  )}
                  {(amlData.stations || []).map((station, si) => {
                    const nameConflict = bothLoaded && !xlsxCpus.some(c => c.toLowerCase() === station.name.toLowerCase())
                    return (
                      <div key={si} style={{ borderBottom: `1px solid ${T.border}` }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 16px',
                                      background: nameConflict && bothLoaded ? 'rgba(200,140,0,0.04)' : T.elevated }}>
                          <Icon name="cpu" size={13} color={nameConflict && bothLoaded ? T.amber : T.accent} />
                          <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                                         fontWeight: 700, color: nameConflict && bothLoaded ? T.amber : T.textPrimary }}>
                            {station.name}
                          </span>
                          <span style={{ fontSize: 11, color: T.textMuted }}>{station.device_type}</span>
                          {station.cpu && (
                            <>
                              <span style={{ color: T.border }}>·</span>
                              <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                             color: T.accent }}>{station.cpu.type_name}</span>
                              {station.cpu.ip && (
                                <>
                                  <span style={{ color: T.border }}>·</span>
                                  <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 11,
                                                 color: T.textSecondary }}>{station.cpu.ip}</span>
                                </>
                              )}
                            </>
                          )}
                          <span style={{ marginLeft: 'auto', fontSize: 11, color: T.textMuted }}>
                            {station.modules.length} module{station.modules.length !== 1 ? 's' : ''}
                            {' · '}
                            <span style={{ color: CAT_COLOR.DI }}>DI {station.totals.di}</span>
                            {' '}
                            <span style={{ color: CAT_COLOR.DO }}>DO {station.totals.do}</span>
                            {' '}
                            <span style={{ color: CAT_COLOR.AI }}>AI {station.totals.ai}</span>
                            {' '}
                            <span style={{ color: CAT_COLOR.AO }}>AO {station.totals.ao}</span>
                          </span>
                        </div>
                        {station.modules.length > 0 && (
                          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 600 }}>
                            <thead>
                              <tr>
                                <Th>#</Th><Th mono>Module</Th><Th mono>Order No.</Th>
                                <Th>Type</Th>
                                <Th style={{ color: CAT_COLOR.DI }}>DI</Th>
                                <Th style={{ color: CAT_COLOR.DO }}>DO</Th>
                                <Th style={{ color: CAT_COLOR.AI }}>AI</Th>
                                <Th style={{ color: CAT_COLOR.AO }}>AO</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {station.modules.map((m, mi) => (
                                <tr key={mi}>
                                  <Td mono muted>{m.position}</Td>
                                  <Td mono>{m.type_name || m.name}</Td>
                                  <Td mono muted>{m.order_number}</Td>
                                  <Td><CatPill cat={m.category} /></Td>
                                  <Td><IoCount value={m.di} color={CAT_COLOR.DI} /></Td>
                                  <Td><IoCount value={m.do} color={CAT_COLOR.DO} /></Td>
                                  <Td><IoCount value={m.ai} color={CAT_COLOR.AI} /></Td>
                                  <Td><IoCount value={m.ao} color={CAT_COLOR.AO} /></Td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        )}
                      </div>
                    )
                  })}
                  {(!amlData.stations || amlData.stations.length === 0) && (
                    <div style={{ padding: 32, textAlign: 'center', color: T.textMuted, fontSize: 13 }}>
                      No PLC stations found in AML file.
                    </div>
                  )}
                </div>
              )}

              <div style={{ padding: '10px 16px', borderTop: `1px solid ${T.border}`,
                            display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: T.textMuted }}>
                  {safeTab === 'plant' && plantData
                    ? `${plantData.device_count} devices · ${plantData.signal_count} signals`
                    : safeTab === 'io_list' && xlsxData
                    ? `Showing ${xlsxData.total} rows`
                    : safeTab === 'hardware' && amlData
                    ? `${(amlData.stations || []).length} station${(amlData.stations || []).length !== 1 ? 's' : ''} · ${(amlData.stations || []).reduce((s, st) => s + st.modules.length, 0)} modules`
                    : ''}
                </span>
                {canContinue
                  ? <Btn onClick={() => onNavigate('resolve')}>
                      Continue <Icon name="chevronRight" size={13} color="currentColor" />
                    </Btn>
                  : <span style={{ fontSize: 12, color: T.textMuted }}>
                      {plantData ? 'Loading…' : 'Load plant.json or both legacy files to continue'}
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
