import { useLocale } from '../i18n'
import { type AuditClaim, type AuditResult, auditMetrics } from '../model'
import { type Mode, Panel } from '../shared'
export function ClaimForm({
  mode,
  entry,
  setEntry,
  setResult,
  claim,
  update,
  metric,
  raw,
  setRaw,
  chooseSample,
  run,
  busy,
}: {
  mode: Mode
  entry: 'structured' | 'text'
  setEntry: (v: 'structured' | 'text') => void
  setResult: (v: AuditResult | null) => void
  claim: AuditClaim
  update: (key: keyof AuditClaim, value: string | number) => void
  metric: (typeof auditMetrics)[number]
  raw: string
  setRaw: (v: string) => void
  chooseSample: (v: 'unit' | 'match' | 'scope') => void
  run: () => void
  busy: boolean
}) {
  const { t } = useLocale()
  return (
    <Panel title={t('Enter one claim')} kicker={mode === 'offline' ? 'Structured offline check · no inference' : 'Connected audit'}>
      {mode === 'connected' && (
        <div className="segmented">
          <button
            className={entry === 'structured' ? 'selected' : ''}
            onClick={() => {
              setEntry('structured')
              setResult(null)
            }}
          >
            {t('Structured')}
          </button>
          <button
            className={entry === 'text' ? 'selected' : ''}
            onClick={() => {
              setEntry('text')
              setResult(null)
            }}
          >
            {t('Text (bounded)')}
          </button>
        </div>
      )}
      {entry === 'structured' ? (
        <>
          <div className="form-grid audit-form">
            <label>
              {t('Region')}
              <select value={claim.region} onChange={(e) => update('region', e.target.value)}>
                <option value="US">{t('United States')}</option>
                <option value="AU">{t('Australia · Ember')}</option>
                <option value="BR">{t('Brazil · Ember')}</option>
                <option value="CA">{t('Canada · Ember')}</option>
                <option value="CN">{t('China · Ember')}</option>
                <option value="DE">{t('Germany · Ember')}</option>
                <option value="ES">{t('Spain · Ember')}</option>
                <option value="FR">{t('France · Ember')}</option>
                <option value="GB">{t('United Kingdom · Ember')}</option>
                <option value="GLOBAL">{t('World · Ember')}</option>
                <option value="ID">{t('Indonesia · Ember')}</option>
                <option value="IN">{t('India · Ember')}</option>
                <option value="IR">{t('Iran · Ember')}</option>
                <option value="IT">{t('Italy · Ember')}</option>
                <option value="JP">{t('Japan · Ember')}</option>
                <option value="KR">{t('South Korea · Ember')}</option>
                <option value="MX">{t('Mexico · Ember')}</option>
                <option value="PL">{t('Poland · Ember')}</option>
                <option value="RU">{t('Russia · Ember')}</option>
                <option value="SA">{t('Saudi Arabia · Ember')}</option>
                <option value="TR">{t('Türkiye · Ember')}</option>
                <option value="TW">{t('Taiwan · Ember')}</option>
                <option value="VN">{t('Vietnam · Ember')}</option>
              </select>
            </label>
            <label>
              {t('Observation year')}
              <input type="number" min="1900" max="2100" value={claim.year} onChange={(e) => update('year', Number(e.target.value))} />
            </label>
            <label className="full">
              {t('Metric')}
              <select value={claim.metric} onChange={(e) => update('metric', e.target.value)}>
                {auditMetrics.map((m) => (
                  <option key={m[0]} value={m[0]}>
                    {t(m[1])}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t('Claim value')}
              <input value={claim.value} onChange={(e) => update('value', e.target.value)} inputMode="decimal" />
            </label>
            <label>
              {t('Claim unit')}
              <select value={claim.unit} onChange={(e) => update('unit', e.target.value)}>
                {['GW', 'MW', 'TW', 'TWh', 'GWh', 'MWh', '%'].map((u) => (
                  <option key={u}>{u}</option>
                ))}
              </select>
            </label>
            <label className="full">
              {t('Statistical scope')}
              <select value={claim.scope} onChange={(e) => update('scope', e.target.value)}>
                <option value="utility scale">{t('Utility-scale')}</option>
                <option value="">{t('Not stated')}</option>
                <option value="all sectors">{t('All sectors / includes rooftop')}</option>
              </select>
            </label>
          </div>
          <div className="sample-row">
            <button onClick={() => chooseSample('unit')}>{t('Example · unit error')}</button>
            <button onClick={() => chooseSample('match')}>{t('Example · verified')}</button>
            <button onClick={() => chooseSample('scope')}>{t('Example · scope missing')}</button>
          </div>
          <p className="caption">
            {t('Expected physical unit:')}
            <b>{metric[2]}</b>
            {t(
              '. Compatible magnitude units are normalized; capacity and energy are different dimensions. U.S. uses EIA utility-scale scope; other covered areas use Ember all-sector scope and published capacity.',
            )}
          </p>
        </>
      ) : (
        <>
          <label>
            {t('Claim text')}
            <textarea
              maxLength={1500}
              value={raw}
              onChange={(e) => {
                setRaw(e.target.value)
                setResult(null)
              }}
              placeholder={t('Enter one explicit statement with year, region, metric, value, unit and scope…')}
              rows={6}
            />
          </label>
          <p className="caption">
            {t(
              'Only bounded, explicit statements can be checked. Unsupported or ambiguous claims remain unverifiable; no model inference is implied.',
            )}
          </p>
        </>
      )}
      <button className="primary" onClick={run} disabled={busy}>
        {busy ? t('Checking evidence…') : t('Audit claim')} <span>→</span>
      </button>
    </Panel>
  )
}
