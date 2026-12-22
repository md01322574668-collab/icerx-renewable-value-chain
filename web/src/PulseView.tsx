import { useLocale } from './i18n'
import React, { useState } from 'react'
import { type Mode } from './shared'
import { EiaPulse } from './EiaPulse'
import { EmberPulse } from './EmberPulse'
export { useEmber, EmberAttribution } from './EmberPulse'
export function DatasetToggle({ global, setGlobal, mode: _mode }: { global: boolean; setGlobal: (v: boolean) => void; mode: Mode }) {
  const { t } = useLocale()
  return (
    <div className="dataset-toggle">
      <div>
        <span className="eyebrow">{t('Reference dataset')}</span>
        <strong>{t(global ? 'Ember · all sectors' : 'EIA · utility-scale')}</strong>
      </div>
      <div className="segmented">
        <button className={!global ? 'selected' : ''} onClick={() => setGlobal(false)}>
          {t('U.S. EIA')}
        </button>
        <button className={global ? 'selected' : ''} onClick={() => setGlobal(true)} title={t('Open the attributed 23-area Ember reference')}>
          {t('Global Ember')}
        </button>
      </div>
    </div>
  )
}
export function Pulse({ mode }: { mode: Mode }) {
  const [global, setGlobal] = useState(false)
  return (
    <>
      <DatasetToggle global={global} setGlobal={setGlobal} mode={mode} />
      {global ? <EmberPulse mode={mode} /> : <EiaPulse mode={mode} />}
    </>
  )
}
