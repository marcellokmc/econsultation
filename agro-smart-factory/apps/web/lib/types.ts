/** Types for responses not typed in openapi.json (dict responses) and for advanced modules (contract). */
import type { Num } from "./format";
import type { CompanyOut, SubscriptionOut } from "./schemas";

export type { Num };

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: Record<string, unknown> };
}

// ---------------------------------------------------------------- platform
export interface PlatformCompany extends CompanyOut {
  active_users: number;
  subscription: SubscriptionOut | null;
}
export interface Sector {
  code: string;
  label: string;
  description: string;
}

// ---------------------------------------------------------------- stock
export interface StockSummaryRow {
  item_id: string;
  item_code: string;
  item_name: string;
  kind: string;
  unit: string;
  on_hand: Num;
  available: Num;
  quarantine: Num;
  blocked: Num;
  value: Num;
  min_stock: Num;
  reorder_quantity: Num;
  below_min: boolean;
}
export interface LotBalance {
  lot_id: string;
  lot_number: string;
  item_id: string;
  item_code: string;
  item_name: string;
  unit: string;
  warehouse_id: string;
  warehouse_name: string;
  quantity: Num;
  quality_status: string;
  expiry_date: string | null;
  received_at: string;
  unit_cost: Num;
}
export interface ExpiringLot extends LotBalance {
  days_left: number;
  expired: boolean;
}
export interface ReorderNeed extends StockSummaryRow {
  suggested_quantity: Num;
}
export interface StockAlerts {
  low_stock: ReorderNeed[];
  expiring: ExpiringLot[];
  expiry_days: number;
}

// ---------------------------------------------------------------- recipes
export interface RecipeCost {
  batch_quantity: Num;
  batch_cost: Num;
  unit_cost: Num;
  currency: string;
  lines: {
    item_id: string;
    item_code: string;
    item_name: string;
    kind: string;
    quantity_base: Num;
    unit: string;
    standard_cost: Num;
    cost: Num;
  }[];
}
export interface RecipeScale {
  quantity: number;
  lines: { item_id: string; item_name: string; unit: string; quantity: Num }[];
}

// ---------------------------------------------------------------- production
export interface ProductionReport {
  order_id: string;
  number: string;
  status: string;
  product: { id: string; code: string; name: string; unit: string };
  recipe_version: number;
  quantities: {
    planned: Num;
    produced: Num;
    losses: Num;
    yield_vs_plan_pct: number | null;
    expected_yield_pct: Num;
    material_yield_pct: number | null;
  };
  materials: {
    item_id: string;
    item_code: string;
    item_name: string;
    unit: string;
    theoretical_for_plan: Num;
    theoretical_for_actual_output: Num;
    actual: Num;
    variance: Num;
    variance_pct: number | null;
    theoretical_cost: Num;
    actual_cost: Num;
    in_recipe: boolean;
  }[];
  losses: { id: string; item_id: string | null; quantity: Num; loss_type: string; reason: string | null; recorded_at: string }[];
  outputs: { lot_id: string; lot_number: string; quantity: Num; quality_status: string; recorded_at: string }[];
  time: {
    labor_hours: Num;
    machine_hours: Num;
    energy_kwh: Num;
    downtime_minutes: number;
    duration_hours: number | null;
    operators: { employee_id: string; role: string | null; hours: Num }[];
  };
  costs?: {
    materials_theoretical_for_plan: Num;
    materials_theoretical_for_actual_output: Num;
    materials_actual: Num;
    labor: Num;
    energy: Num;
    machine: Num;
    overhead_pct: Num;
    overhead: Num;
    theoretical_total_for_plan: Num;
    theoretical_total_for_actual_output: Num;
    actual_total: Num;
    variance: Num;
    theoretical_unit_cost: Num;
    actual_unit_cost: Num;
    currency: string;
  };
}

// ---------------------------------------------------------------- quality
export interface ReleaseReadiness {
  lot_id: string;
  lot_number: string;
  quality_status: string;
  can_release: boolean;
  blockers: string[];
  last_check: { id: string; result: string; performed_at: string } | null;
}

