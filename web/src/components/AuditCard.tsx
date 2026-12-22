import { useLocale } from '../i18n'
import { type AuditResult, type Source } from '../model'
import { fmt, copyText, download, Panel } from '../shared'
export function AuditCard({
  result,
  sources,
  status,
  setStatus,
  setErr,
}: {
  result: AuditResult | null
  sources: Source[]
  status: string
  setStatus: (s: string) => void
  setErr: (s: string) => void
}) {
  const { t } = useLocale()
  const saveGraphic = (format: 'svg' | 'png') => {
    if (!result) return
    // Only text from computed results enters the XML. User-provided markup is escaped.
    const esc = (x: unknown) =>
      String(x ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
    const serverSvg = (result as AuditResult & { svg?: string }).svg
    const svg =
      serverSvg ??
      `<svg xmlns="http://www.w3.org/2000/svg" width="840" height="320"><rect width="840" height="320" rx="18" fill="#f4f8f7"/><g font-family="sans-serif" fill="#234e50"><text x="28" y="48" font-size="20">ICERX / CLAIM AUDIT</text><text x="28" y="96" font-size="24">${esc(result.verdict)}</text><text x="28" y="140" font-size="16">${esc(result.actual?.metric ?? '')}</text><text x="28" y="175" font-size="18">${esc(result.actual?.value)} ${esc(result.actual?.unit)}</text><text x="28" y="220" font-size="15">${esc(result.actual?.region)} · ${esc(result.actual?.year)} · ${esc(result.actual?.scope)}</text><text x="28" y="270" font-size="14">SHA-256: ${esc(sources.map((s) => s.sha256?.slice(0, 12)).join(' / '))}</text></g></svg>`
    if (format === 'svg') {
      download('icerx-claim-audit.svg', svg, 'image/svg+xml')
      return
    }
    const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' })),
      picture = new Image()
    picture.onload = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = picture.naturalWidth * 2
        canvas.height = picture.naturalHeight * 2
        canvas.getContext('2d')?.drawImage(picture, 0, 0, canvas.width, canvas.height)
        canvas.toBlob((blob) => {
          if (!blob) return
          const u = URL.createObjectURL(blob)
          const link = document.createElement('a')
          link.href = u
          link.download = 'icerx-claim-audit.png'
          link.click()
          setTimeout(() => URL.revokeObjectURL(u), 1000)
        }, 'image/png')
      } finally {
        URL.revokeObjectURL(url)
      }
    }
    picture.onerror = () => {
      URL.revokeObjectURL(url)
      setErr('Image export failed')
    }
    picture.src = url
  }
  const save = () => {
    if (!result) return
    download('icerx-audit-card.md', card(), 'text/markdown')
  }
  const card = () =>
    result
      ? result.markdown +
        '\n\n' +
        sources.map((s) => `- ${s.dataset_id}: ${s.source_url} · SHA-256: ${s.sha256} · Retrieved UTC: ${s.retrieved_utc}`).join('\n')
      : ''
  return (
    <Panel title={t('Provenance audit card')} kicker={t('Deterministic result')}>
      <div className={'audit-card ' + (result ? result.verdict.toLowerCase() : 'waiting')}>
        {result ? (
          <>
            <div className="verdict" role="status">
              {t(result.verdict.replaceAll('_', ' '))}
            </div>
            <p>{result.reason}</p>
            {result.actual && (
              <div className="actual">
                <small>
                  {t('Verified reference ·')}
                  {result.actual.year}
                </small>
                <b>
                  {fmt(result.actual.value, 6)} <span>{result.actual.unit}</span>
                </b>
                <span>
                  {result.actual.region} · {result.actual.scope}
                </span>
              </div>
            )}
            {result.comparison && (
              <dl className="audit-comparison">
                <div>
                  <dt>{t('Normalized claim')}</dt>
                  <dd>{fmt(result.comparison.normalized_value, 6)}</dd>
                </div>
                <div>
                  <dt>{t('Absolute difference')}</dt>
                  <dd>{fmt(result.comparison.absolute_difference, 6)}</dd>
                </div>
                <div>
                  <dt>{t('Numeric tolerance')}</dt>
                  <dd>{fmt(result.comparison.tolerance, 6)}</dd>
                </div>
              </dl>
            )}
            <div className="actions">
              <button
                className="secondary"
                onClick={async () => {
                  try {
                    await copyText(card())
                    setStatus('Audit card copied.')
                  } catch (e) {
                    setStatus((e as Error).message)
                  }
                }}
              >
                {t('Copy card')}
              </button>
              <button className="secondary" onClick={save}>
                {t('Download .md')}
              </button>
              <button className="secondary" onClick={() => saveGraphic('svg')}>
                SVG
              </button>
              <button className="secondary" onClick={() => saveGraphic('png')}>
                PNG 2×
              </button>
            </div>
            <p role="status" className="caption">
              {status}
            </p>
          </>
        ) : (
          <>
            <div className="audit-empty-icon">✓</div>
            <strong>{t('Ready for an evidence check')}</strong>
            <p>{t('Choose a sample or enter an exact claim. Results will identify dimensional errors, scope mismatches and unsupported values.')}</p>
          </>
        )}
      </div>
    </Panel>
  )
}
