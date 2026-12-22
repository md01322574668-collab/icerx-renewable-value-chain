import type { Numeric, Source } from './model'
export type EmberTechnology = {
  generation_twh: Numeric | null
  generation_share_pct: Numeric | null
  capacity_gw: Numeric | null
  net_summer_capacity_gw: null
}
export type EmberRow = {
  year: number
  total_generation_twh: Numeric | null
  wind_and_solar_generation_share_pct: Numeric | null
  solar: EmberTechnology
  wind: EmberTechnology
  total_emissions_mtco2e: Numeric | null
  emissions_intensity_gco2e_per_kwh: Numeric | null
  electricity_demand_twh: Numeric | null
}
export type EmberArea = { area: string; observations: EmberRow[] }
export type EmberReference = {
  source: Source & { attribution: string; license_url: string; note: string }
  regions: Record<string, EmberArea>
  transformation: string
}
export async function getEmber(): Promise<EmberReference> {
  return (await import('../../src/icerx_renewable/assets/ember-reference.json')).default as unknown as EmberReference
}
export const sum = (a: Numeric | null, b: Numeric | null) => (a === null || b === null ? null : Number(a) + Number(b))
export const difference = (a: Numeric | null, b: Numeric | null) => (a === null || b === null ? null : Number(b) - Number(a))
export function rowMetrics(r: EmberRow | undefined) {
  if (!r) return { capacity: null, generation: null, share: null }
  return {
    capacity: sum(r.wind.capacity_gw, r.solar.capacity_gw),
    generation: sum(r.wind.generation_twh, r.solar.generation_twh),
    share: r.wind_and_solar_generation_share_pct,
  }
}
