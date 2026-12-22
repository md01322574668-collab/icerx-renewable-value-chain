import { useState } from 'react'
import { getEmber } from './ember'
import { type Mode, Panel, SourceList, download } from './shared'
import { getLocale } from './i18n'
type Evidence = {
  source_id: string
  region: string
  year: number | null
  metric: string
  value: string
  unit: string
  scope: string
  sources: { sha256?: string; provider?: string; dataset_id?: string }[]
}
type Result = { report: string; evidence: Evidence[]; stages: { role: string; status: string }[] }
const L = (en: string, zh: string) => (getLocale() === 'zh' ? zh : en)
export function ResearchView({ mode }: { mode: Mode }) {
  const [question, setQuestion] = useState('Compare China, US, and Germany solar generation 2020-2025'),
    [result, setResult] = useState<Result | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [analytics, setAnalytics] = useState<unknown>(null)
  async function aggregate() {
    setError('')
    try {
      const response = await fetch('/api/v2/analytics/summary', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ regions: ['CN', 'US', 'DE'], from_year: 2020, to_year: 2025 }),
      })
      if (!response.ok) throw new Error('Optional analytics integration unavailable (' + response.status + ')')
      setAnalytics(await response.json())
    } catch (e) {
      setError(String(e))
    }
  }
  async function run() {
    setBusy(true)
    setError('')
    setResult(null)
    try {
      if (mode === 'offline') {
        const snapshot = await getEmber(),
          evidence: Evidence[] = []
        for (const region of ['CN', 'US', 'DE'])
          for (const row of snapshot.regions[region].observations.filter((r) => r.year >= 2020 && r.year <= 2025)) {
            if (row.solar.generation_twh !== null)
              evidence.push({
                source_id: 'E' + (evidence.length + 1),
                region,
                year: row.year,
                metric: 'solar.generation_twh',
                value: String(row.solar.generation_twh),
                unit: 'TWh',
                scope: 'all-sectors',
                sources: [{ ...snapshot.source, sha256: snapshot.source.sha256 ?? undefined }],
              })
          }
        setResult({
          report: L(
            'Frozen preset: solar electricity generation in CN, US, DE during 2020–2025. Same Ember all-sector edition.',
            '冻结预设：中国、美国、德国 2020–2025 年光伏发电量，采用同一 Ember 全行业版本。',
          ),
          evidence,
          stages: [
            { role: 'preset', status: 'complete' },
            { role: 'evidence', status: 'complete' },
          ],
        })
      } else {
        const response = await fetch('/api/v2/research', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, mode: 'deterministic' }),
        })
        if (!response.ok) throw new Error('Research request failed (' + response.status + ')')
        setResult(await response.json())
      }
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">05 / {L('Evidence research', '证据研究')}</span>
          <h1>{L('Source-grounded research desk', '来源可追溯研究工作台')}</h1>
          <p>
            {L(
              'Research questions are resolved against bounded reference evidence; offline mode uses a fixed demonstration.',
              '研究问题基于有界参考证据；离线模式提供固定示例。',
            )}
          </p>
        </div>
      </div>
      <Panel title={L('Research query', '研究问题')}>
        <textarea
          aria-label={L('Research question', '研究问题')}
          rows={3}
          value={question}
          disabled={mode === 'offline'}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={2000}
        />
        <button className="primary" onClick={run} disabled={busy}>
          {mode === 'offline' ? L('Run frozen example', '运行冻结示例') : L('Run research', '运行研究')}
        </button>
        {error && <p role="alert">{error}</p>}
      </Panel>
      {mode === 'connected' && (
        <Panel title={L('Reported-year DuckDB summary', 'DuckDB 已报告年份汇总')}>
          <button onClick={aggregate}>{L('Aggregate comparable 2020–2025 references', '汇总同口径 2020–2025 数据')}</button>
          {analytics ? (
            <button onClick={() => download('icerx-analytics.json', JSON.stringify(analytics, null, 2), 'application/json')}>
              {L('Download summary with coverage', '下载含覆盖率的汇总')}
            </button>
          ) : null}
        </Panel>
      )}
      {result && (
        <Panel title={L('Evidence and workflow', '证据与流程')}>
          <div className="sample-row">
            {result.stages.map((s) => (
              <span className="chip" key={s.role}>
                {s.role}: {s.status}
              </span>
            ))}
          </div>
          <p style={{ whiteSpace: 'pre-wrap' }}>{result.report}</p>
          <div style={{ overflow: 'auto', maxHeight: 340 }}>
            <table>
              <thead>
                <tr>
                  {['ID', 'Region', 'Year', 'Metric', 'Value', 'Unit', 'SHA-256'].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.evidence.map((e) => (
                  <tr key={e.source_id}>
                    <td>{e.source_id}</td>
                    <td>{e.region}</td>
                    <td>{e.year}</td>
                    <td>{e.metric}</td>
                    <td>{e.value}</td>
                    <td>{e.unit}</td>
                    <td>
                      <code>{e.sources[0]?.sha256?.slice(0, 12)}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceList sources={result.evidence[0]?.sources ?? []} />
          <button onClick={() => download('icerx-research.json', JSON.stringify(result, null, 2), 'application/json')}>
            {L('Download evidence JSON', '下载证据 JSON')}
          </button>
        </Panel>
      )}
    </>
  )
}
