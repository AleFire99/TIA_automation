import { useState, useRef } from 'react'
import { useTheme } from '../theme'
import { upload, del } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import { Th, Td } from '../components/Table'

export default function Screen2Import({ onNavigate, onPlantLoaded }) {
  const { T } = useTheme()
  const [plantData, setPlantData]       = useState(null)
  const [plantLoading, setPlantLoading] = useState(false)
  const [error, setError]               = useState(null)
  const [dragging, setDragging]         = useState(false)
  const fileRef = useRef(null)

  const handleFile = async (file) => {
    if (!file) return
    setPlantLoading(true); setError(null)
    try {
      const data = await upload('/plant', file)
      setPlantData(data)
      onPlantLoaded(true)
    } catch (e) {
      setError('Failed to parse plant.json: ' + e.message)
    } finally { setPlantLoading(false) }
  }

  const handleReset = async () => {
    try { await del('/plant') } catch {}
    setPlantData(null); setError(null)
    onPlantLoaded(false)
  }

  return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column',
                  gap: 24, maxWidth: 860 }}>

      <div>
        <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Upload plant.json
        </div>
        <div style={{ fontSize: 13, color: T.textSecondary }}>
          Structured export from Autodesk Plant 3D via SQL extractor. Drives IO list generation,
          document export, and code generation.
        </div>
      </div>

      <input ref={fileRef} type="file" accept=".json" style={{ display: 'none' }}
             onChange={e => { handleFile(e.target.files[0]); e.target.value = '' }} />

      {/* Drop zone */}
      {plantData ? (
        <div onClick={() => fileRef.current?.click()}
             style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '14px 18px',
                      background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`,
                      borderRadius: 10, cursor: 'pointer' }}
             title="Click to replace">
          <Icon name="check" size={16} color={T.green} />
          <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                         color: T.textPrimary, flex: 1 }}>
            {plantData.project_name}.json
          </span>
          <Icon name="refresh" size={13} color={T.textMuted} />
        </div>
      ) : (
        <div
          onDragOver={e => { e.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={e => { e.preventDefault(); setDragging(false); handleFile(e.dataTransfer.files[0]) }}
          onClick={() => fileRef.current?.click()}
          style={{
            border: `2px dashed ${dragging ? T.accent : T.border}`, borderRadius: 10,
            padding: '40px 20px', display: 'flex', flexDirection: 'column',
            alignItems: 'center', gap: 12, cursor: plantLoading ? 'wait' : 'pointer',
            transition: 'all 0.2s', background: dragging ? T.accentDim : T.elevated,
          }}
        >
          {plantLoading
            ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
                <Icon name="loader" size={24} color={T.accent} />
              </div>
            : <Icon name="globe" size={24} color={dragging ? T.accent : T.textMuted} />
          }
          <div style={{ textAlign: 'center' }}>
            <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4,
                          color: dragging ? T.accent : T.textPrimary }}>
              {plantLoading ? 'Uploading…' : 'Drop plant.json here'}
            </div>
            <div style={{ fontSize: 12, color: T.textSecondary }}>
              or click to browse
            </div>
          </div>
        </div>
      )}

      {error && (
        <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="x" size={14} color={T.red} />
          <span style={{ fontSize: 12, color: T.red }}>{error}</span>
        </div>
      )}

      {/* Inline preview */}
      {plantData && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
            {[
              { label: 'Project',    value: plantData.project_name },
              { label: 'Areas',      value: plantData.area_count },
              { label: 'Devices',    value: plantData.device_count },
              { label: 'Signals',    value: plantData.signal_count },
              { label: 'Resolved',   value: (plantData.devices || []).filter(d => d.status === 'Resolved').length },
              { label: 'Unresolved', value: (plantData.devices || []).filter(d => d.status !== 'Resolved').length },
            ].map(({ label, value }) => (
              <div key={label} style={{ padding: '12px 16px', background: T.elevated, borderRadius: 8,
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
                <tr><Th>Path</Th><Th>UDT</Th><Th># Signals</Th><Th>Status</Th></tr>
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

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                        paddingTop: 4 }}>
            <button onClick={handleReset} style={{ background: 'none', border: 'none',
                               fontSize: 12, color: T.textMuted, cursor: 'pointer',
                               padding: '4px 0', fontFamily: 'inherit' }}>
              Reset
            </button>
            <Btn onClick={() => onNavigate('resolve')}>
              Continue <Icon name="chevronRight" size={13} color="currentColor" />
            </Btn>
          </div>
        </>
      )}

    </div>
  )
}
