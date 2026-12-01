import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  FileText,
  History,
  Info,
  Layers,
  Package,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Truck,
  Upload,
  X,
} from "lucide-react";
import "./styles/procurement-ui.css";
import type {
  ActionNotice,
  BomExpansionResult,
  BomProduct,
  BomWorkOrder,
  DemandHistoryPoint,
  ForecastScanResponse,
  InventoryItem,
  InventoryMovement,
  InvoiceRecord,
  ProvenanceDemandResponse,
  ProvenanceSeriesPoint,
  PurchaseOrder,
  PurchaseRequisition,
  Quotation,
  QuoteDraft,
  RoleTab,
  WebhookBannerData,
} from "./types/procurement";

const API_BASE = "http://localhost:8080/api/procurement";
const AI_API_BASE = "http://localhost:8000/api/ai";

const getLocalTodayDate = (): string => {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
};

const nextWorkOrderCode = (): string => `DEMO-WO-${Date.now().toString().slice(-4)}`;

const nextDelayEventId = (poNumber: string, isDuplicateTest: boolean): string =>
  isDuplicateTest ? `EVT-DELAY-${poNumber}` : `EVT-DELAY-${poNumber}-${Date.now()}`;

const getCurrentTimeLabel = (): string => new Date().toLocaleTimeString();

