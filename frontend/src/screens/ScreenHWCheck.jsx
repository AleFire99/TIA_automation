import { useState, useRef } from 'react'
import { useTheme } from '../theme'
import { upload, post } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'

function UploadZone({ label, hint, accept, icon, onFile, loading, error, done, doneLabel, onReplace, replaceLabel }) {
  const { T } = useTheme()
  const ref = useRef(null)
  const [dragging, setDragging] = useState(false)

  if (done) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 16px',
                    background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`, borderRadius: 8 }}>
        <Icon name="check" size={15} color={T.green} />
        <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12, color: T.textPrimary, flex: 1 }}>
          {doneLabel}
        </span>
        <button onClick={() => ref.current?.click()} disabled={loading}
          style={{ background: 'none', border: `1px solid ${T.border}`, borderRadius: 4,
                   padding: '3px 10px', fontSize: 11, color: T.textSecondary,
                   cursor: loading ? 'wait' : 'pointer', fontFamily: 'inherit' }}>
          {loading ? 'Uploading…' : replaceLabel || 'Replace'}
        </button>
        <input ref={ref} type="file" accept={accept} style={{ display: 'none' }}
               onChange={e => { onFile(e.target.files[0]); e.target.value = '' }} />
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {label && <div style={{ fontSize: 13, fontWeight: 600, color: T.textPrimary }}>{label}</div>}
      {hint  && <div style={{ fontSize: 12, color: T.textSecondary }}>{hint}</div>}
      <input ref={ref} type="file" accept={accept} style={{ display: 'none' }}
             onChange={e => { onFile(e.target.files[0]); e.target.value = '' }} />
      <div
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); onFile(e.dataTransfer.files[0]) }}
        onClick={() => ref.current?.click()}
        style={{
          border: `2px dashed ${dragging ? T.accent : T.border}`, borderRadius: 10,
          padding: '36px 20px', display: 'flex', flexDirection: 'column',
          alignItems: 'center', gap: 12, cursor: loading ? 'wait' : 'pointer',
          background: dragging ? T.accentDim : T.elevated, transition: 'all 0.2s',
        }}
      >
        {loading
          ? <div style={{ animation: 'spin 1s linear infinite', display: 'flex' }}>
              <Icon name="loader" size={24} color={T.accent} />
            </div>
          : <Icon name={icon} size={24} color={dragging ? T.accent : T.textMuted} />
        }
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4,
                        color: dragging ? T.accent : T.textPrimary }}>
            {loading ? 'Uploading…' : `Drop ${accept} here`}
          </div>
          <div style={{ fontSize: 12, color: T.textSecondary }}>or click to browse</div>
        </div>
      </div>
      {error && (
        <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                      border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
          <Icon name="x" size={14} color={T.red} />
          <span style={{ fontSize: 12, color: T.red }}>{error}</span>
        </div>
      )}
    </div>
  )
}

export default function ScreenHWCheck({ onNavigate, amlData, onAmlData, plantLoaded }) {
  const { T } = useTheme()

  const [xlsxData,    setXlsxData]    = useState(null)
  const [xlsxLoading, setXlsxLoading] = useState(false)
  const [xlsxError,   setXlsxError]   = useState(null)

  const [amlLoading, setAmlLoading] = useState(false)
  const [amlError,   setAmlError]   = useState(null)

  const [checkResult, setCheckResult] = useState(null)
  const [checking,    setChecking]    = useState(false)
  const [checkError,  setCheckError]  = useState(null)
  const [infoOpen,    setInfoOpen]    = useState(false)

  const handleXlsx = async (file) => {
    if (!file) return
    setXlsxLoading(true); setXlsxError(null)
    try {
      const d = await upload('/upload/xlsx', file)
      setXlsxData(d)
    } catch (e) {
      setXlsxError('Parse failed: ' + e.message)
    } finally { setXlsxLoading(false) }
  }

  const handleAml = async (file) => {
    if (!file) return
    setAmlLoading(true); setAmlError(null); setCheckResult(null)
    try {
      const d = await upload('/upload/aml', file)
      onAmlData(d)
    } catch (e) {
      setAmlError('Parse failed: ' + e.message)
    } finally { setAmlLoading(false) }
  }

  const runCheck = async () => {
    setChecking(true); setCheckError(null)
    try {
      const r = await post('/aml-check', {})
      setCheckResult(r)
      setInfoOpen(false)
    } catch (e) {
      setCheckError(e.message)
    } finally { setChecking(false) }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      <div style={{ flex: 1, overflowY: 'auto', padding: '28px 32px',
                    display: 'flex', flexDirection: 'column', gap: 28 }}>

        <div>
          <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
            Hardware
          </div>
          <div style={{ fontSize: 13, color: T.textSecondary }}>
            Upload hardware config (AML) and IO list for code generation.
          </div>
        </div>

        {/* AML upload */}
        <UploadZone
          label="Hardware config (.aml)"
          hint="Exported from TIA Portal — required for project creation and address assignment."
          accept=".aml"
          icon="cpu"
          onFile={handleAml}
          loading={amlLoading}
          error={amlError}
          done={!!amlData}
          doneLabel={amlData?.filename}
          replaceLabel="Replace AML"
        />

        {amlData && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: T.textMuted,
                          textTransform: 'uppercase', letterSpacing: '0.07em' }}>
              Detected hardware
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {(amlData.stations || []).map((s, i) => {
                const name  = s.cpu?.name  || s.name  || '—'
                const model = s.cpu?.type_name || ''
                const t     = s.totals || {}
                return (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 10,
                                        padding: '7px 12px', background: T.elevated,
                                        border: `1px solid ${T.border}`, borderRadius: 6 }}>
                    <Icon name="cpu" size={13} color={T.accent} />
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                                   color: T.textPrimary, fontWeight: 600 }}>{name}</span>
                    {model && <span style={{ fontSize: 11, color: T.textMuted }}>{model}</span>}
                    <span style={{ marginLeft: 'auto', fontSize: 11,
                                   color: T.textMuted, fontFamily: "'JetBrains Mono',monospace" }}>
                      DI:{t.di||0} DO:{t.do||0} AI:{t.ai||0} AO:{t.ao||0}
                    </span>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {/* Hardware validation check */}
        {amlData && (plantLoaded || xlsxData) && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Btn onClick={runCheck} disabled={checking}>
                {checking
                  ? <><div style={{ animation: 'spin 1s linear infinite', display: 'inline-flex' }}>
                        <Icon name="loader" size={13} color="currentColor" />
                      </div> Checking…</>
                  : <><Icon name="cpu" size={13} color="currentColor" /> Run Hardware Check</>
                }
              </Btn>
              {checkResult && (
                <span style={{ fontSize: 12, color: checkResult.ok ? T.green : T.red, fontWeight: 600 }}>
                  {checkResult.ok ? 'OK' : `${checkResult.error_count} error${checkResult.error_count !== 1 ? 's' : ''}`}
                  {checkResult.warning_count > 0 && ` · ${checkResult.warning_count} warning${checkResult.warning_count !== 1 ? 's' : ''}`}
                </span>
              )}
            </div>

            {checkError && (
              <div style={{ display: 'flex', gap: 8, padding: '10px 14px', background: T.redDim,
                            border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6, alignItems: 'center' }}>
                <Icon name="x" size={14} color={T.red} />
                <span style={{ fontSize: 12, color: T.red }}>{checkError}</span>
              </div>
            )}

            {checkResult && checkResult.errors.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, padding: '10px 14px',
                            background: T.redDim, border: `1px solid rgba(220,38,38,0.25)`, borderRadius: 6 }}>
                {checkResult.errors.map((e, i) => (
                  <div key={i} style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                    <Icon name="x" size={13} color={T.red} style={{ flexShrink: 0, marginTop: 1 }} />
                    <span style={{ fontSize: 12, color: T.red, fontFamily: "'JetBrains Mono',monospace" }}>{e}</span>
                  </div>
                ))}
              </div>
            )}

            {checkResult && checkResult.warnings.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, padding: '10px 14px',
                            background: 'rgba(245,158,11,0.08)', border: `1px solid rgba(245,158,11,0.25)`, borderRadius: 6 }}>
                {checkResult.warnings.map((w, i) => (
                  <div key={i} style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                    <Icon name="alertTriangle" size={13} color={T.yellow} style={{ flexShrink: 0, marginTop: 1 }} />
                    <span style={{ fontSize: 12, color: T.yellow, fontFamily: "'JetBrains Mono',monospace" }}>{w}</span>
                  </div>
                ))}
              </div>
            )}

            {checkResult && checkResult.info.length > 0 && (
              <div style={{ border: `1px solid ${T.border}`, borderRadius: 6, overflow: 'hidden' }}>
                <button onClick={() => setInfoOpen(o => !o)}
                  style={{ width: '100%', background: T.elevated, border: 'none', cursor: 'pointer',
                            padding: '8px 14px', display: 'flex', alignItems: 'center', gap: 8,
                            fontSize: 12, color: T.textSecondary, fontFamily: 'inherit' }}>
                  <Icon name={infoOpen ? 'chevronDown' : 'chevronRight'} size={12} color={T.textMuted} />
                  Details ({checkResult.info.length} lines)
                </button>
                {infoOpen && (
                  <div style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: 2,
                                background: T.base, maxHeight: 240, overflowY: 'auto' }}>
                    {checkResult.info.map((line, i) => (
                      <span key={i} style={{ fontSize: 11, color: T.textSecondary,
                                             fontFamily: "'JetBrains Mono',monospace" }}>{line}</span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* IO list upload (xlsx/csv — legacy path or override) */}
        {!plantLoaded && (
          <UploadZone
            label="IO list (.xlsx / .csv)"
            hint="Required if plant.json is not loaded. Legacy path for code generation."
            accept=".xlsx,.xls,.csv"
            icon="table"
            onFile={handleXlsx}
            loading={xlsxLoading}
            error={xlsxError}
            done={!!xlsxData}
            doneLabel={`${xlsxData?.filename} — ${xlsxData?.total} signals · ${xlsxData?.devices} devices`}
          />
        )}

        {plantLoaded && !xlsxData && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 16px',
                        background: T.greenDim, border: `1px solid rgba(22,163,74,0.25)`, borderRadius: 8 }}>
            <Icon name="check" size={14} color={T.green} />
            <span style={{ fontSize: 12, color: T.textPrimary }}>IO data from plant.json</span>
          </div>
        )}

      </div>

      <div style={{ padding: '10px 20px', borderTop: `1px solid ${T.border}`, flexShrink: 0,
                    display: 'flex', justifyContent: 'space-between' }}>
        <Btn variant="ghost" onClick={() => onNavigate('review')}>
          <Icon name="chevronLeft" size={13} color="currentColor" /> Back
        </Btn>
        <Btn onClick={() => onNavigate('config')} disabled={!amlData}>
          Configure <Icon name="chevronRight" size={13} color="currentColor" />
        </Btn>
      </div>
    </div>
  )
}
