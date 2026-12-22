import { useLocale } from '../i18n'
import { type Scenario, numeric } from '../model'
import { fmt, Metric, Panel, Legend } from '../shared'
export function ScenarioResults({ result, warnings }: { result: Scenario; warnings: string[] }) {
  const { t } = useLocale()
  const x = result,
    clean = numeric(x.clean_target_twh),
    demand = numeric(x.demand_twh)
  const solar = numeric(x.solar_capacity_gw),
    wind = numeric(x.wind_capacity_gw),
    mw = solar + wind
  return (
    <>
      <div className="metrics two">
        <Metric title={t('Annual load')} value={fmt(demand, 3)} unit="TWh" detail={t('Continuous assumed demand')} accent="teal" />
        <Metric
          title={t('Gross clean generation')}
          value={fmt(x.gross_generation_twh, 3)}
          unit="TWh"
          detail={t('Including assumed losses')}
          accent="green"
        />
        <Metric
          title={t('Wind + solar capacity')}
          value={fmt(mw, 3)}
          unit="GW"
          detail={`Solar ${fmt(solar, 3)} · Wind ${fmt(wind, 3)}`}
          accent="teal"
        />
        <Metric
          title={t('Battery energy')}
          value={fmt(x.bess_energy_gwh, 3)}
          unit="GWh"
          detail={`Power ${fmt(x.bess_power_gw, 3)} GW`}
          accent="amber"
        />
      </div>
      <Panel title={t('Annual energy balance')} kicker={t('Energy is conserved across assumptions')}>
        <div className="energy-row">
          <div>
            <span>{t('Annual clean target')}</span>
            <b>
              {fmt(clean, 3)} {t('TWh')}
            </b>
          </div>
          <div className="track">
            <span style={{ width: (demand > 0 ? (100 * clean) / demand : 0) + '%', background: '#2e9b77' }} />
          </div>
          <p>
            {fmt(demand > 0 ? (100 * clean) / demand : 0, 1)}
            {t('% of demand · remaining grid supply')}
            {fmt(x.grid_residual_twh, 3)} {t('TWh')}
          </p>
        </div>
        <div className="energy-row">
          <div>
            <span>{t('Gross clean generation split')}</span>
            <b>
              {fmt(x.gross_generation_twh, 3)} {t('TWh')}
            </b>
          </div>
          <div className="track split">
            <span
              title={t('Direct clean')}
              style={{
                width: (100 * numeric(x.direct_clean_twh)) / Math.max(numeric(x.gross_generation_twh), 0.000001) + '%',
                background: '#8cbea0',
              }}
            />
            <span
              title={t('Delivered via storage')}
              style={{
                width: (100 * numeric(x.bess_delivered_twh)) / Math.max(numeric(x.gross_generation_twh), 0.000001) + '%',
                background: '#155b72',
              }}
            />
            <span
              title={t('Storage loss')}
              style={{
                width: (100 * numeric(x.storage_losses_twh)) / Math.max(numeric(x.gross_generation_twh), 0.000001) + '%',
                background: '#d3a64f',
              }}
            />
            <span
              title={t('Curtailment')}
              style={{
                width: (100 * numeric(x.curtailment_twh)) / Math.max(numeric(x.gross_generation_twh), 0.000001) + '%',
                background: '#bbc5c2',
              }}
            />
          </div>
          <Legend
            items={[
              { label: `Direct ${fmt(x.direct_clean_twh, 3)} TWh`, color: '#8cbea0' },
              { label: `Via battery ${fmt(x.bess_delivered_twh, 3)} TWh`, color: '#155b72' },
              { label: `Loss ${fmt(x.storage_losses_twh, 3)} TWh`, color: '#d3a64f' },
              { label: `Curtail ${fmt(x.curtailment_twh, 3)} TWh`, color: '#bbc5c2' },
            ]}
          />
        </div>
        <div className="equation">
          {t('Demand [TWh] = Load [MW] × Hours ÷ 1,000,000')}
          <br />
          {t('Capacity [GW] = Generation [TWh] × 1,000 ÷ (Hours × Capacity factor)')}
        </div>
        <p className="caption">
          {t(
            'Annual energy matching does not establish hourly dispatch feasibility, reliability or a buildable site. Storage is sized by a specified power and duration assumption.',
          )}
        </p>
      </Panel>
      <Panel title={t('Economics & emissions')} kicker={t('Assumption-dependent outputs')}>
        <div className="optional-metrics">
          <div>
            <span>{t('CAPEX range')}</span>
            <b>
              {x.capex_low_usd === null || x.capex_high_usd === null
                ? t('Not estimated')
                : fmt(numeric(x.capex_low_usd) / 1e6) + '–' + fmt(numeric(x.capex_high_usd) / 1e6) + ' M USD'}
            </b>
          </div>
          <div>
            <span>{t('LCOE range')}</span>
            <b>
              {x.lcoe_low_usd_per_mwh === null || x.lcoe_high_usd_per_mwh === null
                ? t('Not estimated')
                : fmt(x.lcoe_low_usd_per_mwh) + '–' + fmt(x.lcoe_high_usd_per_mwh) + ' USD/MWh'}
            </b>
          </div>
          <div>
            <span>{t('Avoided CO₂')}</span>
            <b>{x.emissions_avoided_mtco2 === null ? t('Not estimated') : fmt(x.emissions_avoided_mtco2, 3) + ' Mt'}</b>
          </div>
        </div>
        <p className="caption">
          {t(
            'Outputs require explicit operator assumptions. No observed or generic fallback values are assigned. LCOE excludes omitted costs; avoided CO₂ depends on both user-supplied intensity assumptions.',
          )}
        </p>
      </Panel>
      {warnings.length > 0 && <div className="notice">{warnings.join(' · ')}</div>}
    </>
  )
}