const formatCurrencyInr = (value: number | string | undefined | null): string => {
  const num = Number(value);
  if (Number.isNaN(num)) return "₹0";
  return `₹${num.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
};

const getProvenanceBadgeMeta = (provenance?: string) => {
  switch (String(provenance || "").toUpperCase()) {
    case "REAL_OPERATIONAL":
      return { label: "REAL_OPERATIONAL", className: "badge badge-prov-real" };
    case "SYNTHETIC_DEMO":
      return { label: "SYNTHETIC_DEMO", className: "badge badge-prov-synthetic" };
    case "MANUAL_TEST":
    default:
      return { label: "MANUAL_TEST", className: "badge badge-prov-manual" };
  }
};

const getDemandSourceBadgeMeta = (demandSource?: string | null) => {
  switch (String(demandSource || "").toUpperCase()) {
    case "DIRECT_PRODUCTION_ISSUE":
      return { label: "DIRECT_PRODUCTION_ISSUE", className: "badge badge-source-direct" };
    case "DERIVED_BOM_DEMAND":
      return { label: "DERIVED_BOM_DEMAND", className: "badge badge-source-bom" };
    default:
      return null;
  }
};

const formatMovementTypeLabel = (type: string): string => {
  switch (type) {
    case "SUPPLIER_RECEIPT":
      return "Supplier receipt";
    case "PRODUCTION_ISSUE":
      return "Production issue";
    case "DAMAGE_ADJUSTMENT":
      return "Damage adjustment";
    case "CYCLE_ADJUSTMENT":
      return "Cycle adjustment";
    default:
      return type;
  }
};

const getRequisitionStatusMeta = (status: string) => {
  switch (status) {
    case "CONVERTED_TO_PO":
      return { label: "CONVERTED_TO_PO", badgeClass: "badge badge-success" };
    case "APPROVED":
      return { label: "APPROVED", badgeClass: "badge badge-success" };
    case "PENDING_APPROVAL":
      return { label: "PENDING_APPROVAL", badgeClass: "badge badge-warning" };
    case "REJECTED":
      return { label: "REJECTED", badgeClass: "badge badge-danger" };
    case "QUOTES_RECEIVED":
      return { label: "QUOTES_RECEIVED", badgeClass: "badge badge-info" };
    case "DRAFT":
      return { label: "DRAFT", badgeClass: "badge badge-neutral" };
    case "OPEN":
    default:
      return { label: status || "DRAFT", badgeClass: "badge badge-neutral" };
  }
};

export default function App() {
  const [activeTab, setActiveTab] = useState<RoleTab>("INVENTORY");
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [requisitions, setRequisitions] = useState<PurchaseRequisition[]>([]);
  const [selectedReqId, setSelectedReqId] = useState<number | null>(null);
  const [quotations, setQuotations] = useState<Quotation[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [invoices, setInvoices] = useState<InvoiceRecord[]>([]);

  const [forecastBanner, setForecastBanner] = useState<ForecastScanResponse | null>(null);
  const [webhookBanner, setWebhookBanner] = useState<WebhookBannerData | null>(null);
  const [duplicateHits, setDuplicateHits] = useState<number>(0);

  const [initialLoading, setInitialLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [historyLoading, setHistoryLoading] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [provenanceError, setProvenanceError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<ActionNotice | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string>("");

  const [quoteDraft, setQuoteDraft] = useState<QuoteDraft | null>(null);

  // Movement History & Production Demand State (Tab 1)
  const [movementSku, setMovementSku] = useState<string>("");
  const [movementFrom, setMovementFrom] = useState<string>("");
  const [movementTo, setMovementTo] = useState<string>("");
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [demandHistory, setDemandHistory] = useState<DemandHistoryPoint[]>([]);
  const [provenanceHistory, setProvenanceHistory] = useState<ProvenanceDemandResponse | null>(null);
  const [movementForm, setMovementForm] = useState(() => ({
    movementType: "PRODUCTION_ISSUE",
    quantity: 20,
    referenceCode: "",
    reason: "",
    dataProvenance: "MANUAL_TEST",
    movementDate: getLocalTodayDate(),
  }));

  // Demo BOM & Work Order Expansion State (Tab 1)
  const [bomProducts, setBomProducts] = useState<BomProduct[]>([]);
  const [bomWorkOrders, setBomWorkOrders] = useState<BomWorkOrder[]>([]);
  const [bomExpansionResult, setBomExpansionResult] = useState<BomExpansionResult | null>(null);
  const [bomForm, setBomForm] = useState(() => ({
    workOrderCode: nextWorkOrderCode(),
    productCode: "LAPTOP-WORKSTATION-2BAT",
    finishedQuantity: 2,
    workOrderDate: getLocalTodayDate(),
    dataProvenance: "SYNTHETIC_DEMO",
    notes: "",
  }));

  // 3-Way Match Form State
  const [matchForm, setMatchForm] = useState({
    po_number: "PO-2026-0001",
    received_quantity: 420,
    damaged_quantity: 0,
    invoice_number: "INV-APEX-9901",
    invoice_quantity: 420,
    invoice_unit_price: 495,
    invoice_total_amount: 207900,
  });

  const loadProvenanceHistory = useCallback(async (sku: string) => {
    if (!sku) {
      setProvenanceHistory(null);
      setProvenanceError(null);
      return;
    }
    try {
      const res = await fetch(`${AI_API_BASE}/demand/history/${encodeURIComponent(sku)}`);
      if (!res.ok) {
        setProvenanceHistory(null);
        setProvenanceError(
          `AI provenance breakdown unavailable (HTTP ${res.status} from ${AI_API_BASE}). Showing direct Java ledger series.`
        );
        return;
      }
      const data = (await res.json()) as ProvenanceDemandResponse;
      setProvenanceHistory(data);
      setProvenanceError(null);
    } catch {
      setProvenanceHistory(null);
      setProvenanceError(
        `AI provenance service (${AI_API_BASE}) is offline or unreachable. Showing direct Java ledger series.`
      );
    }
  }, []);

  const loadMovementHistory = useCallback(
    async (sku: string, fromDate: string, toDate: string) => {
      if (!sku) {
        setMovements([]);
        setDemandHistory([]);
        setProvenanceHistory(null);
        setProvenanceError(null);
        return;
      }
      setHistoryLoading(true);
      try {
        const params = new URLSearchParams();
        if (fromDate) params.set("from", fromDate);
        if (toDate) params.set("to", toDate);
        const query = params.toString() ? `?${params.toString()}` : "";

        const [movRes, demRes] = await Promise.all([
          fetch(`${API_BASE}/inventory/${encodeURIComponent(sku)}/movements${query}`),
          fetch(`${API_BASE}/inventory/${encodeURIComponent(sku)}/demand-history${query}`),
        ]);
        const movData = movRes.ok ? await movRes.json() : [];
        const demData = demRes.ok ? await demRes.json() : [];

        setMovements(Array.isArray(movData) ? (movData as InventoryMovement[]) : []);
        setDemandHistory(Array.isArray(demData) ? (demData as DemandHistoryPoint[]) : []);
        await loadProvenanceHistory(sku);
      } catch (err) {
        console.error("Failed to load movement history:", err);
        setMovements([]);
        setDemandHistory([]);
        await loadProvenanceHistory(sku);
      } finally {
        setHistoryLoading(false);
      }
    },
    [loadProvenanceHistory]
  );

  const syncBackendState = useCallback(async () => {
    setRefreshing(true);
    setLoadError(null);
    try {
      const [invRes, reqRes, poRes, invcRes, bomProdRes, bomWoRes] = await Promise.all([
        fetch(`${API_BASE}/inventory`),
        fetch(`${API_BASE}/requisitions`),
        fetch(`${API_BASE}/purchase-orders`),
        fetch(`${API_BASE}/invoices`),
        fetch(`${API_BASE}/bom/products`),
        fetch(`${API_BASE}/bom/work-orders`),
      ]);
      if (!invRes.ok || !reqRes.ok || !poRes.ok || !invcRes.ok) {
        throw new Error(`Core API returned HTTP ${invRes.status}/${reqRes.status}/${poRes.status}`);
      }

      const [invData, reqData, poData, invcData, bomProdData, bomWoData] = await Promise.all([
        invRes.json(),
        reqRes.json(),
        poRes.json(),
        invcRes.json(),
        bomProdRes.ok ? bomProdRes.json() : Promise.resolve([]),
        bomWoRes.ok ? bomWoRes.json() : Promise.resolve([]),
      ]);

      const safeInv = Array.isArray(invData) ? (invData as InventoryItem[]) : [];
      const safeReqs = Array.isArray(reqData) ? (reqData as PurchaseRequisition[]) : [];
      const safePos = Array.isArray(poData) ? (poData as PurchaseOrder[]) : [];
      const safeInvoices = Array.isArray(invcData) ? (invcData as InvoiceRecord[]) : [];
      const safeBomProds = Array.isArray(bomProdData) ? (bomProdData as BomProduct[]) : [];
      const safeBomWos = Array.isArray(bomWoData) ? (bomWoData as BomWorkOrder[]) : [];

      setInventory(safeInv);
      setRequisitions(safeReqs);
      setPurchaseOrders(safePos);
      setInvoices(safeInvoices);
      setBomProducts(safeBomProds);
      setBomWorkOrders(safeBomWos);

      if (safeBomProds.length > 0) {
        setBomForm((prev) =>
          safeBomProds.some((p) => p.productCode === prev.productCode)
            ? prev
            : { ...prev, productCode: safeBomProds[0].productCode }
        );
      }

      if (safeInv.length > 0) {
        setMovementSku((prevSku) => {
          const exists = safeInv.some((item) => item.sku === prevSku);
          return prevSku && exists ? prevSku : safeInv[0].sku;
        });
      }

      if (safeReqs.length > 0) {
        setSelectedReqId((prevId) => {
          const stillExists = safeReqs.some((r) => r.id === prevId);
          return prevId && stillExists ? prevId : safeReqs[safeReqs.length - 1].id;
        });
      } else {
        setSelectedReqId(null);
        setQuotations([]);
      }

      if (safePos.length > 0) {
        const latestPo = safePos[safePos.length - 1];
        const qty = latestPo.requisition?.requestedQuantity || 420;
        const unitPrice = latestPo.quotation?.unitPrice || 495;
        setMatchForm((prev) => ({
          ...prev,
          po_number: latestPo.poNumber,
          received_quantity: qty,
          invoice_quantity: qty,
          invoice_unit_price: unitPrice,
          invoice_total_amount: latestPo.totalAmount || qty * unitPrice,
          invoice_number: `INV-APEX-${9900 + latestPo.id}`,
        }));
      }

      setLastSyncedAt(getCurrentTimeLabel());
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to reach Spring Boot backend";
      console.error("Failed to fetch backend state:", err);
      setLoadError(`Unable to load live procurement state from ${API_BASE} (${msg}).`);
    } finally {
      setRefreshing(false);
      setInitialLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const bootstrap = async () => {
      if (cancelled) return;
      await syncBackendState();
    };
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [syncBackendState]);

  useEffect(() => {
    if (!selectedReqId) return;
    let cancelled = false;
    const fetchQuotes = async () => {
      try {
        const res = await fetch(`${API_BASE}/requisitions/${selectedReqId}/quotations`);
        const data = res.ok ? await res.json() : [];
        if (!cancelled) {
          setQuotations(Array.isArray(data) ? (data as Quotation[]) : []);
        }
      } catch {
        if (!cancelled) {
          setQuotations([]);
        }
      }
    };
    void fetchQuotes();
    return () => {
      cancelled = true;
    };
  }, [selectedReqId]);

  useEffect(() => {
    if (!movementSku) return;
    let cancelled = false;
    const fetchHistory = async () => {
      if (cancelled) return;
      await loadMovementHistory(movementSku, movementFrom, movementTo);
    };
    void fetchHistory();
    return () => {
      cancelled = true;
    };
  }, [movementSku, movementFrom, movementTo, loadMovementHistory]);

  const reloadSelectedQuotations = async (reqId: number) => {
    try {
      const res = await fetch(`${API_BASE}/requisitions/${reqId}/quotations`);
      const data = res.ok ? await res.json() : [];
      setQuotations(Array.isArray(data) ? (data as Quotation[]) : []);
    } catch {
      setQuotations([]);
    }
  };

  const handleRecordMovement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!movementSku) return;
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/inventory/movements`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sku: movementSku,
          movementType: movementForm.movementType,
          quantity: Number(movementForm.quantity),
          referenceCode: movementForm.referenceCode.trim() || null,
          reason: movementForm.reason.trim() || null,
          dataProvenance: movementForm.dataProvenance,
          movementDate: movementForm.movementDate || null,
        }),
      });
      const data = (await res.json().catch(() => ({}))) as { message?: string; error?: string };
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: `Movement Error (${res.status})`,
          message: data.message || data.error || JSON.stringify(data),
        });
        return;
      }
      setMovementForm((prev) => ({ ...prev, reason: "" }));
      await syncBackendState();
      await loadMovementHistory(movementSku, movementFrom, movementTo);
      setActionNotice({
        tone: "success",
        title: "Ledger Movement Recorded",
        message: `Recorded ${formatMovementTypeLabel(movementForm.movementType)} for ${movementSku} (${movementForm.dataProvenance}, event date ${movementForm.movementDate}).`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown network error";
      setActionNotice({ tone: "error", title: "Movement Request Failed", message });
    } finally {
      setLoading(false);
    }
  };

  const handleExpandBomWorkOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/bom/work-orders/expand`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workOrderCode: bomForm.workOrderCode.trim(),
          productCode: bomForm.productCode,
          finishedQuantity: Number(bomForm.finishedQuantity),
          workOrderDate: bomForm.workOrderDate || null,
          dataProvenance: bomForm.dataProvenance,
          notes: bomForm.notes.trim() || null,
        }),
      });
      const data = (await res.json().catch(() => ({}))) as BomExpansionResult & {
        message?: string;
        error?: string;
      };
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: `BOM Expansion Error (${res.status})`,
          message: data.message || data.error || JSON.stringify(data),
        });
        return;
      }
      setBomExpansionResult(data);
      setBomForm((prev) => ({
        ...prev,
        workOrderCode: nextWorkOrderCode(),
        notes: "",
      }));
      await syncBackendState();
      if (movementSku) {
        await loadMovementHistory(movementSku, movementFrom, movementTo);
      }
      setActionNotice({
        tone: "success",
        title: "Demo Work Order Expanded",
        message: `Posted DERIVED_BOM_DEMAND (${data.dataProvenance}) for ${data.workOrderCode} across ${data.lines?.length || 0} components.`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown network error";
      setActionNotice({ tone: "error", title: "BOM Expansion Failed", message });
    } finally {
      setLoading(false);
    }
  };

  const handleRunForecast = async (sku: string) => {
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/inventory/${sku}/forecast`, { method: "POST" });
      const data = (await res.json().catch(() => ({}))) as ForecastScanResponse & {
        message?: string;
        error?: string;
      };
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: `Stockout Scan Error (${res.status})`,
          message: data.message || data.error || "Unknown error",
        });
        return;
      }
      setForecastBanner(data);
      await syncBackendState();
      setActionNotice({
        tone: "info",
        title: `Stockout Scan Completed (${sku})`,
        message: data.forecast?.stockout_risk
          ? "Reorder point alert triggered for human review."
          : "Current stock remains above reorder point buffer.",
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown network error";
      setActionNotice({ tone: "error", title: "Stockout Scan Failed", message });
    } finally {
      setLoading(false);
    }
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files?.[0] || !selectedReqId) return;
    setLoading(true);
    setActionNotice(null);
    try {
      const formData = new FormData();
      formData.append("file", e.target.files[0]);
      const res = await fetch(`${API_BASE}/requisitions/${selectedReqId}/quotations/extract-preview`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: `Extraction Error (${res.status})`,
          message: data.message || data.error || JSON.stringify(data),
        });
        return;
      }
      setQuoteDraft({
        draftId: data.draftId,
        originalFileName: data.originalFileName,
        supplierName: data.supplierName || "",
        productName: data.productName || "",
        quantity: data.quantity ?? "",
        unitPrice: data.unitPrice ?? "",
        totalPrice: data.totalPrice ?? "",
        deliveryDays: data.deliveryDays ?? "",
        paymentTerms: data.paymentTerms || "Net 30",
        missingFields: Array.isArray(data.missingFields) ? data.missingFields : [],
        validationWarnings: Array.isArray(data.validationWarnings) ? data.validationWarnings : [],
      });
      setActionNotice({
        tone: "info",
        title: "Quotation PDF Extracted",
        message: `Review extracted fields for ${data.originalFileName || "uploaded PDF"} before saving.`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown upload error";
      setActionNotice({ tone: "error", title: "PDF Upload Failed", message });
    } finally {
      setLoading(false);
      e.target.value = "";
    }
  };

  const handleConfirmDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedReqId || !quoteDraft) return;
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/requisitions/${selectedReqId}/quotations/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          draftId: quoteDraft.draftId,
          supplierName: quoteDraft.supplierName,
          productName: quoteDraft.productName,
          quantity: Number(quoteDraft.quantity),
          unitPrice: Number(quoteDraft.unitPrice),
          totalPrice: Number(quoteDraft.totalPrice),
          deliveryDays: Number(quoteDraft.deliveryDays),
          paymentTerms: quoteDraft.paymentTerms,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: `Quotation Save Error (${res.status})`,
          message: data.message || data.error || JSON.stringify(data),
        });
        return;
      }
      setQuoteDraft(null);
      if (Array.isArray(data)) setQuotations(data as Quotation[]);
      await syncBackendState();
      await reloadSelectedQuotations(selectedReqId);
      setActionNotice({
        tone: "success",
        title: "Quotation Verified & Saved",
        message: `Saved supplier bid for PR #${selectedReqId} and updated AI ranking.`,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitForApproval = async (quotationId: number) => {
    if (!selectedReqId) return;
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(
        `${API_BASE}/requisitions/${selectedReqId}/submit-approval?quotationId=${quotationId}`,
        { method: "POST" }
      );
      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as { message?: string; error?: string };
        setActionNotice({
          tone: "error",
          title: "Approval Routing Error",
          message: err.message || err.error || `HTTP ${res.status}`,
        });
        return;
      }
      await syncBackendState();
      await reloadSelectedQuotations(selectedReqId);
      setActionNotice({
        tone: "success",
        title: "Routed for Purchase Approval",
        message: `PR #${selectedReqId} routed to Purchase Manager inbox.`,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleApprovePO = async (reqId: number) => {
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/requisitions/${reqId}/approve?approverId=3`, {
        method: "POST",
      });
      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as { message?: string; error?: string };
        setActionNotice({
          tone: "error",
          title: "Approval Error",
          message: err.message || err.error || `HTTP ${res.status}`,
        });
        return;
      }
      await syncBackendState();
      setActionNotice({
        tone: "success",
        title: "Purchase Order Approved & Issued",
        message: `PR #${reqId} approved and converted to Purchase Order.`,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleSimulateDelayWebhook = async (poNumber: string, isDuplicateTest: boolean) => {
    setLoading(true);
    setActionNotice(null);
    try {
      const eventId = nextDelayEventId(poNumber, isDuplicateTest);
      const res = await fetch(`${API_BASE}/webhooks/shipment`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_id: eventId,
          po_number: poNumber,
          status: "DELAYED",
          delay_days: 5,
          reason: "Port customs congestion & weather hold",
        }),
      });
      const data = (await res.json().catch(() => ({}))) as WebhookBannerData & {
        error?: string;
      };
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: "Webhook Error",
          message: data.message || data.error || `HTTP ${res.status}`,
        });
        return;
      }

      if (data.status === "DUPLICATE_IGNORED") {
        const nextCount = duplicateHits + 1;
        setDuplicateHits(nextCount);
        setWebhookBanner({
          ...data,
          message: `${data.message} (Blocked ${nextCount}x by Redis at ${getCurrentTimeLabel()})`,
        });
      } else {
        setDuplicateHits(0);
        setWebhookBanner(data);
      }
      await syncBackendState();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown network error";
      setActionNotice({ tone: "error", title: "Webhook Failed", message });
    } finally {
      setLoading(false);
    }
  };

  const handleThreeWayMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setActionNotice(null);
    try {
      const res = await fetch(`${API_BASE}/invoices/three-way-match`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(matchForm),
      });
      const data = (await res.json().catch(() => ({}))) as InvoiceRecord & {
        message?: string;
        error?: string;
      };
      if (!res.ok) {
        setActionNotice({
          tone: "error",
          title: "3-Way Match Error",
          message: data.message || data.error || `HTTP ${res.status}`,
        });
        return;
      }
      if (data.matchStatus === "MATCHED") {
        setForecastBanner(null);
      }
      await syncBackendState();
      setActionNotice({
        tone: data.matchStatus === "MATCHED" ? "success" : "info",
        title: `3-Way Match: ${data.matchStatus}`,
        message: `Processed ${matchForm.invoice_number} against ${matchForm.po_number}.`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown network error";
      setActionNotice({ tone: "error", title: "3-Way Match Failed", message });
    } finally {
      setLoading(false);
    }
  };

  const fc = forecastBanner?.forecast;

  const itemsBelowThreshold = inventory.filter(
    (item) =>
      typeof item.currentStock === "number" &&
      typeof item.reorderThreshold === "number" &&
      item.currentStock < item.reorderThreshold
  ).length;

  const pendingApprovalsCount = requisitions.filter((r) => r.status === "PENDING_APPROVAL").length;

  const getInventoryRowStatus = (item: InventoryItem) => {
    const isScannedItem = fc && fc.sku === item.sku;
    if (isScannedItem) {
      if (fc.stockout_risk) {
        return { label: "Reorder", className: "badge badge-danger" };
      }
      if (fc.forecast_source_type !== "trained_model_forecast") {
        return { label: "Fallback estimate", className: "badge badge-warning" };
      }
      return { label: "No action", className: "badge badge-success" };
    }

    if (item.currentStock < item.reorderThreshold) {
      return { label: "Reorder", className: "badge badge-danger" };
    }
    if (item.currentStock <= item.reorderThreshold * 1.25) {
      return { label: "Monitor", className: "badge badge-warning" };
    }
    return { label: "No action", className: "badge badge-success" };
  };

  const renderRequisitionDecisionAction = (r: PurchaseRequisition) => {
    if (r.status === "PENDING_APPROVAL") {
      return (
        <div className="action-group">
          <button
            type="button"
            disabled={loading}
            className="btn btn-success"
            onClick={() => handleApprovePO(r.id)}
          >
            Approve & Issue PO
          </button>
        </div>
      );
    }
    if (r.status === "CONVERTED_TO_PO") {
      return <span className="badge badge-info">PO Issued</span>;
    }
    if (r.status === "APPROVED") {
      return <span className="badge badge-success">Approved — Ready for PO</span>;
    }
    if (r.status === "REJECTED") {
      return <span className="badge badge-danger">Decision: Rejected</span>;
    }
    if (r.status === "QUOTES_RECEIVED") {
      return <span className="text-muted">Route quote in Tab 2</span>;
    }
    return <span className="text-muted">Awaiting quotes</span>;
  };

  const filterByDateRange = (points?: ProvenanceSeriesPoint[]): ProvenanceSeriesPoint[] => {
    if (!Array.isArray(points)) return [];
    return points.filter((pt) => {
      const d = String(pt.demand_date || "");
      if (movementFrom && d < movementFrom) return false;
      if (movementTo && d > movementTo) return false;
      return true;
    });
  };

  const realSeries = filterByDateRange(provenanceHistory?.series?.REAL_OPERATIONAL);
  const syntheticSeries = filterByDateRange(provenanceHistory?.series?.SYNTHETIC_DEMO);
  const manualTestSeries = filterByDateRange(provenanceHistory?.series?.MANUAL_TEST);
  const directIssueSeries = filterByDateRange(
    provenanceHistory?.demand_source_series?.DIRECT_PRODUCTION_ISSUE
  );
  const derivedBomSeries = filterByDateRange(
    provenanceHistory?.demand_source_series?.DERIVED_BOM_DEMAND
  );
  const hasRealHistory = Boolean(provenanceHistory?.has_real_operational_history);

  const selectedBomProduct =
    bomProducts.find((p) => p.productCode === bomForm.productCode) || null;

  const maxProvenanceUnits = Math.max(
    1,
    ...realSeries.map((p) => Number(p.daily_demand) || 0),
    ...syntheticSeries.map((p) => Number(p.daily_demand) || 0),
    ...manualTestSeries.map((p) => Number(p.daily_demand) || 0),
    ...directIssueSeries.map((p) => Number(p.daily_demand) || 0),
    ...derivedBomSeries.map((p) => Number(p.daily_demand) || 0)
  );

  const maxDailyDemand = demandHistory.reduce(
    (max, d) => Math.max(max, Number(d.productionIssuedUnits) || 0),
    0
  );

  const renderProvenanceSeriesBlock = (
    title: string,
    badgeText: string,
    badgeClass: string,
    barColor: string,
    points: ProvenanceSeriesPoint[],
    emptyText: string
  ) => (
    <div className="series-card">
      <div className="series-card-header">
        <span className="series-card-title">{title}</span>
        <span className={`badge ${badgeClass}`}>{badgeText}</span>
      </div>
      {points.length === 0 ? (
        <p className="empty-state-text">{emptyText}</p>
      ) : (
        <div className="series-scroll">
          {points.map((pt) => {
            const val = Number(pt.daily_demand) || 0;
            const pct = Math.max(6, Math.round((val / maxProvenanceUnits) * 100));
            return (
              <div
                key={`${badgeText}-${pt.data_provenance || "src"}-${pt.demand_date}`}
                className="series-row"
              >
                <span className="series-date">{pt.demand_date}</span>
                <div className="series-track">
                  <div className="series-fill" style={{ width: `${pct}%`, background: barColor }} />
                </div>
                <span className="series-value">
                  {val} units ({pt.issue_event_count}x)
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );

  const qtyNum = quoteDraft ? Number(quoteDraft.quantity) : NaN;
  const priceNum = quoteDraft ? Number(quoteDraft.unitPrice) : NaN;
  const totalNum = quoteDraft ? Number(quoteDraft.totalPrice) : NaN;
  const hasMathInputs =
    quoteDraft && !Number.isNaN(qtyNum) && !Number.isNaN(priceNum) && qtyNum > 0 && priceNum > 0;
  const computedTotal = hasMathInputs ? Number((qtyNum * priceNum).toFixed(2)) : null;
  const mathMismatch =
    quoteDraft &&
    computedTotal !== null &&
    !Number.isNaN(totalNum) &&
    Math.abs(computedTotal - totalNum) > 0.05;

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <span className="app-header-eyebrow">ABC Electronics • Procurement & Inventory Control Tower</span>
          <h1 className="app-title">ProcureAI — Inventory Ledger & Supply Operations</h1>
          <p className="app-subtitle">
            Append-Only Ledger & Provenance Audit • Human-Reviewed Reordering • Groq PDF Quote Extraction & 3-Way Match
          </p>
        </div>
        <div className="header-actions">
          <span className="sync-meta-pill" role="status">
            <span
              className={`sync-dot ${
                loadError ? "sync-dot--error" : refreshing ? "sync-dot--busy" : ""
              }`}
              aria-hidden="true"
            />
            {loadError
              ? "Backend offline"
              : refreshing
              ? "Syncing..."
              : lastSyncedAt
              ? `Synced ${lastSyncedAt}`
              : "Connected"}
          </span>
          <button
            type="button"
            onClick={() => void syncBackendState()}
            disabled={refreshing || loading}
            className="btn btn-header"
          >
            <RefreshCw
              size={15}
              className={refreshing ? "icon-spin" : undefined}
              aria-hidden="true"
            />
            <span>{refreshing ? "Syncing..." : "Sync State"}</span>
          </button>
        </div>
      </header>

      {/* Role-Based Workflow Navigation */}
      <nav className="workflow-nav" aria-label="Procurement workflow roles">
        <button
          type="button"
          className={`nav-tab ${activeTab === "INVENTORY" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("INVENTORY")}
          aria-current={activeTab === "INVENTORY" ? "page" : undefined}
        >
          <span className="nav-tab-main">
            <Package size={16} aria-hidden="true" />
            <span>1. Inventory & Provenance</span>
          </span>
          <span className="nav-tab-count">{inventory.length}</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "PROCUREMENT" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("PROCUREMENT")}
          aria-current={activeTab === "PROCUREMENT" ? "page" : undefined}
        >
          <span className="nav-tab-main">
            <FileText size={16} aria-hidden="true" />
            <span>2. Procurement Quotes</span>
          </span>
          <span className="nav-tab-count">{requisitions.length}</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "MANAGER" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("MANAGER")}
          aria-current={activeTab === "MANAGER" ? "page" : undefined}
        >
          <span className="nav-tab-main">
            <CheckCircle2 size={16} aria-hidden="true" />
            <span>3. Manager Approvals</span>
          </span>
          <span className="nav-tab-count">{pendingApprovalsCount}</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "FINANCE" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("FINANCE")}
          aria-current={activeTab === "FINANCE" ? "page" : undefined}
        >
          <span className="nav-tab-main">
            <Truck size={16} aria-hidden="true" />
            <span>4. Logistics & 3-Way Match</span>
          </span>
          <span className="nav-tab-count">{purchaseOrders.length}</span>
        </button>
      </nav>

      {loadError && (
        <div className="feedback-banner feedback-banner--error" role="alert">
          <div className="feedback-banner-content">
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            <div>
              <strong>Backend Connection Error:</strong> {loadError}
            </div>
          </div>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void syncBackendState()}
            disabled={refreshing}
          >
            Retry
          </button>
        </div>
      )}

      {actionNotice && (
        <div
          className={`feedback-banner feedback-banner--${actionNotice.tone}`}
          role={actionNotice.tone === "error" ? "alert" : "status"}
          aria-live="polite"
        >
          <div className="feedback-banner-content">
            {actionNotice.tone === "error" ? (
              <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            ) : actionNotice.tone === "success" ? (
              <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            ) : (
              <Info size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            )}
            <div>
              <strong>{actionNotice.title}:</strong> {actionNotice.message}
            </div>
          </div>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setActionNotice(null)}
            aria-label="Dismiss notification"
          >
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      )}

      {loading && (
        <div className="loading-banner" role="status" aria-live="polite">
          <RefreshCw size={15} className="icon-spin" aria-hidden="true" />
          <span>Processing backend / AI workflow request...</span>
        </div>
      )}

      {/* TAB 1: INVENTORY MANAGER */}
      {activeTab === "INVENTORY" && (
        <div className="section-stack">
          {/* Quick Section Jump Navigation */}
          <div className="section-jump-nav" aria-label="Inventory dashboard sections">
            <span className="section-eyebrow" style={{ marginBottom: 0 }}>
              Jump to section
            </span>
            <div className="section-jump-links">
              <a href="#section-inventory" className="jump-link">
                <Package size={13} aria-hidden="true" /> SKU Inventory
              </a>
              <a href="#section-demand" className="jump-link">
                <BarChart3 size={13} aria-hidden="true" /> Provenance & Demand
              </a>
              <a href="#section-ledger" className="jump-link">
                <History size={13} aria-hidden="true" /> Audit Ledger
              </a>
              <a href="#section-bom" className="jump-link">
                <Layers size={13} aria-hidden="true" /> BOM Demo Sandbox
              </a>
            </div>
          </div>

          {/* SECTION 1: EXECUTIVE INVENTORY OVERVIEW & REORDER TABLE */}
          <section
            id="section-inventory"
            className="surface-card"
            aria-labelledby="inventory-heading"
          >
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Operational Inventory Overview</span>
                <h2 id="inventory-heading" className="section-title">
                  Warehouse Component Stock & Reorder Planning
                </h2>
                <p className="section-desc">
                  Monitor component stock against reorder thresholds, run stockout scans, and review transparent safety-stock rules before approving requisitions.
                </p>
              </div>
              <span className="badge badge-neutral">Human Approval Required</span>
            </div>

            <div
              className={`governance-strip ${hasRealHistory ? "governance-strip--real" : ""}`}
              role="note"
            >
              <div className="governance-strip-body">
                {hasRealHistory ? (
                  <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                ) : (
                  <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                )}
                <div>
                  <strong>
                    {hasRealHistory
                      ? `REAL_OPERATIONAL history active for ${movementSku}`
                      : "Data Governance Gate Active — 0 REAL_OPERATIONAL Factory History"}
                  </strong>
                  <div style={{ marginTop: 2 }}>
                    {hasRealHistory
                      ? "Verified factory consumption dates exist for this SKU. Synthetic, manual test, and BOM demo rows remain strictly separated below."
                      : "Synthetic demo, manual QA test, and derived BOM work-order entries are NOT real factory usage. Neither external DataCo experiments nor synthetic/manual series drive live ML reordering."}
                  </div>
                </div>
              </div>
              <span className={`badge ${hasRealHistory ? "badge-prov-real" : "badge-warning"}`}>
                {hasRealHistory ? "REAL_OPERATIONAL Present" : "Training Gated • Demo/Baseline Mode"}
              </span>
            </div>

            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="kpi-label">Tracked Inventory SKUs</div>
                <div className="kpi-value">{inventory.length}</div>
                <div className="kpi-meta">Active warehouse components</div>
              </div>
              <div className={`kpi-card ${itemsBelowThreshold > 0 ? "kpi-card--alert" : ""}`}>
                <div className="kpi-label">Below Reorder Threshold</div>
                <div className={`kpi-value ${itemsBelowThreshold > 0 ? "text-danger" : ""}`}>
                  {itemsBelowThreshold}
                </div>
                <div className="kpi-meta">Current stock &lt; threshold</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Real Operational Days ({movementSku || "SKU"})</div>
                <div className="kpi-value">{realSeries.length}</div>
                <div className="kpi-meta">
                  {hasRealHistory
                    ? "Verified REAL_OPERATIONAL days"
                    : "0 real rows — demo/test excluded"}
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Reorder Scan Status</div>
                <div className="kpi-value kpi-value--compact">
                  {loading
                    ? "Scanning..."
                    : fc
                    ? fc.stockout_risk
                      ? "Reorder Triggered"
                      : "Within Buffer"
                    : "Ready"}
                </div>
                <div className="kpi-meta">
                  {fc
                    ? `${fc.sku} (${
                        fc.forecast_source_type === "trained_model_forecast"
                          ? "Trained Model"
                          : "Fallback Baseline"
                      })`
                    : "Run scan on any SKU row"}
                </div>
              </div>
            </div>

            {fc && (
              <div
                role="region"
                aria-label="Forecast and reorder detail panel"
                className={`forecast-panel ${
                  fc.stockout_risk ? "forecast-panel--risk" : "forecast-panel--safe"
                }`}
              >
                <div className="forecast-panel-header">
                  <div className="forecast-panel-title">
                    <Sparkles size={16} aria-hidden="true" />
                    <span>Reorder Planning Scan ({fc.sku})</span>
                    <span
                      className={`badge ${
                        fc.forecast_source_type === "trained_model_forecast"
                          ? "badge-info"
                          : "badge-warning"
                      }`}
                    >
                      {fc.forecast_source_type === "trained_model_forecast"
                        ? "Trained Model Forecast"
                        : "Fallback / Demo Baseline Estimate"}
                    </span>
                    <span
                      className={`badge ${
                        fc.stockout_risk ? "badge-danger" : "badge-success"
                      }`}
                    >
                      {fc.stockout_risk ? "Reorder Recommended" : "No Reorder Needed"}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setForecastBanner(null)}
                    className="btn btn-ghost"
                  >
                    Dismiss
                  </button>
                </div>

                <p className="forecast-explanation">{fc.explanation}</p>

                {fc.sku_supported_in_model === false && (
                  <div className="warning-callout" role="alert">
                    <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                    <div>
                      <strong>Unsupported SKU in Model:</strong> <code>{fc.sku}</code> is not calibrated
                      by an operational SKU model; reorder numbers use baseline fallback rules.
                    </div>
                  </div>
                )}

                <div className="metrics-grid">
                  <div className="metric-tile">
                    <div className="metric-label">Current Stock</div>
                    <div className="metric-value">{fc.current_stock} units</div>
                    <div className="metric-sub">On-hand warehouse inventory</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-label">Estimated Daily Usage</div>
                    <div className="metric-value">{fc.predicted_daily_demand} / day</div>
                    <div className="metric-sub">Method: {fc.forecast_method || "baseline_estimate"}</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-label">Est. Days Remaining</div>
                    <div className="metric-value">
                      {fc.estimated_days_until_stockout !== null &&
                      fc.estimated_days_until_stockout !== undefined
                        ? `${fc.estimated_days_until_stockout} days`
                        : "Not available (0 demand)"}
                    </div>
                    <div className="metric-sub">Current stock / daily demand</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-label">Lead-Time Demand & Safety Stock</div>
                    <div className="metric-value">
                      {fc.expected_demand_during_lead_time} + {fc.safety_stock} units
                    </div>
                    <div className="metric-sub">
                      {fc.supplier_lead_time_days}d lead time + buffer
                    </div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-label">Reorder Point (ROP)</div>
                    <div className="metric-value">{fc.reorder_point} units</div>
                    <div className="metric-sub">
                      {fc.at_or_below_reorder_point ? "At or below ROP" : "Above ROP"}
                    </div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-label">Recommended Order Qty</div>
                    <div className="metric-value">{fc.recommended_reorder_quantity} units</div>
                    <div className="metric-sub">
                      Target ({fc.target_coverage_days}d): {fc.target_stock_level} | Base:{" "}
                      {fc.base_order_quantity} | CI:{" "}
                      {fc.confidence_interval_status === "not_available"
                        ? "Not available"
                        : fc.confidence_interval_status || "Not available"}
                    </div>
                  </div>
                </div>

                <div className="forecast-notes">
                  {fc.safety_stock_basis && (
                    <div>
                      <strong>Safety Stock Basis:</strong> {fc.safety_stock_basis}
                    </div>
                  )}

                  {Array.isArray(fc.ordering_adjustments_applied) &&
                    fc.ordering_adjustments_applied.length > 0 && (
                      <div style={{ marginTop: 4 }}>
                        <strong>Order Quantity Adjustments:</strong>{" "}
                        {fc.ordering_adjustments_applied.join(" ")}
                      </div>
                    )}

                  {Array.isArray(fc.assumptions_and_warnings) &&
                    fc.assumptions_and_warnings.length > 0 && (
                      <ul>
                        {fc.assumptions_and_warnings.map((note, i) => (
                          <li key={i}>{note}</li>
                        ))}
                      </ul>
                    )}
                </div>

                {forecastBanner?.auto_requisition_created && (
                  <div className="requisition-callout">
                    Draft Requisition #{forecastBanner.requisition?.id} created (Status:{" "}
                    {forecastBanner.requisition?.status}, Routed to:{" "}
                    {forecastBanner.requisition?.requiredApproverRole}) — review quotes & approve manually before any PO is sent.
                  </div>
                )}
              </div>
            )}

            <div className="table-wrap table-wrap--scrollable">
              {initialLoading ? (
                <div className="skeleton-stack" role="status" aria-label="Loading inventory">
                  <div className="skeleton-line" style={{ width: "45%" }} />
                  <div className="skeleton-line" style={{ width: "85%" }} />
                  <div className="skeleton-line" style={{ width: "75%" }} />
                </div>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>SKU</th>
                      <th>Component</th>
                      <th>Current Stock</th>
                      <th>Reorder Threshold</th>
                      <th>Avg Daily Usage</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inventory.length === 0 ? (
                      <tr>
                        <td colSpan={7} style={{ textAlign: "center", padding: 24 }} className="text-muted">
                          No inventory items loaded. Click <strong>Sync State</strong> to refresh from the backend.
                        </td>
                      </tr>
                    ) : (
                      inventory.map((item) => {
                        const low = item.currentStock < item.reorderThreshold;
                        const isSelected = item.sku === movementSku;
                        const statusBadge = getInventoryRowStatus(item);
                        return (
                          <tr key={item.id} className={isSelected ? "row-highlight" : undefined}>
                            <td>
                              <code>{item.sku}</code>
                            </td>
                            <td style={{ fontWeight: 600 }}>{item.name}</td>
                            <td className={`num ${low ? "text-danger" : "text-success"}`} style={{ fontWeight: 700 }}>
                              {item.currentStock} units{" "}
                              {low && (
                                <AlertTriangle
                                  size={14}
                                  style={{ verticalAlign: "text-bottom" }}
                                  aria-label="Below reorder threshold"
                                />
                              )}
                            </td>
                            <td className="num">{item.reorderThreshold} units</td>
                            <td className="num">{item.avgDailyConsumption} / day</td>
                            <td>
                              <span className={statusBadge.className}>{statusBadge.label}</span>
                            </td>
                            <td>
                              <div className="action-group">
                                <button
                                  type="button"
                                  disabled={loading}
                                  className="btn btn-primary"
                                  onClick={() => void handleRunForecast(item.sku)}
                                >
                                  Run Stockout Scan
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary"
                                  onClick={() => {
                                    setMovementSku(item.sku);
                                    document.getElementById("section-demand")?.scrollIntoView({
                                      behavior: "smooth",
                                    });
                                  }}
                                >
                                  {isSelected ? "Selected" : "Inspect SKU"}
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              )}
            </div>
          </section>

          {/* SECTION 2: DEMAND HISTORY BY PROVENANCE & DEMAND SOURCE */}
          <section
            id="section-demand"
            className="surface-card"
            aria-labelledby="demand-history-heading"
          >
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Provenance-Isolated Historical Usage</span>
                <h2 id="demand-history-heading" className="section-title">
                  <BarChart3 size={18} aria-hidden="true" />
                  <span>Daily Production Demand by Provenance & Demand Source ({movementSku || "Select SKU"})</span>
                </h2>
                <p className="section-desc">
                  Historical ledger issues only — never combined into an unlabeled series and never treated as live forecast or factory validation unless marked <code>REAL_OPERATIONAL</code>.
                </p>
              </div>
              <div className="action-group">
                <span className="badge badge-prov-real">REAL_OPERATIONAL</span>
                <span className="badge badge-prov-synthetic">SYNTHETIC_DEMO</span>
                <span className="badge badge-prov-manual">MANUAL_TEST</span>
                <span className="badge badge-source-direct">DIRECT_PRODUCTION_ISSUE</span>
                <span className="badge badge-source-bom">DERIVED_BOM_DEMAND</span>
              </div>
            </div>

            {provenanceError && (
              <div className="alert-banner alert-banner--warning" role="status">
                <strong>Fallback Display Notice:</strong> {provenanceError}
              </div>
            )}

            {historyLoading ? (
              <div className="skeleton-stack" role="status" aria-label="Loading demand history">
                <div className="skeleton-line" style={{ width: "55%" }} />
                <div className="skeleton-line" style={{ width: "90%" }} />
              </div>
            ) : provenanceHistory ? (
              <div>
                {/* Real Operational History kept visually separate */}
                <div className="provenance-real-panel">
                  <div className="series-card-header">
                    <div>
                      <span className="series-card-title">
                        Live Factory History — <code>REAL_OPERATIONAL</code>
                      </span>
                      <p className="empty-state-text">
                        Only verified genuine factory consumption appears here and qualifies for production model training.
                      </p>
                    </div>
                    <span className="badge badge-prov-real">REAL_OPERATIONAL</span>
                  </div>
                  {realSeries.length === 0 ? (
                    <div className="warning-callout" role="status" style={{ marginBottom: 0 }}>
                      <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                      <div>
                        <strong>0 REAL_OPERATIONAL rows recorded</strong> for <code>{movementSku || "this SKU"}</code>.
                        Synthetic demo, manual QA tests, and derived BOM work orders below are excluded from real factory demand.
                      </div>
                    </div>
                  ) : (
                    <div className="series-scroll">
                      {realSeries.map((pt) => {
                        const val = Number(pt.daily_demand) || 0;
                        const pct = Math.max(6, Math.round((val / maxProvenanceUnits) * 100));
                        return (
                          <div key={`real-${pt.demand_date}`} className="series-row">
                            <span className="series-date">{pt.demand_date}</span>
                            <div className="series-track">
                              <div
                                className="series-fill"
                                style={{ width: `${pct}%`, background: "#059669" }}
                              />
                            </div>
                            <span className="series-value">
                              {val} units ({pt.issue_event_count}x)
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Non-Real / Demo & Audit Sandbox Series */}
                <div className="provenance-sandbox-panel">
                  <div className="provenance-sandbox-header">
                    <div>
                      <strong style={{ fontSize: 13.5 }}>
                        Non-Real / Demo, QA Audit & Source Breakdown (Not Real Factory History)
                      </strong>
                      <p className="empty-state-text">
                        Separated from live operational metrics; never used as a forecast or live reorder recommendation.
                      </p>
                    </div>
                    <span className="badge badge-warning">Non-Operational / Demo Only</span>
                  </div>

                  <div className="provenance-grid">
                    {renderProvenanceSeriesBlock(
                      "Synthetic Demo Series",
                      "SYNTHETIC_DEMO",
                      "badge-prov-synthetic",
                      "#2563eb",
                      syntheticSeries,
                      "No SYNTHETIC_DEMO production issues for this SKU in the selected range."
                    )}
                    {renderProvenanceSeriesBlock(
                      "Manual QA / Test Series",
                      "MANUAL_TEST",
                      "badge-prov-manual",
                      "#d97706",
                      manualTestSeries,
                      "No MANUAL_TEST production issues for this SKU in the selected range."
                    )}
                    {renderProvenanceSeriesBlock(
                      "Direct Issues (All Provenances)",
                      "DIRECT_PRODUCTION_ISSUE",
                      "badge-source-direct",
                      "#475569",
                      directIssueSeries,
                      "No DIRECT_PRODUCTION_ISSUE records for this SKU in the selected range."
                    )}
                    {renderProvenanceSeriesBlock(
                      "Derived BOM Expansion (Demo)",
                      "DERIVED_BOM_DEMAND",
                      "badge-source-bom",
                      "#7c3aed",
                      derivedBomSeries,
                      "No DERIVED_BOM_DEMAND records for this SKU in the selected range."
                    )}
                  </div>

                  {Array.isArray(provenanceHistory.notices) &&
                    provenanceHistory.notices.length > 0 && (
                      <ul className="notice-list">
                        {provenanceHistory.notices.map((notice, idx) => (
                          <li key={idx}>{notice}</li>
                        ))}
                      </ul>
                    )}
                </div>
              </div>
            ) : demandHistory.length === 0 ? (
              <div className="empty-state-box" role="status">
                <Info size={18} style={{ color: "#475569", flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                <div>
                  <p className="empty-state-title">No real operational history yet</p>
                  <p className="empty-state-text">
                    0 verified <code>REAL_OPERATIONAL</code> <code>DIRECT_PRODUCTION_ISSUE</code> records found for{" "}
                    <code>{movementSku || "this SKU"}</code> in the selected date range.
                  </p>
                </div>
              </div>
            ) : (
              <div className="series-card">
                <div className="series-card-header">
                  <span className="series-card-title">Verified Real Operational Direct Issues (Java Endpoint)</span>
                  <span className="badge badge-prov-real">REAL_OPERATIONAL</span>
                </div>
                <div className="series-scroll">
                  {demandHistory.map((pt) => {
                    const pct =
                      maxDailyDemand > 0
                        ? Math.max(6, Math.round((pt.productionIssuedUnits / maxDailyDemand) * 100))
                        : 0;
                    return (
                      <div key={pt.date} className="series-row">
                        <span className="series-date">{pt.date}</span>
                        <div className="series-track">
                          <div className="series-fill" style={{ width: `${pct}%`, background: "#059669" }} />
                        </div>
                        <span className="series-value">
                          {pt.productionIssuedUnits} units ({pt.movementCount}x)
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </section>

          {/* SECTION 3: MOVEMENT HISTORY AUDIT LEDGER & MANUAL RECORD FORM */}
          <section
            id="section-ledger"
            className="surface-card"
            aria-labelledby="movements-heading"
          >
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Append-Only Audit Trail</span>
                <h2 id="movements-heading" className="section-title">
                  <History size={18} aria-hidden="true" />
                  <span>Inventory Movement History & Audit Ledger</span>
                </h2>
                <p className="section-desc">
                  Immutable ledger tracking receipts, production issues, damage adjustments, and cycle corrections with event dates, provenance tags, and demand-source labels.
                </p>
              </div>
            </div>

            <div className="toolbar">
              <label className="inline-field">
                <span>SKU:</span>
                <select
                  value={movementSku}
                  onChange={(e) => setMovementSku(e.target.value)}
                  className="form-control"
                  disabled={inventory.length === 0}
                >
                  {inventory.map((item) => (
                    <option key={item.sku} value={item.sku}>
                      {item.sku} — {item.name} ({item.currentStock} units)
                    </option>
                  ))}
                </select>
              </label>

              <label className="inline-field">
                <span>From:</span>
                <input
                  type="date"
                  className="form-control"
                  value={movementFrom}
                  onChange={(e) => setMovementFrom(e.target.value)}
                />
              </label>

              <label className="inline-field">
                <span>To:</span>
                <input
                  type="date"
                  className="form-control"
                  value={movementTo}
                  onChange={(e) => setMovementTo(e.target.value)}
                />
              </label>

              <button
                type="button"
                className="btn btn-ghost"
                disabled={!movementFrom && !movementTo}
                onClick={() => {
                  setMovementFrom("");
                  setMovementTo("");
                }}
              >
                Clear Dates
              </button>
            </div>

            <form onSubmit={handleRecordMovement} className="sub-panel">
              <div className="series-card-header" style={{ marginBottom: 12 }}>
                <div>
                  <h3 className="section-title" style={{ fontSize: 15 }}>
                    Record Stock Movement ({movementSku || "Select SKU"})
                  </h3>
                  <span className="field-hint">
                    Manual browser entries are restricted to <code>MANUAL_TEST</code> or{" "}
                    <code>SYNTHETIC_DEMO</code> (<code>REAL_OPERATIONAL</code> cannot be self-declared here).
                  </span>
                </div>
                <span className="badge badge-prov-manual">Non-Operational Form</span>
              </div>

              <div className="form-grid">
                <label className="field-label">
                  <span>Movement Type</span>
                  <select
                    className="form-control"
                    disabled={loading}
                    value={movementForm.movementType}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, movementType: e.target.value })
                    }
                  >
                    <option value="PRODUCTION_ISSUE">Production issue (Decreases)</option>
                    <option value="SUPPLIER_RECEIPT">Supplier receipt (Increases)</option>
                    <option value="DAMAGE_ADJUSTMENT">Damage adjustment (Decreases)</option>
                    <option value="CYCLE_ADJUSTMENT">Cycle adjustment (+ / - delta)</option>
                  </select>
                </label>

                <label className="field-label">
                  <span>
                    {movementForm.movementType === "CYCLE_ADJUSTMENT"
                      ? "Quantity Delta (+ or -) *"
                      : "Quantity (units) *"}
                  </span>
                  <input
                    type="number"
                    required
                    disabled={loading}
                    min={movementForm.movementType === "CYCLE_ADJUSTMENT" ? undefined : 1}
                    className="form-control"
                    value={movementForm.quantity}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, quantity: Number(e.target.value) })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>Reference Code</span>
                  <input
                    className="form-control"
                    disabled={loading}
                    placeholder="e.g., PROD-WO-2026-001 or PO-2026-0005"
                    value={movementForm.referenceCode}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, referenceCode: e.target.value })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>
                    {movementForm.movementType === "CYCLE_ADJUSTMENT"
                      ? "Reason / Audit Note *"
                      : "Reason / Audit Note"}
                  </span>
                  <input
                    className="form-control"
                    disabled={loading}
                    required={movementForm.movementType === "CYCLE_ADJUSTMENT"}
                    placeholder={
                      movementForm.movementType === "CYCLE_ADJUSTMENT"
                        ? "Required reason for cycle count adjustment"
                        : "Why stock changed or QA note"
                    }
                    value={movementForm.reason}
                    onChange={(e) => setMovementForm({ ...movementForm, reason: e.target.value })}
                  />
                </label>

                <label className="field-label">
                  <span>Event Date *</span>
                  <input
                    type="date"
                    required
                    disabled={loading}
                    max={getLocalTodayDate()}
                    className="form-control"
                    value={movementForm.movementDate}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, movementDate: e.target.value })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>Data Provenance *</span>
                  <select
                    className="form-control"
                    disabled={loading}
                    value={movementForm.dataProvenance}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, dataProvenance: e.target.value })
                    }
                  >
                    <option value="MANUAL_TEST">MANUAL_TEST (Test / QA / Manual entry)</option>
                    <option value="SYNTHETIC_DEMO">SYNTHETIC_DEMO (Synthetic demo data)</option>
                  </select>
                </label>
              </div>

              <div className="action-group" style={{ marginTop: 12 }}>
                <button
                  type="submit"
                  disabled={loading || !movementSku}
                  className="btn btn-primary"
                >
                  {loading ? "Recording..." : "Record Movement"}
                </button>
              </div>
            </form>

            <div className="table-wrap table-wrap--scrollable">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Event Date</th>
                    <th>SKU</th>
                    <th>Movement</th>
                    <th>Provenance</th>
                    <th>Demand Source</th>
                    <th>Quantity</th>
                    <th>Stock After</th>
                    <th>Reference</th>
                    <th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {historyLoading ? (
                    <tr>
                      <td colSpan={9} style={{ textAlign: "center", padding: 24 }} className="text-muted">
                        Loading movement ledger for <code>{movementSku}</code>...
                      </td>
                    </tr>
                  ) : movements.length === 0 ? (
                    <tr>
                      <td colSpan={9} style={{ textAlign: "center", padding: 24 }} className="text-muted">
                        No movement history found for <code>{movementSku || "this SKU"}</code>.
                      </td>
                    </tr>
                  ) : (
                    movements.map((m) => {
                      const delta = Number(m.quantityDelta) || 0;
                      const formattedCreated = m.createdAt
                        ? String(m.createdAt).replace("T", " ").slice(0, 16)
                        : "-";
                      const eventDateLabel = m.movementDate
                        ? String(m.movementDate).slice(0, 10)
                        : formattedCreated;
                      const provMeta = getProvenanceBadgeMeta(m.dataProvenance);
                      const sourceMeta = getDemandSourceBadgeMeta(m.demandSource);
                      return (
                        <tr key={m.id}>
                          <td className="num" title={`Entered: ${formattedCreated}`}>
                            {eventDateLabel}
                          </td>
                          <td>
                            <code>{m.sku}</code>
                          </td>
                          <td style={{ fontWeight: 600 }}>
                            {formatMovementTypeLabel(m.movementType)}
                          </td>
                          <td>
                            <span className={provMeta.className}>{provMeta.label}</span>
                          </td>
                          <td>
                            {sourceMeta ? (
                              <span className={sourceMeta.className}>{sourceMeta.label}</span>
                            ) : (
                              <span className="text-muted">—</span>
                            )}
                          </td>
                          <td
                            className={`num ${delta >= 0 ? "text-success" : "text-danger"}`}
                            style={{ fontWeight: 700 }}
                          >
                            {delta > 0 ? `+${delta}` : delta}
                          </td>
                          <td className="num" style={{ fontWeight: 700 }}>
                            {m.stockAfter}
                          </td>
                          <td>{m.referenceCode || "—"}</td>
                          <td className="cell-note">{m.reason || "—"}</td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* SECTION 4: DEMO BOM EXPANSION SANDBOX */}
          <section
            id="section-bom"
            className="surface-card surface-card--sandbox"
            aria-labelledby="bom-heading"
          >
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Non-Operational Simulation Sandbox</span>
                <h2 id="bom-heading" className="section-title">
                  <Layers size={18} aria-hidden="true" />
                  <span>Demo Work Order → BOM Expansion → Derived Component Demand</span>
                </h2>
                <p className="section-desc">
                  Simulates deriving component consumption from finished-assembly work orders (<code>DERIVED_BOM_DEMAND</code>). Output rows are tagged demo/test only and excluded from <code>REAL_OPERATIONAL</code> exports and live reorder ML artifacts.
                </p>
              </div>
              <div className="action-group">
                <span className="badge badge-source-bom">DERIVED_BOM_DEMAND</span>
                <span className="badge badge-prov-synthetic">SYNTHETIC_DEMO / MANUAL_TEST</span>
              </div>
            </div>

            <form onSubmit={handleExpandBomWorkOrder} className="sub-panel">
              <div className="form-grid">
                <label className="field-label">
                  <span>Work Order Code *</span>
                  <input
                    required
                    disabled={loading}
                    className="form-control"
                    value={bomForm.workOrderCode}
                    onChange={(e) => setBomForm({ ...bomForm, workOrderCode: e.target.value })}
                  />
                </label>

                <label className="field-label">
                  <span>Demo Assembly (BOM) *</span>
                  <select
                    className="form-control"
                    disabled={loading || bomProducts.length === 0}
                    value={bomForm.productCode}
                    onChange={(e) => setBomForm({ ...bomForm, productCode: e.target.value })}
                  >
                    {bomProducts.length === 0 ? (
                      <option value="">No BOM assemblies loaded</option>
                    ) : (
                      bomProducts.map((p) => (
                        <option key={p.productCode} value={p.productCode}>
                          {p.productCode} — {p.productName}
                        </option>
                      ))
                    )}
                  </select>
                </label>

                <label className="field-label">
                  <span>Finished Units *</span>
                  <input
                    type="number"
                    min={1}
                    required
                    disabled={loading}
                    className="form-control"
                    value={bomForm.finishedQuantity}
                    onChange={(e) =>
                      setBomForm({ ...bomForm, finishedQuantity: Number(e.target.value) })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>Work Order Date *</span>
                  <input
                    type="date"
                    required
                    disabled={loading}
                    max={getLocalTodayDate()}
                    className="form-control"
                    value={bomForm.workOrderDate}
                    onChange={(e) => setBomForm({ ...bomForm, workOrderDate: e.target.value })}
                  />
                </label>

                <label className="field-label">
                  <span>Demo Provenance (Never REAL_OPERATIONAL)</span>
                  <select
                    className="form-control"
                    disabled={loading}
                    value={bomForm.dataProvenance}
                    onChange={(e) => setBomForm({ ...bomForm, dataProvenance: e.target.value })}
                  >
                    <option value="SYNTHETIC_DEMO">SYNTHETIC_DEMO</option>
                    <option value="MANUAL_TEST">MANUAL_TEST</option>
                  </select>
                </label>

                <label className="field-label">
                  <span>Notes</span>
                  <input
                    className="form-control"
                    disabled={loading}
                    placeholder="Optional demo work order note"
                    value={bomForm.notes}
                    onChange={(e) => setBomForm({ ...bomForm, notes: e.target.value })}
                  />
                </label>
              </div>

              {selectedBomProduct && (
                <div className="bom-preview-box">
                  <strong>BOM Expansion Preview ({bomForm.finishedQuantity || 0} units):</strong>{" "}
                  {selectedBomProduct.components
                    ?.map(
                      (c) =>
                        `${c.componentSku}: ${c.quantityPerUnit} × ${bomForm.finishedQuantity || 0} = ${
                          (Number(c.quantityPerUnit) || 0) * (Number(bomForm.finishedQuantity) || 0)
                        } units (avail ${c.currentStock})`
                    )
                    .join(" | ")}
                </div>
              )}

              <div className="action-group" style={{ marginTop: 12 }}>
                <button
                  type="submit"
                  disabled={loading || bomProducts.length === 0}
                  className="btn btn-primary"
                >
                  {loading ? "Expanding..." : "Expand Work Order & Post DERIVED_BOM_DEMAND"}
                </button>
              </div>
            </form>

            {bomExpansionResult && (
              <div style={{ marginBottom: 16 }}>
                <div className="series-card-header" style={{ marginBottom: 8 }}>
                  <strong style={{ fontSize: 13.5 }}>
                    Expanded {bomExpansionResult.workOrderCode} ({bomExpansionResult.finishedQuantity} ×{" "}
                    {bomExpansionResult.productCode})
                  </strong>
                  <div className="action-group">
                    <span className="badge badge-source-bom">{bomExpansionResult.demandSource}</span>
                    <span className={getProvenanceBadgeMeta(bomExpansionResult.dataProvenance).className}>
                      {bomExpansionResult.dataProvenance}
                    </span>
                  </div>
                </div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Component SKU</th>
                        <th>BOM Qty/Unit</th>
                        <th>Derived Demand</th>
                        <th>Stock Before → After</th>
                        <th>Ledger Movement</th>
                        <th>Reorder Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bomExpansionResult.lines?.map((ln) => (
                        <tr key={ln.componentSku}>
                          <td>
                            <code>{ln.componentSku}</code>
                          </td>
                          <td className="num">{ln.quantityPerUnit}</td>
                          <td className="num text-danger" style={{ fontWeight: 700 }}>
                            -{ln.derivedQuantity}
                          </td>
                          <td className="num">
                            {ln.stockBefore} → <strong>{ln.stockAfter}</strong>
                          </td>
                          <td>
                            #{ln.movementId} (<code>{ln.demandSource}</code> / <code>{ln.dataProvenance}</code>)
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                ln.belowReorderThreshold ? "badge-danger" : "badge-success"
                              }`}
                            >
                              {ln.belowReorderThreshold
                                ? `Below threshold (${ln.stockAfter} < ${ln.reorderThreshold})`
                                : `OK (${ln.stockAfter} >= ${ln.reorderThreshold})`}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {bomWorkOrders.length === 0 ? (
              <div className="empty-state-box">
                <Info size={18} style={{ color: "#475569", flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                <div>
                  <p className="empty-state-title">No demo work orders expanded yet</p>
                  <p className="empty-state-text">
                    Submit the demo BOM form above to trace work-order expansion into component ledger rows.
                  </p>
                </div>
              </div>
            ) : (
              <div className="table-wrap table-wrap--scrollable">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Work Order</th>
                      <th>Assembly</th>
                      <th>Finished Qty</th>
                      <th>Date</th>
                      <th>Provenance</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bomWorkOrders.map((wo) => (
                      <tr key={wo.id}>
                        <td>
                          <strong>{wo.workOrderCode}</strong>
                        </td>
                        <td>
                          <code>{wo.bomProduct?.productCode}</code>
                        </td>
                        <td className="num">{wo.finishedQuantity}</td>
                        <td className="num">{wo.workOrderDate}</td>
                        <td>
                          <span className={getProvenanceBadgeMeta(wo.dataProvenance).className}>
                            {wo.dataProvenance}
                          </span>
                        </td>
                        <td className="cell-note">{wo.notes || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 2: PROCUREMENT OFFICER */}
      {activeTab === "PROCUREMENT" && (
        <section className="surface-card" aria-labelledby="procurement-heading">
          <div className="section-header">
            <div>
              <span className="section-eyebrow">Quotation Intake & Verification</span>
              <h2 id="procurement-heading" className="section-title">
                AI Quotation Extraction & Explainable Supplier Ranking
              </h2>
              <p className="section-desc">
                Select an open purchase requisition, upload supplier PDF quotes for structured extraction, verify extracted totals, and route the recommended bid for approval.
              </p>
            </div>
          </div>

          <div className="toolbar">
            <label className="inline-field">
              <span>Select Requisition:</span>
              <select
                value={selectedReqId || ""}
                onChange={(e) => setSelectedReqId(e.target.value ? Number(e.target.value) : null)}
                className="form-control"
                disabled={requisitions.length === 0 || loading}
              >
                {requisitions.length === 0 ? (
                  <option value="">No requisitions available</option>
                ) : (
                  requisitions.map((r) => (
                    <option key={r.id} value={r.id}>
                      PR #{r.id} — {r.item?.name} ({r.requestedQuantity} units) [{r.status}]
                    </option>
                  ))
                )}
              </select>
            </label>

            <label
              className={`btn btn-dark ${!selectedReqId || loading ? "btn--disabled" : ""}`}
            >
              <Upload size={15} aria-hidden="true" />
              <span>Upload Supplier PDF Quote</span>
              <input
                type="file"
                accept=".pdf"
                disabled={!selectedReqId || loading}
                onChange={handleUploadPdf}
                className="sr-only"
              />
            </label>
          </div>

          {quoteDraft && (
            <form onSubmit={handleConfirmDraft} className="sub-panel">
              <div className="forecast-panel-header" style={{ marginBottom: 12 }}>
                <div>
                  <h3 className="section-title" style={{ fontSize: 16 }}>
                    Review Extracted Quotation Before Saving
                  </h3>
                  <p className="section-desc">
                    Source PDF: <strong>{quoteDraft.originalFileName || "Uploaded PDF"}</strong> — verify or edit any field before saving.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={loading}
                  className="btn btn-ghost"
                  onClick={() => setQuoteDraft(null)}
                >
                  Discard Draft
                </button>
              </div>

              {quoteDraft.missingFields.length > 0 && (
                <div className="warning-callout" role="alert">
                  <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                  <div>
                    <strong>Missing or Needs Review:</strong> {quoteDraft.missingFields.join(", ")}
                  </div>
                </div>
              )}

              {mathMismatch && computedTotal !== null && (
                <div className="warning-callout" role="alert">
                  <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                  <div style={{ flex: 1 }}>
                    <strong>Total Mismatch:</strong> {qtyNum} × {formatCurrencyInr(priceNum)} ={" "}
                    <strong>{formatCurrencyInr(computedTotal)}</strong>, but Total Price is{" "}
                    <strong>{formatCurrencyInr(totalNum)}</strong>.
                  </div>
                  <button
                    type="button"
                    className="btn btn-warning"
                    onClick={() => setQuoteDraft({ ...quoteDraft, totalPrice: computedTotal })}
                  >
                    Set Total to {formatCurrencyInr(computedTotal)}
                  </button>
                </div>
              )}

              {quoteDraft.validationWarnings.map((w, i) => (
                <div key={i} className="alert-banner alert-banner--warning" style={{ marginBottom: 10 }}>
                  {w}
                </div>
              ))}

              <div className="form-grid">
                <label className="field-label">
                  <span>Supplier Name *</span>
                  <input
                    required
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.supplierName}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, supplierName: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Product / Item</span>
                  <input
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.productName}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, productName: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Quantity *</span>
                  <input
                    type="number"
                    min={1}
                    required
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.quantity}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, quantity: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Unit Price (₹) *</span>
                  <input
                    type="number"
                    step="0.01"
                    min={0.01}
                    required
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.unitPrice}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, unitPrice: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Total Price (₹) *</span>
                  <input
                    type="number"
                    step="0.01"
                    min={0.01}
                    required
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.totalPrice}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, totalPrice: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Delivery Days *</span>
                  <input
                    type="number"
                    min={1}
                    required
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.deliveryDays}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, deliveryDays: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Payment Terms</span>
                  <input
                    disabled={loading}
                    className="form-control"
                    value={quoteDraft.paymentTerms}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, paymentTerms: e.target.value })}
                  />
                </label>
              </div>

              <div className="action-group" style={{ marginTop: 14 }}>
                <button type="submit" disabled={loading} className="btn btn-success">
                  {loading ? "Saving..." : "Confirm & Save Quotation"}
                </button>
              </div>
            </form>
          )}

          {quotations.length === 0 ? (
            <div className="empty-state-box">
              <Info size={18} style={{ color: "#475569", flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <div>
                <p className="empty-state-title">No quotations uploaded for this requisition yet</p>
                <p className="empty-state-text">
                  Upload sample PDFs from <code>ai-ml-service/sample_quotes/</code> to run Groq LLM extraction, review fields, and rank suppliers.
                </p>
              </div>
            </div>
          ) : (
            <div className="table-wrap table-wrap--scrollable">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Supplier</th>
                    <th>Unit Price</th>
                    <th>Total Price</th>
                    <th>Lead Time</th>
                    <th>AI Overall Score</th>
                    <th>Explainable AI Reasoning</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {quotations.map((q, idx) => (
                    <tr key={q.id} className={idx === 0 ? "row-highlight" : undefined}>
                      <td className="num">
                        <strong>#{idx + 1}</strong>
                      </td>
                      <td style={{ fontWeight: 600 }}>{q.supplier?.name}</td>
                      <td className="num">{formatCurrencyInr(q.unitPrice)}</td>
                      <td className="num">{formatCurrencyInr(q.totalPrice)}</td>
                      <td className="num">{q.deliveryDays} days</td>
                      <td>
                        <span className="badge badge-info">{q.aiOverallScore} / 100</span>
                      </td>
                      <td className="cell-note">{q.aiRecommendationReason}</td>
                      <td>
                        {q.isSelected ? (
                          <span className="badge badge-success">Selected</span>
                        ) : (
                          <button
                            type="button"
                            disabled={loading}
                            className="btn btn-primary"
                            onClick={() => void handleSubmitForApproval(q.id)}
                          >
                            Select & Route
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* TAB 3: PURCHASE MANAGER */}
      {activeTab === "MANAGER" && (
        <section className="surface-card" aria-labelledby="manager-heading">
          <div className="section-header">
            <div>
              <span className="section-eyebrow">Human-in-the-Loop Governance</span>
              <h2 id="manager-heading" className="section-title">
                Rule-Based Purchase Approval Inbox
              </h2>
              <p className="section-desc">
                Review routed purchase requisitions, verify approver tier thresholds, and manually authorize purchase orders.
              </p>
            </div>
            <div className="action-group">
              <span className="badge badge-warning">Pending Approval: {pendingApprovalsCount}</span>
              <span className="badge badge-neutral">Total PRs: {requisitions.length}</span>
            </div>
          </div>

          <div className="table-wrap table-wrap--scrollable">
            <table className="data-table">
              <thead>
                <tr>
                  <th>PR ID</th>
                  <th>Item</th>
                  <th>Qty</th>
                  <th>Total Value</th>
                  <th>Required Approver Tier</th>
                  <th>Status</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {requisitions.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ textAlign: "center", padding: 24 }} className="text-muted">
                      No purchase requisitions found.
                    </td>
                  </tr>
                ) : (
                  requisitions.map((r) => {
                    const statusMeta = getRequisitionStatusMeta(r.status);
                    return (
                      <tr key={r.id}>
                        <td className="num">
                          <strong>#{r.id}</strong>
                        </td>
                        <td style={{ fontWeight: 600 }}>{r.item?.name}</td>
                        <td className="num">{r.requestedQuantity}</td>
                        <td className="num">{formatCurrencyInr(r.estimatedTotalAmount)}</td>
                        <td>
                          <code>{r.requiredApproverRole}</code>
                        </td>
                        <td>
                          <span className={statusMeta.badgeClass}>{statusMeta.label}</span>
                        </td>
                        <td>{renderRequisitionDecisionAction(r)}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 4: LOGISTICS & FINANCE */}
      {activeTab === "FINANCE" && (
        <div className="section-stack">
          <section className="surface-card" aria-labelledby="logistics-heading">
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Inbound Carrier Events</span>
                <h2 id="logistics-heading" className="section-title">
                  Active Purchase Orders & Redis-Idempotent Shipment Webhooks
                </h2>
                <p className="section-desc">
                  Simulate carrier delay webhooks and verify Redis event deduplication across active purchase orders.
                </p>
              </div>
            </div>

            {webhookBanner && (
              <div
                role="status"
                className={`alert-banner ${
                  webhookBanner.status === "DUPLICATE_IGNORED"
                    ? "alert-banner--neutral"
                    : "alert-banner--warning"
                }`}
              >
                <strong>Webhook Response ({webhookBanner.status}):</strong>{" "}
                {webhookBanner.message || webhookBanner.suggested_supplier_email}
              </div>
            )}

            <div className="table-wrap table-wrap--scrollable">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>PO Number</th>
                    <th>Supplier</th>
                    <th>Total Amount</th>
                    <th>Expected Delivery</th>
                    <th>Status</th>
                    <th>Simulate Carrier Event</th>
                  </tr>
                </thead>
                <tbody>
                  {purchaseOrders.length === 0 ? (
                    <tr>
                      <td colSpan={6} style={{ textAlign: "center", padding: 24 }} className="text-muted">
                        No purchase orders issued yet.
                      </td>
                    </tr>
                  ) : (
                    purchaseOrders.map((po) => (
                      <tr key={po.id}>
                        <td>
                          <strong>{po.poNumber}</strong>
                        </td>
                        <td style={{ fontWeight: 600 }}>{po.supplier?.name}</td>
                        <td className="num">{formatCurrencyInr(po.totalAmount)}</td>
                        <td className="num">{po.expectedDeliveryDate}</td>
                        <td>
                          <span
                            className={`badge ${
                              po.status === "DELAYED"
                                ? "badge-warning"
                                : po.status === "DELIVERED" || po.status === "CLOSED"
                                ? "badge-success"
                                : "badge-info"
                            }`}
                          >
                            {po.status}
                          </span>
                        </td>
                        <td>
                          <div className="action-group">
                            <button
                              type="button"
                              disabled={loading}
                              className="btn btn-warning"
                              onClick={() => void handleSimulateDelayWebhook(po.poNumber, false)}
                            >
                              Trigger Delay Alert
                            </button>
                            <button
                              type="button"
                              disabled={loading}
                              className="btn btn-secondary"
                              onClick={() => void handleSimulateDelayWebhook(po.poNumber, true)}
                            >
                              Test Redis Deduplication
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="surface-card" aria-labelledby="finance-heading">
            <div className="section-header">
              <div>
                <span className="section-eyebrow">Accounts Payable Reconciliation</span>
                <h2 id="finance-heading" className="section-title">
                  <ShieldCheck size={18} aria-hidden="true" />
                  <span>Automated 3-Way Invoice Matching</span>
                </h2>
                <p className="section-desc">
                  Reconcile Purchase Order, Goods Receipt, and Supplier Invoice quantities and totals before updating warehouse stock.
                </p>
              </div>
            </div>

            <form onSubmit={handleThreeWayMatch} className="sub-panel">
              <div className="form-grid">
                <label className="field-label">
                  <span>PO Number *</span>
                  <input
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.po_number}
                    onChange={(e) => setMatchForm({ ...matchForm, po_number: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Goods Received Qty *</span>
                  <input
                    type="number"
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.received_quantity}
                    onChange={(e) =>
                      setMatchForm({ ...matchForm, received_quantity: Number(e.target.value) })
                    }
                  />
                </label>
                <label className="field-label">
                  <span>Invoice Number *</span>
                  <input
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.invoice_number}
                    onChange={(e) => setMatchForm({ ...matchForm, invoice_number: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Invoice Billed Qty *</span>
                  <input
                    type="number"
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.invoice_quantity}
                    onChange={(e) =>
                      setMatchForm({ ...matchForm, invoice_quantity: Number(e.target.value) })
                    }
                  />
                </label>
                <label className="field-label">
                  <span>Invoice Unit Price (₹) *</span>
                  <input
                    type="number"
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.invoice_unit_price}
                    onChange={(e) =>
                      setMatchForm({ ...matchForm, invoice_unit_price: Number(e.target.value) })
                    }
                  />
                </label>
                <label className="field-label">
                  <span>Invoice Total (₹) *</span>
                  <input
                    type="number"
                    required
                    disabled={loading}
                    className="form-control"
                    value={matchForm.invoice_total_amount}
                    onChange={(e) =>
                      setMatchForm({ ...matchForm, invoice_total_amount: Number(e.target.value) })
                    }
                  />
                </label>
              </div>
              <div className="action-group" style={{ marginTop: 12 }}>
                <button type="submit" disabled={loading} className="btn btn-success">
                  {loading ? "Verifying..." : "Verify 3-Way Match & Update Stock"}
                </button>
              </div>
            </form>

            {invoices.length === 0 ? (
              <div className="empty-state-box">
                <Info size={18} style={{ color: "#475569", flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                <div>
                  <p className="empty-state-title">No invoices reconciled yet</p>
                  <p className="empty-state-text">
                    Submit a Purchase Order, Goods Receipt quantity, and Supplier Invoice above to run 3-way reconciliation.
                  </p>
                </div>
              </div>
            ) : (
              <div className="table-wrap table-wrap--scrollable">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Invoice #</th>
                      <th>PO #</th>
                      <th>Match Status</th>
                      <th>Audit Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td style={{ fontWeight: 600 }}>{inv.invoiceNumber}</td>
                        <td>{inv.purchaseOrder?.poNumber}</td>
                        <td>
                          <span
                            className={`badge ${
                              inv.matchStatus === "MATCHED" ? "badge-success" : "badge-danger"
                            }`}
                          >
                            {inv.matchStatus}
                          </span>
                        </td>
                        <td className="cell-note">{inv.discrepancyNotes || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
