import React, { useState } from 'react'
import { type Mode, type View, views, Icon, supportedConnected } from './shared'
import { Pulse } from './PulseView'
import { Compare } from './CompareView'
import { Sandbox } from './SandboxView'
import { Audit } from './AuditorView'
import { ResearchView } from './ResearchView'
import { LocaleProvider, useLocale } from './i18n'
export function App() {
  return (
    <LocaleProvider>
      <Workbench />
    </LocaleProvider>
  )
}
function Workbench() {
  const [view, setView] = useState<View>('pulse'),
    [mode, setMode] = useState<Mode>('offline')
  const { locale, t, setLocale } = useLocale()
  const lang = locale === 'zh'
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M5 16 10 5l4 7 5-7-4 14-5-7z" fill="currentColor" />
            </svg>
          </span>
          <div>
            <b>
              ICERX<span>.</span>
            </b>
            <small>{t('RENEWABLE / OS')}</small>
          </div>
        </div>
        <div className="sidebar-label">{t('WORKSPACE')}</div>
        <nav aria-label={t('Research views')}>
          {views.map((v) => (
            <button
              key={v.id}
              className={'nav-button ' + (view === v.id ? 'active' : '')}
              aria-current={view === v.id ? 'page' : undefined}
              onClick={() => setView(v.id)}
            >
              <Icon kind={v.id} />
              <span>
                <strong>{t(v.title)}</strong>
                <small>{t(v.desc)}</small>
              </span>
              <small className="nav-no">{v.no}</small>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="live-dot" />
          <div>
            <b>{t('Evidence-first')}</b>
            <p>{t('Observed data ≠ assumed scenarios')}</p>
          </div>
        </div>
        <div className="version">{t('RESEARCH TERMINAL · V4.1')}</div>
      </aside>
      <main>
        <header className="header">
          <div className="breadcrumb">
            {t('Research workbench')}
            <span>/</span> <b>{t(views.find((v) => v.id === view)!.title)}</b>
          </div>
          <div className="toolbar">
            <span className="mode-label">
              <span className="live-dot" />
              {mode === 'offline' ? t('Frozen reference') : t('Connected API')}
            </span>
            <div className="segmented" aria-label={t('Data execution mode')}>
              <button className={mode === 'offline' ? 'selected' : ''} onClick={() => setMode('offline')}>
                {t('Offline')}
              </button>
              <button
                disabled={!supportedConnected}
                title={t(supportedConnected ? 'Use the local API explicitly' : 'Connected API is available in self-hosted /workbench/ only')}
                className={mode === 'connected' ? 'selected' : ''}
                onClick={() => setMode('connected')}
              >
                {t('Connected')}
              </button>
            </div>
            <button className="lang" onClick={() => setLocale(lang ? 'en' : 'zh')} aria-expanded={lang}>
              {lang ? 'EN' : '中文'}
            </button>
          </div>
        </header>
        <div className="content">
          {view === 'pulse' ? (
            <Pulse mode={mode} />
          ) : view === 'compare' ? (
            <Compare mode={mode} />
          ) : view === 'sandbox' ? (
            <Sandbox mode={mode} />
          ) : view === 'audit' ? (
            <Audit mode={mode} />
          ) : (
            <ResearchView mode={mode} />
          )}
          <footer>
            <span>{t('ICERX Renewable Value Chain OS · Independent research workbench')}</span>
            <span>{t('Observations / assumptions / provenance')}</span>
          </footer>
        </div>
      </main>
    </div>
  )
}
