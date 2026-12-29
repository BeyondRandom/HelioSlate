export type Freshness = "live" | "stale" | "offline" | "unknown";

export interface Measurement {
  value: number | null;
  unit: string;
  source: string;
  measured_at: string | null;
  freshness: Freshness;
  confidence: "measured" | "documented" | "derived" | "fixture" | "unknown";
}

export interface Device {
  id: string;
  kind: string;
  model: string | null;
  serial_masked: string | null;
  power_w: number | null;
  energy_kwh: number | null;
  voltage_v: number | null;
  frequency_hz: number | null;
  temperature_c: number | null;
  measured_at: string | null;
  freshness: Freshness;
  relative_performance: number | null;
  state: string;
}

export interface Snapshot {
  generated_at: string;
  flow: {
    solar_w: Measurement;
    home_w: Measurement;
    grid_import_w: Measurement;
    grid_export_w: Measurement;
    self_consumed_w: Measurement;
    balance_error_w: number | null;
  };
  energy: {
    solar_kwh: number | null;
    home_kwh: number | null;
    imported_kwh: number | null;
    exported_kwh: number | null;
  };
  gateway: {
    model: string;
    firmware: string | null;
    hardware_revision: string | null;
    address: string;
    fingerprint_suffix: string | null;
    authenticated: boolean;
  };
  connection: {
    state: string;
    message: string;
    last_success_at: string | null;
    latency_ms: number | null;
    mode: string;
    needs_setup: boolean;
  };
  meters: Device[];
  inverters: Device[];
  storage: {
    detected: boolean;
    power_w: number | null;
    energy_kwh: number | null;
    state_of_charge_percent: number | null;
    backup_minutes: number | null;
    state: string | null;
  };
  warnings: string[];
  raw_unknown_paths: string[];
}

export interface SetupStatus {
  node_mode: "host" | "client";
  server_name: string;
  remote_server_url: string | null;
  host: string;
  certificate_trusted: boolean;
  credential_stored: boolean;
  mode: "fixture" | "live";
  history_enabled: boolean;
  poll_seconds: number;
}

export interface NodeStatus {
  mode: "host" | "client";
  access_context: "local" | "remote";
  server_id: string;
  server_name: string;
  lan_port: number;
  lan_urls: string[];
  remote_server_url: string | null;
  certificate_fingerprint: string | null;
  paired_clients: Array<{
    id: string;
    name: string;
    created_at: string;
    expires_at: string | null;
    last_used_at: string | null;
  }>;
}

export interface PanelHistory {
  generated_at: string;
  start: string;
  end: string;
  devices: Array<{
    id: string;
    model: string | null;
    serial_masked: string | null;
    last_seen_at: string;
    relative_yield: number | null;
    observed_wh: number;
    median_wh: number;
    comparison_minutes: number;
    points: Array<{
      timestamp: string;
      power_w: number;
      median_w: number | null;
    }>;
  }>;
}

export interface PanelPerformanceSeries {
  generated_at: string;
  period: HistoryRange;
  start: string;
  end: string;
  bucket_seconds: number;
  devices: Array<{
    id: string;
    model: string | null;
    serial_masked: string | null;
    last_seen_at: string;
    rolling_24h_kwh: number | null;
    thirty_day_pace_kwh: number | null;
    rolling_24h_sample_minutes: number;
    range_panel_kwh: number;
    range_median_kwh: number;
    range_relative_yield_percent: number | null;
    comparison_minutes: number;
    points: Array<{
      timestamp: string;
      panel_kwh: number;
      median_kwh: number;
      relative_yield_percent: number | null;
      sample_minutes: number;
      comparison_minutes: number;
    }>;
  }>;
}

export interface HouseholdAccess {
  mode: "host" | "client";
  household_name: string;
  account_state: "not_connected" | "connected";
  owner?: {
    id: string;
    login: string;
    display_name: string | null;
    created_at: string;
  } | null;
  requests: Array<{
    id: string;
    source: "lan" | "remote";
    client_name?: string;
    login?: string;
    display_name?: string | null;
    invited_email?: string | null;
    email_match?: boolean;
    status: "pending" | "approved" | "denied" | "revoked";
    created_at: string;
    expires_at?: string;
    last_seen_at?: string;
  }>;
  members: Array<{
    id: string;
    source: "lan" | "remote";
    name?: string;
    login?: string;
    display_name?: string | null;
    invited_email?: string | null;
    created_at: string;
    expires_at?: string | null;
    last_used_at?: string | null;
    last_seen_at?: string;
  }>;
  dashboard_sessions: Array<{
    id: string;
    login: string;
    display_name: string | null;
    device_label: string;
    role: "owner" | "viewer";
    active: boolean;
    first_seen_at: string;
    last_seen_at: string;
  }>;
  invitations: Array<{
    id: string;
    email: string;
    display_name: string | null;
    status: string;
    created_at: string;
    expires_at: string;
    network_status: "invited" | "not_configured";
    tailscale_invite_id?: string | null;
    onboarding_url?: string | null;
    email_status: "not_sent" | "draft_ready" | "sent";
    email_sent_at?: string | null;
  }>;
  integrations?: {
    tailscale_api_configured: boolean;
    tailscale_auth_method: "oauth" | "api_token" | null;
    tailscale_invitation_configured: boolean;
    tailscale_device_configured: boolean;
    onboarding_configured: boolean;
    email_configured: boolean;
    smtp_sender: string | null;
  };
  remote: RemoteAccessStatus | Record<string, never>;
  audit: Array<{
    id: string;
    event: string;
    actor: string | null;
    subject: string | null;
    detail: string | null;
    created_at: string;
  }>;
}

