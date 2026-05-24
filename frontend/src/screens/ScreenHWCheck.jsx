import { useState, useRef, useEffect, useMemo } from 'react'
import { useTheme } from '../theme'
import { get, post, upload, downloadFile } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'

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

function DocCard({ title, description, icon, onGenerate, generating, format }) {
  const { T } = useTheme()
  return (
    <Card style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '18px 20px' }}>
      <div style={{ width: 40, height: 40, borderRadius: 10, background: T.accentDim,
                    display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
        <Icon name={icon} size={18} color={T.accent} />
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: T.textPrimary, marginBottom: 2 }}>{title}</div>
        <div style={{ fontSize: 11, color: T.textSecondary }}>{description}</div>
      </div>
      <span style={{ fontSize: 10, fontWeight: 600, color: T.textMuted,
                     background: T.elevated, border: `1px solid ${T.border}`,
                     padding: '2px 8px', borderRadius: 4, fontFamily: "'JetBrains Mono',monospace" }}>
        {format}
      </span>
      <Btn onClick={onGenerate} disabled={generating}>
        {generating
          ? <><div style={{ animation: 'spin 1s linear infinite', display: 'inline-flex' }}>
                <Icon name="loader" size={13} color="currentColor" />
              </div> Generating…</>
          : <><Icon name="download" size={13} color="currentColor" /> Generate</>
        }
      </Btn>
    </Card>
  )
}

