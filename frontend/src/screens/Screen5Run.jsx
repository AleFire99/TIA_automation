import { useState, useRef, useEffect } from 'react'
import { useTheme } from '../theme'
import { streamPipeline } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'
import StatusPill from '../components/StatusPill'
import StepIcon from '../components/StepIcon'

const STEPS = [
  { key: 'parse',    label: 'Parse IO list'         },
  { key: 'resolve',  label: 'Resolve devices'        },
  { key: 'generate', label: 'Generate source files'  },
  { key: 'create',   label: 'Create TIA project'     },
  { key: 'tags',     label: 'Import tag tables'      },
  { key: 'libcopy',  label: 'Copy library types'          },
  { key: 'prodiag',  label: 'Create 3 - Alarms folder'  },
  { key: 'blocks',   label: 'Import blocks'              },
  { key: 'move',     label: 'Reorganise block folders'  },
  { key: 'compile',  label: 'Compile PLC software'      },
]

export default function Screen5Run({ onNavigate }) {
  const { T } = useTheme()
  const [phase,       setPhase]       = useState('idle')   // idle | running | done | error
  const [stepStatus,  setStepStatus]  = useState({})
  const [elapsed,     setElapsed]     = useState({})
  const [logLines,    setLogLines]    = useState([])
  const [result,      setResult]      = useState(null)
  const [logExpanded, setLogExpanded] = useState(true)
  const [errExpanded, setErrExpanded] = useState(false)
  const logRef     = useRef(null)
  const cleanupRef = useRef(null)

  useEffect(() => () => cleanupRef.current?.(), [])

  const appendLog = (text) =>
    setLogLines(l => [...l, text])

  const handleStart = () => {
    setPhase('running')
    setStepStatus({})
    setElapsed({})
    setLogLines([])
    setResult(null)

    cleanupRef.current = streamPipeline((ev) => {
      switch (ev.type) {
        case 'started':
          appendLog('Pipeline started')
          break
        case 'step_start':
          setStepStatus(p => ({ ...p, [ev.key]: 'running' }))
          break
        case 'step_done':
          setStepStatus(p => ({ ...p, [ev.key]: 'done' }))
          setElapsed(p => ({ ...p, [ev.key]: ev.elapsed || '' }))
          break
        case 'step_error':
          setStepStatus(p => ({ ...p, [ev.key]: 'error' }))
          setElapsed(p => ({ ...p, [ev.key]: ev.elapsed || '' }))
          break
        case 'step_warning':
          setStepStatus(p => ({ ...p, [ev.key]: 'warning' }))
          setElapsed(p => ({ ...p, [ev.key]: ev.elapsed || '' }))
          break
        case 'log':
          if (ev.text || ev.message) appendLog(ev.text || ev.message)
          break
        case 'done':
          setPhase('done')
          setResult(ev.results || {})
          break
        case 'error':
          setPhase('error')
          appendLog(`ERROR: ${ev.message}`)
          break
        default:
          break
      }
    })
  }

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [logLines])

  const overallStatus = phase === 'done'
    ? (result?.error ? 'Error' : 'OK')
    : phase === 'error' ? 'Error'
    : phase === 'running' ? 'Running'
    : 'Draft'

  return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column',
                  gap: 24, height: '100%', boxSizing: 'border-box', overflow: 'auto' }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
            Pipeline Execution
          </div>
          <div style={{ fontSize: 13, color: T.textSecondary }}>
            {phase === 'idle'    && 'Ready to run. Review configuration before starting.'}
            {phase === 'running' && 'Pipeline running — do not close TIA Portal.'}
            {phase === 'done'    && (result?.error ? 'Pipeline completed with errors.' : 'Pipeline completed successfully.')}
            {phase === 'error'   && 'Pipeline stopped due to a fatal error.'}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {phase !== 'idle' && <StatusPill status={overallStatus} />}
          {(phase === 'done' || phase === 'error') && (
            <Btn variant="secondary" icon="plus" onClick={() => onNavigate('import')}>
              New project
            </Btn>
          )}
          {phase === 'idle' && (
            <Btn icon="play" size="lg" onClick={handleStart}>
              Start pipeline
            </Btn>
          )}
          {phase === 'running' && (
            <Btn variant="secondary" icon="x" onClick={() => {
              cleanupRef.current?.()
              setPhase('error')
              appendLog('Pipeline cancelled by user')
            }}>
              Cancel
            </Btn>
          )}
        </div>
      </div>

      {/* Steps */}
      <Card>
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          {STEPS.map((step, i) => {
            const status = stepStatus[step.key] || 'pending'
            const el = elapsed[step.key]
            const isLast = i === STEPS.length - 1
            return (
              <div key={step.key} style={{
                display: 'flex', alignItems: 'center', gap: 14,
                padding: '12px 20px',
                borderBottom: isLast ? 'none' : `1px solid ${T.borderSubtle}`,
              }}>
                <StepIcon status={status} />
                <div style={{ flex: 1 }}>
                  <div style={{
                    fontSize: 13, fontWeight: status === 'running' ? 600 : 400,
                    color: status === 'pending' ? T.textMuted
                         : status === 'running' ? T.textPrimary
                         : T.textPrimary,
                  }}>
                    {step.label}
                  </div>
                </div>
                {el && (
                  <span style={{
                    fontFamily: "'JetBrains Mono', monospace",
                    fontSize: 11, color: T.textMuted,
                  }}>
                    {el}
                  </span>
                )}
                {status === 'done'    && <Icon name="check"   size={14} color={T.green} />}
                {status === 'error'   && <Icon name="x"       size={14} color={T.red} />}
                {status === 'warning' && <Icon name="warning" size={14} color={T.amber} />}
              </div>
            )
          })}
        </div>
      </Card>

      {/* Log panel */}
      <Card style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column', minHeight: 160 }}>
        <div
          onClick={() => setLogExpanded(v => !v)}
          style={{
            padding: '10px 16px', display: 'flex', alignItems: 'center', gap: 8,
            cursor: 'pointer', borderBottom: logExpanded ? `1px solid ${T.border}` : 'none',
            userSelect: 'none',
          }}
        >
          <Icon name="terminal" size={13} color={T.textSecondary} />
          <span style={{ fontSize: 12, fontWeight: 600, color: T.textSecondary, flex: 1 }}>
            Log output
          </span>
          <span style={{ fontSize: 11, color: T.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
            {logLines.length} lines
          </span>
          <Icon name={logExpanded ? 'chevronUp' : 'chevronDown'} size={13} color={T.textMuted} />
        </div>
        {logExpanded && (
          <div
            ref={logRef}
            style={{
              flex: 1, overflowY: 'auto', padding: '12px 16px',
              fontFamily: "'JetBrains Mono', monospace", fontSize: 11,
              lineHeight: 1.7, color: T.textSecondary,
              background: T.base, minHeight: 0,
            }}
          >
            {logLines.length === 0
              ? <span style={{ color: T.textMuted }}>No log output yet.</span>
              : logLines.map((l, i) => {
                  const isErr = l.startsWith('ERROR')
                  const isWarn = l.startsWith('WARN')
                  return (
                    <div key={i} style={{
                      color: isErr ? T.red : isWarn ? T.amber : T.textSecondary,
                    }}>
                      {l}
                    </div>
                  )
                })
            }
          </div>
        )}
      </Card>

      {/* Results summary */}
      {(phase === 'done' || phase === 'error') && result && (
        <Card>
          <div style={{ padding: '16px 20px', display: 'flex', gap: 32, flexWrap: 'wrap',
                        alignItems: 'center' }}>
            <div>
              <div style={{ fontSize: 11, color: T.textMuted, marginBottom: 2,
                            textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                Signals
              </div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 20,
                            fontWeight: 700, color: T.textPrimary }}>
                {result.signals ?? '—'}
              </div>
            </div>
            <div>
              <div style={{ fontSize: 11, color: T.textMuted, marginBottom: 2,
                            textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                Devices
              </div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 20,
                            fontWeight: 700, color: T.textPrimary }}>
                {result.devices ?? '—'}
              </div>
            </div>
            <div style={{ marginLeft: 'auto' }}>
              {result.error ? (
                <div>
                  <div
                    onClick={() => setErrExpanded(v => !v)}
                    style={{ display: 'flex', alignItems: 'center', gap: 6,
                             cursor: 'pointer', color: T.red, fontSize: 13, fontWeight: 600 }}
                  >
                    <Icon name="x" size={14} color={T.red} />
                    Compilation errors
                    <Icon name={errExpanded ? 'chevronUp' : 'chevronDown'} size={13} color={T.red} />
                  </div>
                  {errExpanded && (
                    <div style={{ marginTop: 8, padding: '8px 12px',
                                  background: T.redDim, borderRadius: 6,
                                  fontFamily: "'JetBrains Mono', monospace",
                                  fontSize: 11, color: T.red, maxWidth: 480 }}>
                      {result.error}
                    </div>
                  )}
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', gap: 6,
                               color: T.green, fontSize: 13, fontWeight: 600 }}>
                  <Icon name="check" size={14} color={T.green} />
                  All steps completed successfully
                </div>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
