// Shapes returned by the Agri Mind API (backend/app/api/*.py).
export type Direction = "UP" | "DOWN" | "STABLE";
export type Range = "1M" | "1Y" | "10Y";

export interface Market {
  id: number;
  name: string;
  lat?: number | null;
  lon?: number | null;
  names: Record<string, string>;
  tier: number;
  district: string;
  state: string;
  sub_yards: number;
}
export interface PricePoint {
  date: string;
  modal: number | null;
  min: number | null;
  max: number | null;
  arrival_qtl: number | null;
  main_yard_reported: boolean;
  days: number;
}
export interface Prices {
  market: { id: number; name: string; names: Record<string, string> };
  commodity: string;
  range: Range;
  bucket: "day" | "week" | "month";
  is_synthetic: boolean;
  points: PricePoint[];
}
export interface Driver {
  key: string;
  impact_pct: number;
}
export interface ForecastItem {
  horizon_days: number;
  target_date: string;
  p10: number;
  p50: number;
  p90: number;
  direction: Direction;
  confidence: number;
  low_confidence: boolean;
  drivers: Driver[];
  model: string;
  summary?: string | null;
  prob_up?: number | null;
  prob_down?: number | null;
  trust?: Trust | null;
}
/** How far a price forecast can be trusted, from the weekly backtest of this market and horizon. */
export interface Trust {
  measured: boolean; big_move: boolean; served?: "model" | "no_change"; error_pct?: number | null;
  error_no_change_pct?: number | null; range_held_pct?: number | null; backtest_rows?: number; weak?: boolean;
}
export interface Forecast {
  issue_date: string;
  market_id: number;
  is_synthetic: boolean;
  disclaimer: string;
  price: ForecastItem[];
  arrival: ForecastItem[];
}
export interface Me {
  email?: string | null;
  id: string;
  role: string;
  language: string;
  display_name?: string | null;
  state?: string | null;
  district?: string | null;
  taluka?: string | null;
  village?: string | null;
  updates_opt_in?: boolean;
  profile_complete?: boolean;
  subscriptions: { commodity: string; market_id: number; market: string; names?: Record<string, string> }[];
}
export interface AlertItem {
  date: string;
  market_id: number;
  severity: "INFO" | "WARN" | "CRITICAL";
  text: string;
  kind: string;
  commodity?: string | null;   // null = about the mandi (weather), shown for every crop
}
export interface Prefs {
  daily_brief: boolean;
  brief_local_time: string;
  quiet_start: string | null;
  quiet_end: string | null;
  channels: string[];
}
export interface AdvisorOption {
  market_id: number;
  market: string;
  horizon_days: number;
  price_date?: string;        // horizon 0: date of the main yard's latest report
  p10: number;
  p50: number;
  p90: number;
  confidence: number | null;
  total_rs_p50: number;
}
export interface AdvisorResult {
  best: AdvisorOption;
  best_today: AdvisorOption | null;
  extra_vs_selling_today_rs: number | null;
  options: AdvisorOption[];
  is_synthetic: boolean;
  note: string;
}

export interface Commodity {
  code: string;
  name: string;
  names: Record<string, string>;
  category: string;
  storage_loss_pct_week: number;
  max_hold_days: number;
}
export interface PolicyStatus {
  type: "EXPORT_BAN" | "EXPORT_DUTY" | "MEP";
  from: string;
  to: string | null;
  value: number | null;
  unit: string | null;
}
export interface ImporterRule {
  iso3: string;
  type: string;
  from: string;
  to: string | null;
  value: number | null;
  description: string;
  source_url: string | null;
}
export interface ExportDestination {
  iso3: string;
  name: string;
  qty_t: number;
  value_usd: number;
  unit_value_usd_t: number | null;
  unit_value_rs_qtl?: number;
  share_value_pct: number;
  share_qty_pct: number;
  change_qty_pct: number | null;
  months_with_trade: number;
  last_month: string | null;
  rules: ImporterRule[];
}
export interface ExportDestinations {
  commodity: string;
  names: Record<string, string>;
  source: string;
  period: { from: string; to: string; months: number } | null;
  totals?: { qty_t: number; value_usd: number; n_countries: number };
  india_policy: PolicyStatus[];
  domestic_7d: { modal_rs_qtl: number; to: string; markets: number; is_synthetic: boolean } | null;
  fx?: { usd_inr: number; date: string } | null;
  destinations: ExportDestination[];
  is_sample?: boolean;
}
export interface ExportCountry {
  commodity: string;
  iso3: string;
  country: string;
  monthly: { month: string; qty_t: number; value_usd: number; unit_value_usd_t: number | null; share_pct: number | null }[];
  forecast: { month: string; p10_t: number; p50_t: number; p90_t: number; method: string }[];
  rules: ImporterRule[];
}