export default function ScreenHWCheck({ onNavigate, amlData, onAmlData, plantLoaded }) {
  const { T } = useTheme()
  const [checkResult, setCheckResult] = useState(null)
  const [checking, setChecking]       = useState(false)
  const [replaceLoading, setReplaceLoading] = useState(false)
  const [replaceError, setReplaceError]     = useState(null)
  const [amlDragging, setAmlDragging]       = useState(false)
  const [xlsxData, setXlsxData]             = useState(null)
  const [xlsxLoading, setXlsxLoading]       = useState(false)
  const [xlsxError, setXlsxError]           = useState(null)
  const [xlsxDragging, setXlsxDragging]     = useState(false)
  const [networkGenerating, setNetworkGenerating] = useState(false)
  const [networkError, setNetworkError]           = useState(null)
  const [ioData, setIoData] = useState(null)
  const replaceRef = useRef(null)
  const xlsxRef   = useRef(null)

  useEffect(() => {
    get('/io-list/designer').then(setIoData).catch(() => {})
  }, [])

  // --- IO list usage per CPU ---
  const usedPerCpu = useMemo(() => {
    if (!ioData) return {}
    const result = {}
    for (const [path, assign] of Object.entries(ioData.assignments || {})) {
      const cpu = assign?.cpu
      if (!cpu) continue
      const dev = (ioData.devices || []).find(d => d.path === path)
      if (!dev) continue
      if (!result[cpu]) result[cpu] = { di: 0, do: 0, ai: 0, ao: 0 }
      for (const k of ['di', 'do', 'ai', 'ao']) result[cpu][k] += dev[k] || 0
    }
    return result
  }, [ioData])

  const unassignedIo = useMemo(() => {
    if (!ioData) return { di: 0, do: 0, ai: 0, ao: 0 }
    const acc = { di: 0, do: 0, ai: 0, ao: 0 }
    for (const dev of (ioData.devices || [])) {
      if (ioData.assignments?.[dev.path]?.cpu) continue
      for (const k of ['di', 'do', 'ai', 'ao']) acc[k] += dev[k] || 0
    }
    return acc
  }, [ioData])

  // --- AML capacity per CPU ---
  const amlCapPerCpu = useMemo(() => {
    const cap = {}
    for (const s of (amlData?.stations || [])) {
      const name = s.cpu?.name || s.name
      cap[name] = {
        di: s.totals?.di || 0, do: s.totals?.do || 0,
        ai: s.totals?.ai || 0, ao: s.totals?.ao || 0,
        model: s.cpu?.type_name || '',
      }
    }
    return cap
  }, [amlData])

  const allCpus = useMemo(
    () => [...new Set([...Object.keys(usedPerCpu), ...Object.keys(amlCapPerCpu)])],
    [usedPerCpu, amlCapPerCpu]
  )

  // Only show IO type columns that have at least one nonzero value anywhere
  const visibleTypes = useMemo(() =>
    ['di', 'do', 'ai', 'ao'].filter(k =>
      allCpus.some(c => (usedPerCpu[c]?.[k] || 0) > 0 || (amlCapPerCpu[c]?.[k] || 0) > 0) ||
      unassignedIo[k] > 0
    ),
    [allCpus, usedPerCpu, amlCapPerCpu, unassignedIo]
  )

  const hasUnassigned = useMemo(
    () => ['di', 'do', 'ai', 'ao'].some(k => unassignedIo[k] > 0),
    [unassignedIo]
  )

  const rowStatus = (cpu) => {
    const used = usedPerCpu[cpu]
    const cap  = amlCapPerCpu[cpu]
    if (!used) return 'aml-only'
    if (!cap)  return 'no-aml'
    if (['di', 'do', 'ai', 'ao'].some(k => (used[k] || 0) > (cap[k] || 0))) return 'over'
    return 'ok'
  }

  // --- Handlers ---
  const handleXlsx = async (file) => {
    if (!file) return
    setXlsxLoading(true); setXlsxError(null)
    try {
      const d = await upload('/upload/xlsx', file)
      setXlsxData(d)
    } catch (e) {
      setXlsxError('Failed to parse IO list: ' + e.message)
    } finally { setXlsxLoading(false) }
  }

  const handleReplace = async (file) => {
    if (!file) return
    setReplaceLoading(true); setReplaceError(null)
    try {
      const d = await upload('/upload/aml', file)
      onAmlData(d)
      setCheckResult(null)
    } catch (e) {
      setReplaceError('Failed to parse AML: ' + e.message)
    } finally { setReplaceLoading(false) }
  }

  const runCheck = async () => {
    setChecking(true)
    try {
      const result = await post('/aml-check', {})
      setCheckResult(result)
    } catch (e) {
      setReplaceError(e.message)
    } finally { setChecking(false) }
  }

  const generateNetwork = async () => {
    setNetworkGenerating(true); setNetworkError(null)
    try {
      await downloadFile('/docs/network', 'POST')
    } catch (e) {
      setNetworkError(e.message)
    } finally { setNetworkGenerating(false) }
  }

  // --- Table styles ---
  const thBase = {
    padding: '7px 10px',
    fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.07em',
    color: T.textMuted, whiteSpace: 'nowrap',
    borderBottom: `1px solid ${T.border}`,
    background: T.elevated,
  }
  const tdBase = {
    padding: '9px 10px',
    fontSize: 12, textAlign: 'right',
    fontFamily: "'JetBrains Mono', monospace",
    borderBottom: `1px solid ${T.borderSubtle}`,
  }
  const sepL = { borderLeft: `1px solid ${T.borderSubtle}` }

  const ComparisonTable = () => (
    <Card style={{ padding: 0, overflow: 'hidden' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={{ ...thBase, textAlign: 'left', paddingLeft: 16 }} rowSpan={2}>CPU</th>
            {visibleTypes.length > 0 && (
              <th colSpan={visibleTypes.length}
                  style={{ ...thBase, textAlign: 'center', borderBottom: 'none', color: T.textSecondary, ...sepL }}>
                IO List (used)
              </th>
            )}
            {visibleTypes.length > 0 && (
              <th colSpan={visibleTypes.length}
                  style={{ ...thBase, textAlign: 'center', borderBottom: 'none', color: T.textSecondary, ...sepL }}>
                AML (available)
              </th>
            )}
            <th style={{ ...thBase, textAlign: 'center', ...sepL }} rowSpan={2}>Status</th>
          </tr>
          <tr>
            {visibleTypes.map((k, i) => (
              <th key={`uh-${k}`} style={{ ...thBase, ...(i === 0 ? sepL : {}) }}>
                {k.toUpperCase()}
              </th>
            ))}
            {visibleTypes.map((k, i) => (
              <th key={`ah-${k}`} style={{ ...thBase, ...(i === 0 ? sepL : {}) }}>
                {k.toUpperCase()}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {allCpus.map(cpu => {
            const used   = usedPerCpu[cpu] || {}
            const cap    = amlCapPerCpu[cpu]
            const status = rowStatus(cpu)
            const isAmlOnly = status === 'aml-only'
            return (
              <tr key={cpu} style={isAmlOnly ? { opacity: 0.55 } : {}}>
                <td style={{ ...tdBase, textAlign: 'left', paddingLeft: 16,
                             fontFamily: 'inherit', fontWeight: 600, color: T.textPrimary }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Icon name="cpu" size={12} color={T.accent} />
                    {cpu}
                    {cap?.model && (
                      <span style={{ fontWeight: 400, fontSize: 11, color: T.textMuted }}>{cap.model}</span>
                    )}
                  </div>
                </td>
                {visibleTypes.map((k, i) => {
                  const val  = used[k] || 0
                  const over = cap && val > (cap[k] || 0)
                  return (
                    <td key={`u-${k}`} style={{
                      ...tdBase,
                      ...(i === 0 ? sepL : {}),
                      color: over ? T.red : isAmlOnly ? T.textMuted : T.textPrimary,
                      fontWeight: over ? 700 : 400,
                    }}>
                      {val}
                    </td>
                  )
                })}
                {visibleTypes.map((k, i) => (
                  <td key={`a-${k}`} style={{ ...tdBase, ...(i === 0 ? sepL : {}), color: T.textSecondary }}>
                    {cap ? (cap[k] || 0) : '—'}
                  </td>
                ))}
                <td style={{ ...tdBase, textAlign: 'center', ...sepL }}>
                  {status === 'over'     && <span style={{ color: T.red,      fontWeight: 700, fontSize: 11 }}>OVER</span>}
                  {status === 'no-aml'   && <span style={{ color: T.amber,    fontWeight: 600, fontSize: 11 }}>No AML</span>}
                  {status === 'ok'       && <span style={{ color: T.green,    fontWeight: 600, fontSize: 11 }}>OK</span>}
                  {status === 'aml-only' && <span style={{ color: T.textMuted, fontSize: 11 }}>—</span>}
                </td>
              </tr>
            )
          })}

          {hasUnassigned && (
            <tr style={{ background: T.amberDim }}>
              <td style={{ ...tdBase, textAlign: 'left', paddingLeft: 16,
                           fontFamily: 'inherit', fontStyle: 'italic',
                           color: T.amber, borderBottom: 'none' }}>
                (unassigned)
              </td>
              {visibleTypes.map((k, i) => (
                <td key={`u-${k}`} style={{ ...tdBase, ...(i === 0 ? sepL : {}), color: T.amber, borderBottom: 'none' }}>
                  {unassignedIo[k] > 0 ? unassignedIo[k] : '—'}
                </td>
              ))}
              {visibleTypes.map((k, i) => (
                <td key={`a-${k}`} style={{ ...tdBase, ...(i === 0 ? sepL : {}), color: T.textMuted, borderBottom: 'none' }}>
                  —
                </td>
              ))}
              <td style={{ ...tdBase, textAlign: 'center', ...sepL, borderBottom: 'none' }}>
                <span style={{ color: T.amber, fontWeight: 700 }}>⚠</span>
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </Card>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      <div style={{ flex: 1, overflowY: 'auto', padding: '28px 32px',
                    display: 'flex', flexDirection: 'column', gap: 20 }}>

        {/* Header */}
        <div>
          <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
            Hardware Check
          </div>
          <div style={{ fontSize: 13, color: T.textSecondary }}>
            IO list assignments vs AML module capacity — per CPU.
          </div>
        </div>

        {/* ── IO List section ── */}
        <input ref={xlsxRef} type="file" accept=".xlsx,.xls,.csv" style={{ display: 'none' }}
               onChange={e => { handleXlsx(e.target.files[0]); e.target.value = '' }} />

        {xlsxData ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 16px',
                        background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`,
                        borderRadius: 8 }}>
            <Icon name="check" size={15} color={T.green} />
            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                           color: T.textPrimary, flex: 1 }}>
              {xlsxData.filename}
            </span>
            <span style={{ fontSize: 11, color: T.textMuted }}>
              {xlsxData.total} signals · {xlsxData.devices} devices
            </span>
            <button
              onClick={() => xlsxRef.current?.click()}
              disabled={xlsxLoading}
              style={{ background: 'none', border: `1px solid ${T.border}`, borderRadius: 4,
                       padding: '3px 10px', fontSize: 11, color: T.textSecondary,
                       cursor: xlsxLoading ? 'wait' : 'pointer', fontFamily: 'inherit' }}>
              {xlsxLoading ? 'Uploading…' : 'Replace'}
            </button>
          </div>
        ) : plantLoaded ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 16px',
                        background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`,
                        borderRadius: 8 }}>
            <Icon name="check" size={15} color={T.green} />
            <span style={{ fontSize: 12, color: T.textPrimary, flex: 1 }}>
              IO data from plant.json
            </span>
            <button
              onClick={() => xlsxRef.current?.click()}
              disabled={xlsxLoading}
              style={{ background: 'none', border: `1px solid ${T.border}`, borderRadius: 4,
                       padding: '3px 10px', fontSize: 11, color: T.textSecondary,
                       cursor: xlsxLoading ? 'wait' : 'pointer', fontFamily: 'inherit' }}>
              {xlsxLoading ? 'Uploading…' : 'Override with xlsx'}
            </button>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: T.textPrimary }}>IO List</div>
            <div style={{ fontSize: 12, color: T.textSecondary }}>
              Excel or CSV IO list required for code generation.
            </div>
            <div
              onDragOver={e => { e.preventDefault(); setXlsxDragging(true) }}
              onDragLeave={() => setXlsxDragging(false)}
              onDrop={e => { e.preventDefault(); setXlsxDragging(false); handleXlsx(e.dataTransfer.files[0]) }}
              onClick={() => xlsxRef.current?.click()}
              style={{
                border: `2px dashed ${xlsxDragging ? T.accent : T.border}`, borderRadius: 10,
                padding: '32px 20px', display: 'flex', flexDirection: 'column',
                alignItems: 'center', gap: 12, cursor: xlsxLoading ? 'wait' : 'pointer',
                transition: 'all 0.2s', background: xlsxDragging ? T.accentDim : T.elevated,
              }}
            >
              {xlsxLoading
                ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
                    <Icon name="loader" size={24} color={T.accent} />
                  </div>
                : <Icon name="table" size={24} color={xlsxDragging ? T.accent : T.textMuted} />
              }
              <div style={{ textAlign: 'center' }}>
                <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4,
                              color: xlsxDragging ? T.accent : T.textPrimary }}>
                  {xlsxLoading ? 'Uploading…' : 'Drop .xlsx or .csv here'}
                </div>
                <div style={{ fontSize: 12, color: T.textSecondary }}>or click to browse</div>
              </div>
            </div>
            {xlsxError && (
              <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                            border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
                <Icon name="x" size={14} color={T.red} />
                <span style={{ fontSize: 12, color: T.red }}>{xlsxError}</span>
              </div>
            )}
          </div>
        )}

        <input ref={replaceRef} type="file" accept=".aml" style={{ display: 'none' }}
               onChange={e => { handleReplace(e.target.files[0]); e.target.value = '' }} />

        {amlData ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {/* AML file indicator */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 16px',
                          background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`,
                          borderRadius: 8 }}>
              <Icon name="check" size={15} color={T.green} />
              <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                             color: T.textPrimary, flex: 1 }}>
                {amlData.filename}
              </span>
              <button
                onClick={() => replaceRef.current?.click()}
                disabled={replaceLoading}
                style={{ background: 'none', border: `1px solid ${T.border}`, borderRadius: 4,
                         padding: '3px 10px', fontSize: 11, color: T.textSecondary,
                         cursor: replaceLoading ? 'wait' : 'pointer', fontFamily: 'inherit' }}>
                {replaceLoading ? 'Uploading…' : 'Replace AML'}
              </button>
            </div>

            {/* Per-CPU comparison table */}
            {(allCpus.length > 0 || hasUnassigned) ? (
              <ComparisonTable />
            ) : (
              <div style={{ padding: '12px 16px', background: T.elevated,
                            border: `1px solid ${T.border}`, borderRadius: 6,
                            fontSize: 12, color: T.textMuted, fontStyle: 'italic' }}>
                No CPU assignments yet — assign devices in the IO Designer first.
              </div>
            )}

            {replaceError && (
              <div style={{ padding: '8px 12px', background: T.redDim,
                            border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6,
                            fontSize: 12, color: T.red }}>
                {replaceError}
              </div>
            )}

            <Btn onClick={runCheck} disabled={checking}>
              {checking ? 'Checking…' : 'Run Hardware Check'}
            </Btn>

            {checkResult && <CheckResultPanel result={checkResult} />}
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontSize: 14, fontWeight: 600, color: T.textPrimary }}>Upload AML</div>
            <div style={{ fontSize: 13, color: T.textSecondary }}>
              Hardware config exported from TIA Portal. Required for IO count validation and code generation.
            </div>
            <div
              onDragOver={e => { e.preventDefault(); setAmlDragging(true) }}
              onDragLeave={() => setAmlDragging(false)}
              onDrop={e => { e.preventDefault(); setAmlDragging(false); handleReplace(e.dataTransfer.files[0]) }}
              onClick={() => replaceRef.current?.click()}
              style={{
                border: `2px dashed ${amlDragging ? T.accent : T.border}`, borderRadius: 10,
                padding: '40px 20px', display: 'flex', flexDirection: 'column',
                alignItems: 'center', gap: 12, cursor: replaceLoading ? 'wait' : 'pointer',
                transition: 'all 0.2s', background: amlDragging ? T.accentDim : T.elevated,
              }}
            >
              {replaceLoading
                ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
                    <Icon name="loader" size={24} color={T.accent} />
                  </div>
                : <Icon name="cpu" size={24} color={amlDragging ? T.accent : T.textMuted} />
              }
              <div style={{ textAlign: 'center' }}>
                <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4,
                              color: amlDragging ? T.accent : T.textPrimary }}>
                  {replaceLoading ? 'Uploading…' : 'Drop .aml here'}
                </div>
                <div style={{ fontSize: 12, color: T.textSecondary }}>or click to browse</div>
              </div>
            </div>
            {replaceError && (
              <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                            border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
                <Icon name="x" size={14} color={T.red} />
                <span style={{ fontSize: 12, color: T.red }}>{replaceError}</span>
              </div>
            )}
          </div>
        )}

        {/* Network architecture */}
        <div>
          <div style={{ fontSize: 14, fontWeight: 700, color: T.textPrimary, marginBottom: 12 }}>
            Network Architecture
          </div>
          <DocCard
            title="Network Architecture"
            description="PLC station list with IP addresses and IO totals, and area-based IO breakdown."
            icon="globe"
            format=".md"
            generating={networkGenerating}
            onGenerate={generateNetwork}
          />
          {networkError && (
            <div style={{ display: 'flex', gap: 8, padding: '8px 12px', marginTop: 6,
                          background: T.redDim, border: `1px solid rgba(220,38,38,0.25)`,
                          borderRadius: 6, alignItems: 'center' }}>
              <Icon name="x" size={13} color={T.red} />
              <span style={{ fontSize: 11, color: T.red }}>{networkError}</span>
            </div>
          )}
        </div>

      </div>

      {/* Navigation */}
      <div style={{ padding: '10px 20px', borderTop: `1px solid ${T.border}`, flexShrink: 0,
                    display: 'flex', justifyContent: 'space-between' }}>
        <Btn variant="ghost" onClick={() => onNavigate('documents')}>
          <Icon name="chevronLeft" size={13} color="currentColor" /> Back
        </Btn>
        <Btn onClick={() => onNavigate('config')}>
          Configure <Icon name="chevronRight" size={13} color="currentColor" />
        </Btn>
      </div>
    </div>
  )
}