// ---------------------------------------------------------------- traceability
export interface TraceLotInfo {
  lot_id: string;
  lot_number: string;
  item_id: string;
  item_code: string;
  item_name: string;
  kind: string;
  unit: string;
  origin: string;
  quality_status: string;
  expiry_date: string | null;
  received_at: string;
  manufactured_at: string | null;
  supplier: { id: string; name: string } | null;
  supplier_lot_number: string | null;
}
export interface BackwardNode extends TraceLotInfo {
  receipt: { receipt_id: string; number: string; received_at: string; quantity: Num; delivery_note_ref: string | null; supplier: string } | null;
  production: { order_id: string; number: string; status: string; actual_start: string | null; actual_end: string | null } | null;
  inputs: BackwardNode[];
  quantity_used?: Num;
}
export interface ForwardNode extends TraceLotInfo {
  used_in: { order_id: string; number: string; quantity_used: Num; outputs: ForwardNode[] }[];
  shipments: {
    shipment_id: string;
    number: string;
    shipped_at: string;
    quantity: Num;
    customer: { id: string; name: string; phone: string | null; city: string | null };
  }[];
}
export interface TimelineEvent {
  id: string;
  event_type: string;
  quantity: Num | null;
  reference_type: string | null;
  reference_id: string | null;
  occurred_at: string;
  actor_id: string | null;
  details: Record<string, unknown> | null;
}
export interface RecallSimulation {
  source_lot: { lot_id: string; lot_number: string; item_name: string; kind: string; supplier: { id: string; name: string } | null };
  affected_lots: {
    lot_id: string;
    lot_number: string;
    item_name: string;
    kind: string;
    unit: string;
    quality_status: string;
    in_stock: Num;
    locations: { warehouse: string; quantity: Num }[];
    shipped: Num;
  }[];
  production_orders: string[];
  customers: {
    id: string;
    name: string;
    phone: string | null;
    city: string | null;
    total_quantity: Num;
    shipments: { number: string; shipped_at: string; lot_number: string; quantity: Num }[];
  }[];
  summary: { lots_count: number; customers_count: number; quantity_in_stock: Num; quantity_shipped: Num };
  simulation: boolean;
  notice: string;
}

// ---------------------------------------------------------------- sales
export interface SalesAnalytics {
  period: { from: string; to: string };
  total_excl_tax: Num;
  currency: string;
  by_product: { item_id: string; item_name: string; quantity: Num; amount: Num }[];
  by_customer: { customer_id: string; customer_name: string; amount: Num }[];
  by_month: { month: string; amount: Num }[];
}

// ---------------------------------------------------------------- dashboard
export interface DashboardAlert {
  level: "warning" | "critical" | "info";
  category: string;
  title: string;
  message: string;
  link: string | null;
}
export interface DashboardSummary {
  period: { from: string; to: string };
  production: { orders_open: number; orders_completed: number; produced_by_day: { date: string; quantity: Num }[]; avg_yield_pct: number | null } | null;
  stock: { low_stock_count: number; expiring_count: number; stock_value: Num; lots_in_quarantine: number } | null;
  quality: { open_nc: number; critical_nc: number; checks_pass_rate_pct: number | null; haccp_deviations: number } | null;
  maintenance: { open_orders: number; downtime_minutes: number } | null;
  sales: { revenue: Num; orders_open: number; revenue_by_day: { date: string; amount: Num }[] } | null;
  alerts: DashboardAlert[];
  currency: string;
}

// ---------------------------------------------------------------- maintenance
export interface Machine {
  id: string;
  code: string;
  name: string;
  category: string | null;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  line_id: string | null;
  site_id: string | null;
  power_kw: Num | null;
  status: string;
  commissioned_at: string | null;
  notes: string | null;
}
export interface MaintenancePlan {
  id: string;
  machine_id: string;
  title: string;
  frequency_days: number;
  instructions: string | null;
  last_done_at: string | null;
  next_due_at: string;
  is_active: boolean;
}
export interface MaintenanceOrder {
  id: string;
  number: string;
  machine_id: string;
  plan_id: string | null;
  order_type: string;
  priority: string;
  status: string;
  title: string;
  description: string | null;
  failure_mode: string | null;
  requested_by: string | null;
  assigned_to: string | null;
  requested_at: string;
  planned_for: string | null;
  started_at: string | null;
  completed_at: string | null;
  downtime_minutes: number;
  labor_hours: Num;
  labor_cost: Num;
  parts_cost: Num;
  external_cost: Num;
  resolution_notes: string | null;
}
export interface MachineKpi {
  machine_id: string;
  code: string;
  name: string;
  failures: number;
  downtime_minutes: number;
  mtbf_hours: number | null;
  mttr_hours: number | null;
  availability_pct: number | null;
  total_cost: Num;
}

// ---------------------------------------------------------------- HR
export interface Position {
  id: string;
  title: string;
  department: string | null;
}
export interface Team {
  id: string;
  name: string;
  site_id: string | null;
  shift: string | null;
  shift_start: string | null;
  shift_end: string | null;
}
export interface Employee {
  id: string;
  matricule: string;
  first_name: string;
  last_name: string;
  position_id: string | null;
  team_id: string | null;
  phone: string | null;
  email: string | null;
  hire_date: string | null;
  contract_type: string | null;
  hourly_cost: Num;
  status: string;
}
export interface Attendance {
  id: string;
  employee_id: string;
  work_date: string;
  status: string;
  check_in: string | null;
  check_out: string | null;
  hours_worked: Num;
  notes: string | null;
}
export interface Training {
  id: string;
  title: string;
  topic: string | null;
  provider: string | null;
  session_date: string;
  duration_hours: Num;
  validity_months: number | null;
}
export interface Participant {
  id: string;
  employee_id: string;
  result: string;
  valid_until: string | null;
}
export interface Qualification {
  id: string;
  employee_id: string;
  name: string;
  issuer: string | null;
  issued_at: string;
  expires_at: string | null;
}