export interface SupplyEntry {
  geo: string; name: string; release: string; release_date: string;
  area_lakh_ha: number | null; production_lakh_t: number | null;
  prev_area_lakh_ha: number | null; prev_production_lakh_t: number | null;
  production_change_pct: number | null; area_change_pct: number | null;
}
export interface CropSupply {
  commodity: string; crop_year: string; prev_crop_year: string | null;
  national: SupplyEntry | null; states: SupplyEntry[];
  history: { crop_year: string; release: string; release_date: string; area_lakh_ha: number | null; production_lakh_t: number | null }[];
  sources: string[];
}

export interface WorldExporter {
  rank: number; code: number; name: string; iso3: string; tonnes: number; value_usd: number; usd_per_kg: number | null;
  share_pct: number | null; prev_tonnes: number | null; change_pct: number | null; buyers_count: number;
  top_buyers: { name: string; iso3: string; tonnes: number; share_pct: number | null }[];
}
export interface WorldExporters {
  year: number; prev_year: number; reporters: number; world_t: number; india_rank: number | null;
  exporters: WorldExporter[]; not_reported: string[]; complete: boolean; latest_complete: number;
  years: { year: number; reporters: number; complete: boolean }[]; source: string; note: string;
}
export interface DubaiBand { p10: number; p50: number; p90: number }
export interface DubaiEstimate {
  month: string; kind: "estimate" | "estimate_month_to_date" | "forecast"; months_after_published: number;
  lasalgaon_rs_qtl: number; elasticity: number; usd_t: DubaiBand; aed_kg: DubaiBand;
  typical_error_pct: number; naive_error_pct: number;
}
export interface DubaiOutlook {
  commodity: string; last_published_month: string; aed_per_usd: number;
  published: { month: string; qty_t: number; usd_t: number; aed_kg: number; lasalgaon_rs_qtl: number }[];
  estimates: DubaiEstimate[];
  volume_forecast: { month: string; p50_t: number }[];
  lasalgaon_forecast: { target_date: string; p50: number } | null;
}

export interface CompareRow {
  market_id: number; market: string; names: Record<string, string>; district: string | null; price_date: string;
  modal_rs_qtl: number; change_7d_pct: number | null; arrivals_7d_t: number | null; vs_median_pct: number;
  source: string; low_volume: boolean;
}
export interface MarketCompare { commodity: string; state: string; as_of: string; median_rs_qtl: number; fresh_days: number; markets: CompareRow[] }
export interface AccuracyRow {
  horizon: number; n: number; MAPE: number | null; MAPE_no_change: number | null; WAPE?: number | null; RMSE?: number | null;
  coverage_80: number | null; direction_acc: number | null; coverage_latest?: number | null;
}
export interface BigMoveRow { horizon: number; champion: string; n: number; share_pct: number; WAPE: number | null; WAPE_no_change: number | null; coverage_80: number | null; direction_acc: number | null }
export interface WeakMarket {
  market_id: number; market: string; n: number; WAPE: number; WAPE_no_change: number | null; coverage_80: number | null;
  served?: "model" | "no_change";
}
export interface AccuracyDetail { big_move_pct: number; big_moves: BigMoveRow[]; weak_horizon: number; weak_markets: WeakMarket[]; markets_measured: number }
/** Strict rule: a model is served only if it beats the best baseline by >= 2% with the 90% range above zero. */
export interface RuleResult {
  model_tested: string; served: "model" | "baseline"; gain_pct: number | null; gain_lo: number | null; gain_hi: number | null;
}
export interface Accuracy {
  commodity: string; as_of: string; days: number;
  live: { scored: number; by_horizon: AccuracyRow[]; by_market: (AccuracyRow & { market_id: number; market: string })[] };
  backtest: { updated: string; by_horizon: (AccuracyRow & { champion: string; rule?: RuleResult })[]; detail?: AccuracyDetail | null } | null;
}

