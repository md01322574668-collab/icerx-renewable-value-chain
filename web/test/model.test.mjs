import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {referenceData,compareRows,combined,simulate,defaults,hoursInYear,auditClaim,validatedRows,dispatchInputs} from '../.test-build/model.js'
const ref=JSON.parse(await readFile(new URL('../../src/renewable_assets/eia-reference.json',import.meta.url),'utf8'))
const env=referenceData(ref),rows=env.data.observations
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,`${a} vs ${b}`)
test('actual reference rows preserved with independent scope and hash',()=>{
 assert.equal(rows.length,20);assert.equal(env.scope,'utility-scale');assert.equal(env.sources[0].sha256,ref.generation_input.sha256)
 const row=rows.at(-1);assert.equal(row.year,2025);near(combined(row).capacity,312.382);near(combined(row).generation,760.061993);near(combined(row).share,17.159086)
})
test('comparison maintains units and exact-year availability',()=>{
 const v=compareRows(rows,2024,2025)
 near(v.wind.net_summer_capacity_change_gw,6.935);near(v.wind_and_solar_share_change_pp,1.568571)
 assert.throws(()=>compareRows(rows,1999,2025));assert.throws(()=>compareRows(rows,2025,2020))
})
test('annual scenario conservation and leap year',()=>{
 const x=simulate(defaults);near(x.demand_twh,4.38);near(x.clean_target_twh,3.504);near(x.bess_energy_gwh,1.6)
 near(x.gross_generation_twh,x.direct_clean_twh+x.bess_delivered_twh+x.curtailment_twh+x.storage_losses_twh)
 near(x.grid_residual_twh+x.clean_target_twh,x.demand_twh);assert.equal(hoursInYear(2028),8784)
 near(simulate({...defaults,year:2028}).demand_twh,4.392)
 assert.throws(()=>simulate({...defaults,roundtrip_efficiency_pct:0}));assert.throws(()=>simulate({...defaults,bess_hours:0}))
 assert.equal(simulate({...defaults,target_clean_pct:0,bess_hours:0}).gross_generation_twh,0)
})
test('explicit optional cost pairs, intensity and financing inputs',()=>{
 const x=simulate({...defaults,solar_capex_low_usd_per_kw:600,solar_capex_high_usd_per_kw:800,wind_capex_low_usd_per_kw:1000,wind_capex_high_usd_per_kw:1500,bess_capex_low_usd_per_kwh:200,bess_capex_high_usd_per_kwh:300,asset_lifetime_years:20,discount_rate_pct:5,annual_fixed_opex_usd:1000000,variable_opex_usd_per_mwh:5,displaced_grid_emissions_kgco2_per_mwh:400,renewable_emissions_kgco2_per_mwh:40})
 assert.ok(x.capex_low_usd>0);assert.ok(x.capex_high_usd>x.capex_low_usd);assert.ok(x.lcoe_low_usd_per_mwh>0);assert.ok(x.emissions_avoided_mtco2>0)
 assert.equal(simulate(defaults).capex_low_usd,null);assert.throws(()=>simulate({...defaults,solar_capex_low_usd_per_kw:20}))
})
const claim={region:'US',year:2025,metric:'solar.generation_twh',value:'295.67',unit:'TWh',scope:'utility scale'}
test('offline structured claim audit dimensions, scope and exact year',()=>{
 assert.equal(auditClaim(rows,claim).verdict,'VERIFIED')
 assert.equal(auditClaim(rows,{...claim,unit:'GW'}).verdict,'MISLEADING_UNIT')
 assert.equal(auditClaim(rows,{...claim,unit:'GWh',value:'295670'}).verdict,'VERIFIED')
 assert.equal(auditClaim(rows,{...claim,scope:''}).verdict,'PARTIALLY_TRUE')
 assert.equal(auditClaim(rows,{...claim,scope:'all sectors'}).verdict,'UNVERIFIABLE')
 assert.equal(auditClaim(rows,{...claim,value:'2000'}).verdict,'CONTRADICTED')
 assert.equal(auditClaim(rows,{...claim,value:'2000',scope:''}).verdict,'UNVERIFIABLE')
 assert.equal(auditClaim(rows,{...claim,year:2026}).verdict,'UNVERIFIABLE')
 assert.equal(auditClaim(rows,{...claim,value:'<script>boom</script>'}).verdict,'UNVERIFIABLE')
})
test('reject malformed observations before visualization',()=>{
 const bad=structuredClone(rows);bad[0].solar.generation_twh=-1;assert.throws(()=>validatedRows(bad));
 assert.throws(()=>validatedRows([...rows,rows[0]]));assert.throws(()=>validatedRows([]))
})

test('dispatch inputs use the completed annual scenario, not fixed fixture capacities',()=>{
 const a={...defaults,load_mw:750,bess_hours:6}; const x=simulate(a);const g=dispatchInputs(a,x);
 assert.equal(g.load_mw,750);near(g.solar_capacity_mw,x.solar_capacity_gw*1000);near(g.wind_capacity_mw,x.wind_capacity_gw*1000);near(g.battery_power_mw,x.bess_power_gw*1000);near(g.battery_energy_mwh,x.bess_energy_gwh*1000);assert.notEqual(g.solar_capacity_mw,120)
})
