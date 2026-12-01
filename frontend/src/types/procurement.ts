export type RoleTab = "INVENTORY" | "PROCUREMENT" | "MANAGER" | "FINANCE";

export type DataProvenance = "REAL_OPERATIONAL" | "SYNTHETIC_DEMO" | "MANUAL_TEST";
export type DemandSource = "DIRECT_PRODUCTION_ISSUE" | "DERIVED_BOM_DEMAND";

export interface InventoryItem {
  id: number;
  sku: string;
  name: string;
  currentStock: number;
  reorderThreshold: number;
  avgDailyConsumption: number;
}

export interface InventoryMovement {
  id: number;
  sku: string;
  movementType: string;
  dataProvenance?: DataProvenance | string;
  demandSource?: DemandSource | string | null;
  quantityDelta: number;
  stockAfter: number;
  referenceCode?: string | null;
  reason?: string | null;
  movementDate?: string | null;
  createdAt?: string | null;
}

export interface DemandHistoryPoint {
  date: string;
  productionIssuedUnits: number;
  movementCount: number;
}

export interface ProvenanceSeriesPoint {
  demand_date: string;
  daily_demand: number;
  issue_event_count: number;
  data_provenance?: string;
  demand_source?: string;
}

export interface ProvenanceDemandResponse {
  sku: string;
  has_real_operational_history: boolean;
  notices?: string[];
  series?: {
    REAL_OPERATIONAL?: ProvenanceSeriesPoint[];
    SYNTHETIC_DEMO?: ProvenanceSeriesPoint[];
    MANUAL_TEST?: ProvenanceSeriesPoint[];
  };
  demand_source_series?: {
    DIRECT_PRODUCTION_ISSUE?: ProvenanceSeriesPoint[];
    DERIVED_BOM_DEMAND?: ProvenanceSeriesPoint[];
  };
}

export interface ForecastDetail {
  sku: string;
  stockout_risk: boolean;
  forecast_source_type: string;
  forecast_method?: string;
  confidence_interval_status?: string;
  explanation: string;
  sku_supported_in_model?: boolean;
  current_stock: number;
  predicted_daily_demand: number;
  estimated_days_until_stockout?: number | null;
  expected_demand_during_lead_time: number;
  safety_stock: number;
  supplier_lead_time_days: number;
  reorder_point: number;
  at_or_below_reorder_point: boolean;
  recommended_reorder_quantity: number;
  target_coverage_days: number;
  target_stock_level: number;
  base_order_quantity: number;
  safety_stock_basis?: string;
  ordering_adjustments_applied?: string[];
  assumptions_and_warnings?: string[];
}

export interface ForecastScanResponse {
  forecast?: ForecastDetail;
  auto_requisition_created?: boolean;
  requisition?: {
    id: number;
    status: string;
    requiredApproverRole: string;
  };
}

export interface BomComponent {
  componentSku: string;
  quantityPerUnit: number;
  currentStock: number;
}

export interface BomProduct {
  productCode: string;
  productName: string;
  components?: BomComponent[];
}

export interface BomWorkOrder {
  id: number;
  workOrderCode: string;
  finishedQuantity: number;
  workOrderDate: string;
  dataProvenance: string;
  notes?: string | null;
  bomProduct?: {
    productCode: string;
  };
}

export interface BomExpansionLine {
  componentSku: string;
  quantityPerUnit: number;
  derivedQuantity: number;
  stockBefore: number;
  stockAfter: number;
  movementId: number;
  demandSource: string;
  dataProvenance: string;
  belowReorderThreshold: boolean;
  reorderThreshold: number;
}

export interface BomExpansionResult {
  workOrderCode: string;
  productCode: string;
  finishedQuantity: number;
  demandSource: string;
  dataProvenance: string;
  lines?: BomExpansionLine[];
}

export interface PurchaseRequisition {
  id: number;
  status: string;
  requestedQuantity: number;
  estimatedTotalAmount: number;
  requiredApproverRole: string;
  item?: {
    sku?: string;
    name?: string;
  };
}

export interface Quotation {
  id: number;
  unitPrice: number;
  totalPrice: number;
  deliveryDays: number;
  aiOverallScore: number;
  aiRecommendationReason: string;
  isSelected: boolean;
  supplier?: {
    name?: string;
  };
}

export interface QuoteDraft {
  draftId: string;
  originalFileName?: string;
  supplierName: string;
  productName: string;
  quantity: string | number;
  unitPrice: string | number;
  totalPrice: string | number;
  deliveryDays: string | number;
  paymentTerms: string;
  missingFields: string[];
  validationWarnings: string[];
}

export interface PurchaseOrder {
  id: number;
  poNumber: string;
  totalAmount: number;
  expectedDeliveryDate: string;
  status: string;
  supplier?: {
    name?: string;
  };
  requisition?: {
    requestedQuantity?: number;
  };
  quotation?: {
    unitPrice?: number;
  };
}

export interface InvoiceRecord {
  id: number;
  invoiceNumber: string;
  matchStatus: string;
  discrepancyNotes?: string;
  purchaseOrder?: {
    poNumber?: string;
  };
}

export interface WebhookBannerData {
  status: string;
  message?: string;
  suggested_supplier_email?: string;
}

export interface ActionNotice {
  tone: "success" | "error" | "info";
  title: string;
  message: string;
}