export type RainCategory = "large_excess" | "excess" | "normal" | "deficient" | "large_deficient" | "no_rain" | "dry_season" | "no_normal";
export interface RainWindow { rain_mm: number; days_with_data?: number; days?: number; normal_mm: number | null; departure_pct: number | null; category: RainCategory; from?: string }
export interface DistrictWeather {
  district: string; points: string[]; observed_to: string;
  last_7_days: RainWindow; last_30_days: RainWindow; season: RainWindow; max_temp_30d_c: number | null;
  forecast: { days: number; rain_mm: number; rainy_days: number; heavy_rain_days: string[]; very_hot_days: string[]; max_temp_c: number | null };
}
export interface WeatherReport {
  state: string; observed_to: string; forecast_issued: string | null;
  thresholds: { very_hot_c: number; heavy_rain_mm: number; rainy_day_mm: number }; source: string; districts: DistrictWeather[];
}
export interface BalanceLine { key: "production" | "exports" | "losses" | "household" | "other"; lakh_t: number | null; status: "verified" | "partial" | "estimated" | "residual"; months?: number; note: string; source?: string }
export interface OnionBalance { unit: string; years: { crop_year: string; lines: BalanceLine[]; available_after_exports_losses: number; cover_ratio: number | null }[]; not_public: string[] }
export interface ColdStorage { year: number; since: number; india_lakh_t: number; india_history: { year: number; capacity_lakh_t: number }[]; states: { geo: string; name: string; capacity_lakh_t: number; change_pct: number | null }[]; note: string; source: string }

export interface CompetitorOrigin { iso3: string; name: string; tonnes: number; usd_per_kg: number | null; share_pct: number | null; prev_share_pct: number | null }
export interface CompetitorBuyer { iso3: string; name: string; total_t: number; origins: CompetitorOrigin[]; india_share_pct: number | null; india_prev_share_pct: number | null }
export interface Competitors {
  from: string; to: string; buyers: CompetitorBuyer[]; not_reporting: string[]; source: string;
  india_imports: { tonnes: number | null; months: number }; india_dehydrated_exports: { tonnes: number | null; usd: number | null; months: number };
}
export interface WorldOnion { year: number; world_t: number | null; top: { area: string; production_t: number; share_pct: number | null }[]; india_rank: number | null; source: string }
export interface Costs {
  usd_inr: { rate: number; date: string; change_30d_pct: number; aed_inr: number | null; source: string } | null;
  diesel: { city: string; rs_per_litre: number; as_of: string; earlier: { rs_per_litre: number; as_of: string } }[];
  freight_rs_per_tonne_km: { average: number; heavy_trailer: number; light_truck: number; study: string };
}

export interface EwayFlow { bills: number | null; value_rs_cr: number | null; value_change_pct?: number | null }
export interface EwayMonth { month: string; within?: EwayFlow; outgoing?: EwayFlow; incoming?: EwayFlow }
export interface Eway {
  state: string; name: string; months: EwayMonth[];
  latest: { month: string; within: EwayFlow; outgoing: EwayFlow; incoming: EwayFlow; net_out_rs_cr: number | null };
  outgoing_rank: number | null; states_ranked: number; source: string;
}

export interface NdviWindow { from: string; to: string; ndvi: number | null; clear_pct: number; normal: number | null }
export interface NdviDistrict {
  district: string; towns: string[];
  /** Each town's point (≈5 km around it) and its greenness in the latest clear window. */
  points?: { town: string; lat: number; lon: number; ndvi: number | null }[];
  latest: { from: string; to: string; ndvi: number; clear_pct: number; normal: number | null; normal_years: number; vs_normal_pct: number | null };
  series: NdviWindow[];
  water: WaterBlock | null;
}
export interface WaterWindow { from: string; to: string; water_pct: number; usual_pct: number | null; usual_years: number; extra_pp: number | null; flag: boolean }
export interface WaterBlock { latest: WaterWindow; flagged: WaterWindow[]; series: WaterWindow[] }
export interface Satellite { state: string; districts: NdviDistrict[]; min_clear_pct: number; flood_pp?: number; note: string; source: string }