// ---------------------------------------------------------------- energy
export interface EnergyReading {
  id: string;
  resource_type: string;
  quantity: Num;
  unit: string;
  cost: Num;
  period_start: string;
  period_end: string;
  site_id: string | null;
  machine_id: string | null;
  source: string | null;
  notes: string | null;
}
export interface Waste {
  id: string;
  waste_type: string;
  quantity_kg: Num;
  destination: string;
  recorded_on: string;
  site_id: string | null;
  notes: string | null;
}
export interface EnergyIndicators {
  by_resource: { resource_type: string; unit: string; quantity: Num; cost: Num }[];
  produced: { unit: string; quantity: Num }[];
  intensity: { resource_type: string; unit: string; product_unit: string; per_unit_produced: Num }[];
  by_machine: { machine_id: string; name: string; resource_type: string; quantity: Num }[];
  waste: { total_kg: Num; by_type: { waste_type: string; quantity_kg: Num }[]; recovery_rate_pct: number | null };
}

// ---------------------------------------------------------------- documents
export interface DocumentVersion {
  id: string;
  version: number;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  change_notes: string | null;
  uploaded_by: string | null;
  uploaded_at: string;
}
export interface DocumentItem {
  id: string;
  code: string;
  title: string;
  doc_type: string;
  description: string | null;
  status: string;
  current_version: number;
  owner_user_id: string | null;
  created_at: string;
  versions: DocumentVersion[];
}
export interface AccessLog {
  id: string;
  version_id: string | null;
  user_id: string;
  action: string;
  accessed_at: string;
}

// ---------------------------------------------------------------- finance
export interface FinanceSummary {
  materials: Num;
  labor: Num;
  energy: Num;
  machine: Num;
  overhead: Num;
  maintenance: Num;
  production_total: Num;
  revenue: Num;
  cost_of_goods_sold: Num;
  gross_margin: Num;
  gross_margin_pct: number | null;
  currency: string;
}
export interface ProductCost {
  item_id: string;
  code: string;
  name: string;
  unit: string;
  produced_quantity: Num;
  theoretical_unit_cost: Num | null;
  actual_unit_cost: Num | null;
  variance_pct: number | null;
  sale_price: Num | null;
  unit_margin: Num | null;
  margin_pct: number | null;
}
export interface OrderCost {
  order_id: string;
  number: string;
  closed_at: string | null;
  product: { id: string; code: string; name: string; unit: string };
  planned_quantity: Num;
  produced_quantity: Num;
  materials: Num;
  labor: Num;
  energy: Num;
  machine: Num;
  overhead: Num;
  theoretical_total: Num;
  actual_total: Num;
  variance: Num;
  variance_pct: number | null;
  actual_unit_cost: Num | null;
}

// ---------------------------------------------------------------- reports
export interface ReportSection {
  title: string;
  kpis: { label: string; value: Num | null; unit: string | null }[];
  table: { columns: string[]; rows: (string | number | null)[][] } | null;
}
export interface ReportJson {
  title: string;
  period: { from: string; to: string } | string;
  generated_at: string;
  sections: ReportSection[];
}

// ---------------------------------------------------------------- AI
export interface AiSource {
  tool: string;
  label: string;
}
export interface AiChatResponse {
  conversation_id: string;
  answer: string;
  sources: AiSource[];
  missing_data: string[];
  data: Record<string, unknown>;
  provider: string;
}
export interface AiConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}
export interface AiSuggestions {
  suggestions: string[];
  tools: { name: string; label: string }[];
}
export interface AiMessage {
  role: "user" | "assistant" | string;
  content: string;
  data: Record<string, unknown> | null;
  created_at: string;
}
export interface AiConversation {
  id: string;
  title: string | null;
  messages: AiMessage[];
}

// ---------------------------------------------------------------- notifications / search
export interface NotificationItem {
  id: string;
  level: string;
  category: string;
  title: string;
  message: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}
export interface SearchResult {
  type: string;
  id: string;
  label: string;
  sublabel: string | null;
  link: string;
}

// ---------------------------------------------------------------- sync
export type OfflineOpType =
  | "stock.receipt"
  | "stock.transfer"
  | "production.consume"
  | "production.output"
  | "production.loss"
  | "quality.check"
  | "quality.monitoring"
  | "energy.reading"
  | "hr.attendance";

export interface SyncOperationResult {
  client_op_id: string;
  status: "applied" | "duplicate" | "rejected";
  error_code: string | null;
  error_message: string | null;
  result: unknown;
}
export interface SyncSnapshot {
  generated_at: string;
  units: unknown[];
  items: unknown[];
  warehouses: unknown[];
  lots: unknown[];
  open_orders: unknown[];
  quality_plans: unknown[];
  haccp_points: unknown[];
  employees: unknown[];
  machines: unknown[];
}