export interface RemoteSession {
  remote: boolean;
  app_version?: string;
  refresh_id?: string | null;
  id?: string;
  login: string | null;
  display_name: string | null;
  role: "owner" | "viewer";
  status: "pending" | "approved" | "denied" | "revoked";
  invited_email?: string | null;
  email_match?: boolean;
  dashboard_session?: {
    id: string;
    login: string;
    device_label: string;
    first_seen_at: string;
    last_seen_at: string;
  } | null;
}

export interface RemoteAccessStatus {
  installed: boolean;
  backend_state: string;
  signed_in: boolean;
  login: string | null;
  display_name: string | null;
  dns_name: string | null;
  remote_url: string | null;
  serve_configured: boolean;
  detail: string | null;
  enabled: boolean;
  portal_port?: number;
  admin_machines_url: string;
  admin_dns_url: string;
  serve_command: string;
  onboarding_url?: string | null;
  funnel_enabled?: boolean;
  funnel_port?: number;
  funnel_command?: string;
  owner?: {
    id: string;
    login: string;
    display_name: string | null;
    created_at: string;
  } | null;
}

export interface OnboardingFunnelStatus {
  supported: boolean;
  enabled: boolean;
  url?: string | null;
  dns_name?: string;
  local_port?: number;
  public_port?: number;
  action_required?: boolean;
  approval_url?: string | null;
  detail?: string | null;
}

export interface HistorySample {
  timestamp: string;
  solar_w: number | null;
  home_w: number | null;
  grid_import_w: number | null;
  grid_export_w: number | null;
  sample_count: number;
  coverage_seconds: number;
}

export interface HistoryPeriod {
  start: string;
  end: string;
  solar_kwh: number;
  home_kwh: number;
  grid_import_kwh: number;
  grid_export_kwh: number;
  coverage_seconds: number;
  elapsed_seconds: number;
  sample_minutes: number;
}

export interface HistoryLedger {
  generated_at: string;
  periods: Record<"day" | "week" | "month" | "year", HistoryPeriod>;
}

export interface HistoryCollectionSummary {
  sample_minutes: number;
  first_observed_at: string | null;
  last_observed_at: string | null;
}

export type HistoryRange = "day" | "week" | "month" | "year";

export interface HistorySeriesPoint {
  timestamp: string;
  solar_kwh: number | null;
  home_kwh: number | null;
  grid_import_kwh: number | null;
  grid_export_kwh: number | null;
  coverage_seconds: number;
  solar_coverage_seconds: number;
  home_coverage_seconds: number;
  grid_import_coverage_seconds: number;
  grid_export_coverage_seconds: number;
  is_partial: boolean;
}

export interface HistorySeries {
  period: HistoryRange;
  start: string;
  end: string;
  bucket_seconds: number;
  points: HistorySeriesPoint[];
}

export interface TariffSettings {
  export_credit_per_kwh: number | null;
  import_cost_per_kwh: number | null;
}

export type WeatherConditionKey =
  | "clear" | "mainly-clear" | "partly-cloudy" | "overcast"
  | "fog" | "rime-fog" | "drizzle" | "freezing-drizzle"
  | "rain" | "freezing-rain" | "snow" | "snow-grains"
  | "rain-showers" | "snow-showers" | "thunderstorm"
    | "thunderstorm-hail" | "unavailable" | "unknown";

export interface WeatherCurrent {
  temperature_f: number | null;
  apparent_temperature_f: number | null;
  humidity_percent: number | null;
  precipitation_in: number | null;
  weather_code: number | null;
  condition_key: WeatherConditionKey;
  condition_label: string;
  cloud_cover_percent: number | null;
  wind_mph: number | null;
  wind_direction_deg?: number | null;
  cloud_winds?: { pressure_hpa: number; cover_percent: number; wind_mph: number; direction_deg: number }[];
  visibility_m?: number | null;
  snow_depth_m?: number | null;
  dew_point_f?: number | null;
  ground_temperature_f?: number | null;
  wind_gust_mph: number | null;
  is_day: boolean;
  shortwave_radiation_w_m2: number | null;
}

export interface WeatherDay {
  date: string;
  weather_code: number | null;
  condition_key: WeatherConditionKey;
  condition_label: string;
  temp_max_f: number | null;
  temp_min_f: number | null;
  precip_probability_percent: number | null;
  sunrise: string | null;
  sunset: string | null;
  shortwave_radiation_mj_m2: number | null;
}

  export interface WeatherResponse {
    configured: boolean;
    unavailable?: boolean;
    message?: string;
  provider: string;
  attribution_url: string;
  location_label?: string;
  timezone?: string | null;
  fetched_at?: string;
  stale?: boolean;
  current?: WeatherCurrent;
  daily?: WeatherDay[];
}

export interface WeatherLocationSearchResult {
  label: string;
  latitude: number;
  longitude: number;
}