export interface BufferFig { value: number | null; unit: string | null; as_of: string; status: string; agency?: string; description: string; source_url?: string; confidence: "high" | "medium" | "low" }
export interface BufferSeason {
  season: string; target: BufferFig | null; procured: BufferFig | null; procurement_price: BufferFig[];
  release_start: BufferFig | null; released: BufferFig[]; retail_price: BufferFig[]; transport: BufferFig[];
  loss: BufferFig | null; left_estimate: BufferFig | null;
  account?: BufferMonth[]; movements?: BufferMove[];
}
/** Government stock account (account G): reported procurement - releases - losses, Agri Mind calculation. */
export interface BufferMonth {
  month: string; procured: number; released: number; lost: number; balance: number; last_report: string | null;
  release_started: boolean; release_reported: boolean;
}
export interface BufferMove {
  kind: "RAIL_RAKE" | "RAIL_SEASON" | "ROAD_SEASON"; date: string; origin: string | null; destination: string | null;
  quantity_t: number | null; rakes: number | null; wagons: number | null; status: "arrived" | "dispatched" | "planned" | "cumulative";
  description: string; source_url: string; confidence: "high" | "medium" | "low";
}
export interface GovBuffer { commodity: string; seasons: BufferSeason[]; note: string; source: string; account_note?: string }
export interface OnionStorageRow {
  geo: string; storage_type: string; measure: "capacity" | "capacity_added" | "capacity_planned" | "quantity_stored";
  quantity_t: number; units: number | null; period: string; as_of: string; status: string; description: string;
  source_url: string; confidence: "high" | "medium" | "low";
}
export interface OnionStorage { commodity: string; rows: OnionStorageRow[]; note: string }

export interface DistrictStatRow { taluka: string | null; season: string; crop_year: string; measure: "area_final" | "area_planted" | "area_normal" | "production" | "yield"; value: number; unit: string; stage: string; as_of: string | null; source_url: string; note: string | null; confidence: "high" | "medium" | "low" }
export interface DistrictStats { state: string; districts: { district: string; rows: DistrictStatRow[] }[]; note: string }

/** /v1/bestmarket/<crop>: today's price for every market with a recent report; forecasts for day 7, 14, 28 where they exist. */
export interface BestMarketDay { p10: number; p50: number; p90: number; model: string; from_horizons: number[] }
export interface BestMarketRow {
  id: number; name: string; names: Record<string, string>; district: string; state: string; state_name: string;
  lat: number; lon: number; today: { price: number; date: string }; arrivals_t_per_day: number | null; is_synthetic: boolean;
  /** Each onion type's price on its latest day this week (onion only). */
  today_by_type?: Partial<Record<"red" | "white" | "small" | "organic" | "unstated", { price: number; date: string }>>;
  forecast?: Record<string, BestMarketDay>;
}
export interface BestMarketSnapshot {
  commodity: string; as_of: string; forecast_issue: string | null; days: number[]; markets: BestMarketRow[];
  median_price: number; left_out_outliers: string[];
  costs: { freight_rs_per_tonne_km: { light_truck: number; average: number; heavy_trailer: number }; freight_source: string;
    road_factor: number; storage_loss_pct_week: number; max_hold_days: number };
  notes: Record<string, string>;
}

export type OnionType = "red" | "white" | "small" | "organic" | "unstated";

/** /v1/markets/{id}/varieties: price by type and variety at one market (main yard), latest day in 30 days each. */
export interface Varieties {
  market: { id: number; name: string; names: Record<string, string> };
  commodity: string;
  days: number;
  grouped: boolean;
  types: { type: OnionType; date: string; modal: number; min: number | null; max: number | null; rows: number }[];
  varieties: { variety: string; grade: string; type: OnionType | null; note: string; date: string; min: number | null;
               modal: number; max: number | null; arrival_qtl: number | null; source: string; is_synthetic: boolean }[];
  is_synthetic: boolean;
}

/** /v1/geo/districts/{state}: district outlines as SVG paths (DataMeet, Census 2011, CC BY 2.5 India). */
export interface DistrictMap {
  state: string; width: number; height: number;
  projection: { minx: number; maxy: number; k: number; scale: number };
  districts: { name: string; census_name: string; d: string; label: [number, number] }[];
  source: string;
}

/** /v1/hscodes: an 8-digit Indian tariff item (ITC-HS) of chapter 07 or 08. */
export interface HsCode {
  code: string; hs6: string; heading: string; chapter: string; description: string;
  hs6_description: string; heading_description: string; keywords: string[]; unit: string; tracked_crop: string | null;
}
export interface HsCodes { items: HsCode[]; chapters: Record<string, string>; sources: { name: string; url: string }[]; note: string }
