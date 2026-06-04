import { useState } from 'react'
import { useTheme } from '../theme'
import { downloadFile } from '../api/client'
import Icon from '../components/Icon'
import Btn from '../components/Btn'
import Card from '../components/Card'

function DocCard({ title, description, icon, onGenerate, generating, format, extra }) {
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
      {extra}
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

export default function ScreenDocuments({ onNavigate }) {
  const { T } = useTheme()
  const [errors, setErrors]     = useState({})
  const [busy, setBusy]         = useState({})
  const [language, setLanguage] = useState('EN')
  const [acFormat, setAcFormat] = useState('xlsx')
  const [specFormat, setSpecFormat] = useState('md')
  const [specLang, setSpecLang] = useState('it')

  const setDocState = (key, isbusy, err = null) => {
    setBusy(b => ({ ...b, [key]: isbusy }))
    setErrors(e => ({ ...e, [key]: err }))
  }

  const generate = async (key, path, method = 'POST') => {
    setDocState(key, true)
    try {
      await downloadFile(path, method)
      setDocState(key, false)
    } catch (e) {
      setDocState(key, false, e.message)
    }
  }

  const FormatToggle = ({ value, onChange, options }) => (
    <div style={{ display: 'flex', gap: 1, borderRadius: 6, overflow: 'hidden',
                  border: `1px solid ${T.border}` }}>
      {options.map(opt => (
        <button key={opt} onClick={() => onChange(opt)} style={{
          padding: '4px 10px', background: value === opt ? T.accent : T.elevated,
          color: value === opt ? '#fff' : T.textSecondary,
          border: 'none', cursor: 'pointer', fontSize: 11, fontWeight: 600,
        }}>{opt.toUpperCase()}</button>
      ))}
    </div>
  )

  const docs = [
    {
      key: 'spec',
      title: 'Software Specification',
      description: 'Project overview, IO summary by area, and instrument appendixes per device type (SS Valves, Filters, Nolvac, …).',
      icon: 'fileText',
      format: specFormat === 'pdf' ? '.pdf' : '.md',
      extra: (
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <FormatToggle value={specLang} onChange={setSpecLang} options={['it', 'en']} />
          <FormatToggle value={specFormat} onChange={setSpecFormat} options={['md', 'pdf']} />
        </div>
      ),
      onGenerate: () => generate('spec', `/docs/spec?format=${specFormat === 'pdf' ? 'pdf' : 'markdown'}&lang=${specLang}`),
    },
    {
      key: 'ac',
      title: 'Acceptance Certificate',
      description: 'Commissioning checklist — hardware, presetting, software, and performance blocks per component.',
      icon: 'check',
      format: acFormat === 'pdf' ? '.pdf' : '.xlsx',
      extra: (
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <div style={{ display: 'flex', gap: 1, borderRadius: 6, overflow: 'hidden',
                        border: `1px solid ${T.border}` }}>
            {['EN', 'IT'].map(lang => (
              <button key={lang} onClick={() => setLanguage(lang)} style={{
                padding: '4px 10px', background: language === lang ? T.accent : T.elevated,
                color: language === lang ? '#fff' : T.textSecondary,
                border: 'none', cursor: 'pointer', fontSize: 11, fontWeight: 600,
              }}>{lang}</button>
            ))}
          </div>
          <FormatToggle value={acFormat} onChange={setAcFormat} options={['xlsx', 'pdf']} />
        </div>
      ),
      onGenerate: () => generate('ac', `/docs/acceptance-cert?language=${language}&fmt=${acFormat}`),
    },
  ]

  return (
    <div style={{ padding: '40px 48px', display: 'flex', flexDirection: 'column',
                  gap: 24, height: '100%', boxSizing: 'border-box' }}>
      <div>
        <div style={{ fontSize: 18, fontWeight: 700, color: T.textPrimary, marginBottom: 4 }}>
          Document Generation
        </div>
        <div style={{ fontSize: 13, color: T.textSecondary }}>
          Generate project documents from the loaded plant model and library manifest.
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {docs.map(doc => (
          <div key={doc.key}>
            <DocCard {...doc} generating={!!busy[doc.key]} />
            {errors[doc.key] && (
              <div style={{ display: 'flex', gap: 8, padding: '8px 12px', marginTop: 6,
                            background: T.redDim, border: `1px solid rgba(220,38,38,0.25)`,
                            borderRadius: 6, alignItems: 'center' }}>
                <Icon name="x" size={13} color={T.red} />
                <span style={{ fontSize: 11, color: T.red }}>{errors[doc.key]}</span>
              </div>
            )}
          </div>
        ))}
      </div>

      <div style={{ marginTop: 'auto', display: 'flex', justifyContent: 'space-between' }}>
        <Btn variant="ghost" onClick={() => onNavigate('io-designer')}>
          <Icon name="chevronLeft" size={13} color="currentColor" /> Back
        </Btn>
        <Btn onClick={() => onNavigate('hw-check')}>
          HW Check <Icon name="chevronRight" size={13} color="currentColor" />
        </Btn>
      </div>
    </div>
  )
}
