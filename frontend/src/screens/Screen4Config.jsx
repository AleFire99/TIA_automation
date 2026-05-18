import { useState, useEffect } from 'react'
import { useTheme } from '../theme'
import { get, post, browseFolder } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Field from '../components/Field'
import Toggle from '../components/Toggle'
import Collapsible from '../components/Collapsible'

export default function Screen4Config({ onNavigate }) {
  const { T } = useTheme()
  const [cfg, setCfg] = useState({
    project_name: '', output_dir: '', dry_run: false,
    copy_lib_types: true, import_lib_blocks: false, plc_device: '',
  })
  const [saving, setSaving] = useState(false)
  const [saved, setSaved]   = useState(false)

  useEffect(() => {
    get('/config').then(setCfg).catch(() => {})
  }, [])

  const set = (key, val) => {
    setCfg(c => ({ ...c, [key]: val }))
    setSaved(false)
  }

  const handleRun = async () => {
    setSaving(true)
    try {
      await post('/config', cfg)
      onNavigate('run')
    } catch {}
    setSaving(false)
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      await post('/config', cfg)
      setSaved(true)
    } catch {}
    setSaving(false)
  }

  return (
    <div style={{ padding: '40px 48px', maxWidth: 780 }}>
      <div style={{ marginBottom: 32 }}>
        <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Pipeline Configuration
        </div>
        <div style={{ fontSize: 13, color: T.textSecondary }}>
          Set output paths and library settings before running.
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 32 }}>

        {/* Project output */}
        <Collapsible title="Project output" defaultOpen>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Field label="Project name" value={cfg.project_name}
                   onChange={v => set('project_name', v)} placeholder="my_project" />
            <Field label="TIA project folder" value={cfg.output_dir}
                   onChange={v => set('output_dir', v)} mono suffix="Browse…"
                   onBrowse={() => browseFolder('Select folder for new TIA project').then(p => p && set('output_dir', p))} />
            <div style={{ fontSize: 11, color: T.textMuted, marginTop: -8 }}>
              New TIA Portal V20 project <code style={{ fontFamily: "'JetBrains Mono',monospace" }}>
                {cfg.project_name || 'project_name'}</code> will be created here.
              Existing project with same name will be overwritten.
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 11, color: T.textSecondary, fontWeight: 600,
                              letterSpacing: '0.06em', textTransform: 'uppercase' }}>
                PLC device name
              </label>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px',
                            background: T.elevated, border: `1px solid ${T.border}`, borderRadius: 6 }}>
                {cfg.plc_device ? (
                  <>
                    <Icon name="check" size={13} color={T.green} />
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 12,
                                   color: T.textPrimary }}>
                      {cfg.plc_device}
                    </span>
                    <span style={{ fontSize: 11, color: T.textMuted, marginLeft: 4 }}>
                      — detected from AML
                    </span>
                  </>
                ) : (
                  <>
                    <Icon name="warning" size={13} color={T.amber} />
                    <span style={{ fontSize: 12, color: T.amber }}>
                      No AML loaded — PLC device name unknown
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>
        </Collapsible>

        {/* Advanced options */}
        <Collapsible title="Advanced options" defaultOpen={false}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <Toggle value={cfg.dry_run} onChange={v => set('dry_run', v)}
              label="Dry run — generate files only"
              hint="Skip TIA Portal entirely. Write source files to disk only." />
            <Toggle value={cfg.copy_lib_types} onChange={v => set('copy_lib_types', v)}
              label="Copy library types to project"
              hint="Copies UDT and FB definitions from the global library before instantiation." />
            <Toggle value={cfg.import_lib_blocks} onChange={v => set('import_lib_blocks', v)}
              label="Import library blocks as fallback"
              hint="Use generated SCL sources if a block is missing from the global library." />
          </div>
        </Collapsible>

        {/* Actions */}
        <div style={{ display: 'flex', gap: 12, paddingTop: 8,
                      borderTop: `1px solid ${T.border}`, alignItems: 'center' }}>
          <Btn variant="secondary" icon="chevronLeft" onClick={() => onNavigate('resolve')}>
            Back
          </Btn>
          <Btn variant="secondary" onClick={handleSave} disabled={saving}>
            {saved ? '✓ Saved' : 'Save'}
          </Btn>
          <Btn size="lg" icon="play" onClick={handleRun} disabled={saving}>
            Run pipeline
          </Btn>
          <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Icon name="zap" size={13} color={T.textMuted} />
            <span style={{ fontSize: 12, color: T.textMuted }}>
              {cfg.dry_run ? 'Dry run — no TIA Portal' : 'TIA Portal will be launched automatically'}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
