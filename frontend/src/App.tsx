import React, { useEffect, useState } from "react";
import {
  Package,
  FileText,
  CheckCircle2,
  Truck,
  AlertTriangle,
  Sparkles,
  Upload,
  ShieldCheck,
  RefreshCw,
  BarChart3,
  Info,
  History,
} from "lucide-react";
import "./styles/procurement-ui.css";

const API_BASE = "http://localhost:8080/api/procurement";

type RoleTab = "INVENTORY" | "PROCUREMENT" | "MANAGER" | "FINANCE";

export default function App() {
  const [activeTab, setActiveTab] = useState<RoleTab>("INVENTORY");
  const [inventory, setInventory] = useState<any[]>([]);
  const [requisitions, setRequisitions] = useState<any[]>([]);
  const [selectedReqId, setSelectedReqId] = useState<number | null>(null);
  const [quotations, setQuotations] = useState<any[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<any[]>([]);
  const [invoices, setInvoices] = useState<any[]>([]);

  const [forecastBanner, setForecastBanner] = useState<any>(null);
  const [webhookBanner, setWebhookBanner] = useState<any>(null);
  const [duplicateHits, setDuplicateHits] = useState<number>(0);
  const [loading, setLoading] = useState(false);

  const [quoteDraft, setQuoteDraft] = useState<any>(null);

  // Movement History & Production Demand State (Tab 1)
  const [movementSku, setMovementSku] = useState<string>("");
  const [movementFrom, setMovementFrom] = useState<string>("");
  const [movementTo, setMovementTo] = useState<string>("");
  const [movements, setMovements] = useState<any[]>([]);
  const [demandHistory, setDemandHistory] = useState<any[]>([]);
  const [movementForm, setMovementForm] = useState({
    movementType: "PRODUCTION_ISSUE",
    quantity: 20,
    referenceCode: "WO-104",
    reason: "",
  });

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

  const loadMovementHistory = async (sku: string, fromDate = movementFrom, toDate = movementTo) => {
    if (!sku) {
      setMovements([]);
      setDemandHistory([]);
      return;
    }
    try {
      const params = new URLSearchParams();
      if (fromDate) params.set("from", fromDate);
      if (toDate) params.set("to", toDate);
      const query = params.toString() ? `?${params.toString()}` : "";

      const [movRes, demRes] = await Promise.all([
        fetch(`${API_BASE}/inventory/${encodeURIComponent(sku)}/movements${query}`),
        fetch(`${API_BASE}/inventory/${encodeURIComponent(sku)}/demand-history${query}`),
      ]);
      const movData = await movRes.json();
      const demData = await demRes.json();

      setMovements(Array.isArray(movData) ? movData : []);
      setDemandHistory(Array.isArray(demData) ? demData : []);
    } catch (err) {
      console.error("Failed to load movement history:", err);
      setMovements([]);
      setDemandHistory([]);
    }
  };

  const refreshAll = async () => {
    try {
      const [invRes, reqRes, poRes, invcRes] = await Promise.all([
        fetch(`${API_BASE}/inventory`),
        fetch(`${API_BASE}/requisitions`),
        fetch(`${API_BASE}/purchase-orders`),
        fetch(`${API_BASE}/invoices`),
      ]);
      const invData = await invRes.json();
      const reqData = await reqRes.json();
      const poData = await poRes.json();
      const invcData = await invcRes.json();

      const safeInv = Array.isArray(invData) ? invData : [];
      setInventory(safeInv);
      setRequisitions(Array.isArray(reqData) ? reqData : []);
      setPurchaseOrders(Array.isArray(poData) ? poData : []);
      setInvoices(Array.isArray(invcData) ? invcData : []);

      if (safeInv.length > 0) {
        const exists = safeInv.some((item: any) => item.sku === movementSku);
        const activeSku = movementSku && exists ? movementSku : safeInv[0].sku;
        if (activeSku !== movementSku) {
          setMovementSku(activeSku);
        }
        await loadMovementHistory(activeSku);
      }

      if (Array.isArray(reqData) && reqData.length > 0) {
        const stillExists = reqData.some((r: any) => r.id === selectedReqId);
        if (!selectedReqId || !stillExists) {
          setSelectedReqId(reqData[reqData.length - 1].id);
        }
      } else {
        setSelectedReqId(null);
        setQuotations([]);
      }

      if (Array.isArray(poData) && poData.length > 0) {
        const latestPo = poData[poData.length - 1];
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
    } catch (err) {
      console.error("Failed to fetch backend state:", err);
    }
  };

  const loadQuotations = async (reqId: number) => {
    try {
      const res = await fetch(`${API_BASE}/requisitions/${reqId}/quotations`);
      const data = await res.json();
      setQuotations(Array.isArray(data) ? data : []);
    } catch {
      setQuotations([]);
    }
  };

  useEffect(() => {
    refreshAll();
  }, []);

  useEffect(() => {
    if (selectedReqId) loadQuotations(selectedReqId);
  }, [selectedReqId]);

  useEffect(() => {
    if (movementSku) {
      loadMovementHistory(movementSku, movementFrom, movementTo);
    }
  }, [movementSku, movementFrom, movementTo]);

  const handleRecordMovement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!movementSku) return;
    setLoading(true);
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
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        alert(`Movement Error (${res.status}): ${data.message || data.error || JSON.stringify(data)}`);
        return;
      }
      setMovementForm((prev) => ({ ...prev, reason: "" }));
      await refreshAll();
    } catch (err: any) {
      alert(`Movement Failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleRunForecast = async (sku: string) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/inventory/${sku}/forecast`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        alert(`Forecast Error: ${data.message || data.error || "Unknown error"}`);
        return;
      }
      setForecastBanner(data);
      await refreshAll();
    } finally {
      setLoading(false);
    }
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files?.[0] || !selectedReqId) return;
    setLoading(true);
    try {
      const formData = new FormData();
      formData.append("file", e.target.files[0]);
      const res = await fetch(`${API_BASE}/requisitions/${selectedReqId}/quotations/extract-preview`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        alert(`Extraction Error (${res.status}): ${data.message || data.error || JSON.stringify(data)}`);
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
    } catch (err: any) {
      alert(`Upload Failed: ${err.message}`);
    } finally {
      setLoading(false);
      e.target.value = "";
    }
  };

  const handleConfirmDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedReqId || !quoteDraft) return;
    setLoading(true);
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
      const data = await res.json();
      if (!res.ok) {
        alert(`Save Error (${res.status}): ${data.message || data.error || JSON.stringify(data)}`);
        return;
      }
      setQuoteDraft(null);
      if (Array.isArray(data)) setQuotations(data);
      await refreshAll();
      await loadQuotations(selectedReqId);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitForApproval = async (quotationId: number) => {
    if (!selectedReqId) return;
    setLoading(true);
    try {
      const res = await fetch(
        `${API_BASE}/requisitions/${selectedReqId}/submit-approval?quotationId=${quotationId}`,
        { method: "POST" }
      );
      if (!res.ok) {
        const err = await res.json();
        alert(`Routing Error: ${err.message || err.error}`);
        return;
      }
      await refreshAll();
      await loadQuotations(selectedReqId);
    } finally {
      setLoading(false);
    }
  };

  const handleApprovePO = async (reqId: number) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/requisitions/${reqId}/approve?approverId=3`, {
        method: "POST",
      });
      if (!res.ok) {
        const err = await res.json();
        alert(`Approval Error: ${err.message || err.error}`);
        return;
      }
      await refreshAll();
    } finally {
      setLoading(false);
    }
  };

  const handleSimulateDelayWebhook = async (poNumber: string, isDuplicateTest: boolean) => {
    setLoading(true);
    try {
      const eventId = isDuplicateTest
        ? `EVT-DELAY-${poNumber}`
        : `EVT-DELAY-${poNumber}-${Date.now()}`;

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
      const data = await res.json();
      if (!res.ok) {
        alert(`Webhook Error: ${data.message || data.error}`);
        return;
      }

      if (data.status === "DUPLICATE_IGNORED") {
        const nextCount = duplicateHits + 1;
        setDuplicateHits(nextCount);
        setWebhookBanner({
          ...data,
          message: `${data.message} (Blocked ${nextCount}x by Redis at ${new Date().toLocaleTimeString()})`,
        });
      } else {
        setDuplicateHits(0);
        setWebhookBanner(data);
      }
      await refreshAll();
    } catch (err: any) {
      alert(`Webhook Failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleThreeWayMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/invoices/three-way-match`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(matchForm),
      });
      const data = await res.json();
      if (!res.ok) {
        alert(`3-Way Match Error: ${data.message || data.error}`);
        return;
      }
      if (data.matchStatus === "MATCHED") {
        setForecastBanner(null);
      }
      await refreshAll();
    } catch (err: any) {
      alert(`3-Way Match Failed: ${err.message}`);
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

  const getInventoryRowStatus = (item: any) => {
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

    if (
      typeof item.currentStock === "number" &&
      typeof item.reorderThreshold === "number"
    ) {
      if (item.currentStock < item.reorderThreshold) {
        return { label: "Reorder", className: "badge badge-danger" };
      }
      if (item.currentStock <= item.reorderThreshold * 1.25) {
        return { label: "Monitor", className: "badge badge-warning" };
      }
    }
    return { label: "No action", className: "badge badge-success" };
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

  const renderRequisitionDecisionAction = (r: any) => {
    if (r.status === "PENDING_APPROVAL") {
      return (
        <div className="action-group">
          <button
            type="button"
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
      return <span style={{ color: "#475569", fontSize: 13 }}>Route quote in Tab 2</span>;
    }
    return <span style={{ color: "#475569", fontSize: 13 }}>Awaiting quotes</span>;
  };

  const formatMovementTypeLabel = (type: string) => {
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

  const maxDailyDemand = demandHistory.reduce(
    (max, d) => Math.max(max, Number(d.productionIssuedUnits) || 0),
    0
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
          <span className="app-header-eyebrow">ABC Electronics • Procurement Operations</span>
          <h1 className="app-title">ProcureAI — Intelligent Supply Chain Automation</h1>
          <p className="app-subtitle">
            DataCo Demand & Risk Models • Groq Document Extraction • Spring Boot Workflow Orchestration
          </p>
        </div>
        <button type="button" onClick={refreshAll} className="btn btn-header">
          <RefreshCw size={15} aria-hidden="true" /> Sync State
        </button>
      </header>

      {/* Role-Based Workflow Navigation */}
      <nav className="workflow-nav" aria-label="Procurement workflow roles">
        <button
          type="button"
          className={`nav-tab ${activeTab === "INVENTORY" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("INVENTORY")}
          aria-current={activeTab === "INVENTORY" ? "page" : undefined}
        >
          <Package size={16} aria-hidden="true" />
          <span>1. Inventory Manager (ML Forecast)</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "PROCUREMENT" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("PROCUREMENT")}
          aria-current={activeTab === "PROCUREMENT" ? "page" : undefined}
        >
          <FileText size={16} aria-hidden="true" />
          <span>2. Procurement Officer (AI Quotes)</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "MANAGER" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("MANAGER")}
          aria-current={activeTab === "MANAGER" ? "page" : undefined}
        >
          <CheckCircle2 size={16} aria-hidden="true" />
          <span>3. Purchase Manager (Approvals)</span>
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "FINANCE" ? "nav-tab--active" : ""}`}
          onClick={() => setActiveTab("FINANCE")}
          aria-current={activeTab === "FINANCE" ? "page" : undefined}
        >
          <Truck size={16} aria-hidden="true" />
          <span>4. Logistics & Finance (3-Way Match)</span>
        </button>
      </nav>

      {loading && (
        <div className="loading-banner" role="status" aria-live="polite">
          Processing AI / Backend Request...
        </div>
      )}

      {/* TAB 1: INVENTORY MANAGER */}
      {activeTab === "INVENTORY" && (
        <div className="section-stack">
          <section className="surface-card" aria-labelledby="inventory-heading">
            <div className="section-header">
              <div>
                <h2 id="inventory-heading" className="section-title">
                  Warehouse Component Stock & Inventory Planning
                </h2>
                <p className="section-desc">
                  Monitor live component stock levels, run stockout scans, and review transparent reorder-point calculations before raising requisitions.
                </p>
              </div>
            </div>

            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="kpi-label">Tracked Inventory SKUs</div>
                <div className="kpi-value">{inventory.length}</div>
                <div className="kpi-meta">Active warehouse components</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Below Reorder Threshold</div>
                <div className="kpi-value">{itemsBelowThreshold}</div>
                <div className="kpi-meta">Current stock &lt; threshold</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Active Scan Source</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
                  {fc
                    ? fc.forecast_source_type === "trained_model_forecast"
                      ? "Trained Model"
                      : "Fallback Estimate"
                    : "Not run yet"}
                </div>
                <div className="kpi-meta">{fc ? `SKU: ${fc.sku}` : "Select a SKU to scan"}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Scan Status</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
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
                    ? fc.confidence_interval_status === "not_available"
                      ? "Confidence interval: Not available"
                      : fc.confidence_interval_status
                    : "Awaiting scan"}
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
                    <span>Forecast & Reorder Plan ({fc.sku})</span>
                    <span
                      className={`badge ${
                        fc.forecast_source_type === "trained_model_forecast"
                          ? "badge-info"
                          : "badge-warning"
                      }`}
                    >
                      {fc.forecast_source_type === "trained_model_forecast"
                        ? "Trained Model Forecast"
                        : "Fallback / Demo Estimate"}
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
                      <strong>Unsupported SKU in Model:</strong> <code>{fc.sku}</code> is not in the
                      trained SKU map; results use fallback baseline encoding without SKU-specific calibration.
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
                    <div className="metric-label">Predicted Daily Demand</div>
                    <div className="metric-value">{fc.predicted_daily_demand} / day</div>
                    <div className="metric-sub">Method: {fc.forecast_method || "point_forecast"}</div>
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
                      Target ({fc.target_coverage_days}d): {fc.target_stock_level} | Base: {fc.base_order_quantity} | Confidence:{" "}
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
                        {fc.assumptions_and_warnings.map((note: string, i: number) => (
                          <li key={i}>{note}</li>
                        ))}
                      </ul>
                    )}
                </div>

                {forecastBanner.auto_requisition_created && (
                  <div className="requisition-callout">
                    Draft Requisition #{forecastBanner.requisition?.id} created (Status:{" "}
                    {forecastBanner.requisition?.status}, Routed to:{" "}
                    {forecastBanner.requisition?.requiredApproverRole}) — review quotes & approve manually before any PO is sent.
                  </div>
                )}
              </div>
            )}

            <div className="empty-state-box" role="note">
              <BarChart3 size={18} style={{ color: "#475569", flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <div style={{ flex: 1 }}>
                <p className="empty-state-title">Daily Production Demand (Issues Only)</p>
                {demandHistory.length === 0 ? (
                  <p className="empty-state-text">
                    No production issue movements recorded for <code>{movementSku || "this SKU"}</code> in the selected range. Receipts and stock adjustments are excluded from demand.
                  </p>
                ) : (
                  <div style={{ marginTop: 8, display: "grid", gap: 8 }}>
                    {demandHistory.map((pt: any) => {
                      const pct = maxDailyDemand > 0 ? Math.max(6, Math.round((pt.productionIssuedUnits / maxDailyDemand) * 100)) : 0;
                      return (
                        <div key={pt.date} style={{ display: "grid", gridTemplateColumns: "105px 1fr 110px", alignItems: "center", gap: 10, fontSize: 13 }}>
                          <strong>{pt.date}</strong>
                          <div style={{ background: "#e2e8f0", borderRadius: 6, height: 10, overflow: "hidden" }}>
                            <div style={{ width: `${pct}%`, background: "#2563eb", height: "100%" }} />
                          </div>
                          <span style={{ textAlign: "right", color: "#334155" }}>
                            {pt.productionIssuedUnits} units ({pt.movementCount}x)
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>SKU</th>
                    <th>Component</th>
                    <th>Current Stock</th>
                    <th>Reorder Threshold</th>
                    <th>Avg Daily Usage</th>
                    <th>Status</th>
                    <th>ML Action</th>
                  </tr>
                </thead>
                <tbody>
                  {inventory.length === 0 ? (
                    <tr>
                      <td colSpan={7} style={{ textAlign: "center", color: "#475569", padding: 24 }}>
                        No inventory items loaded. Click <strong>Sync State</strong> to refresh from the backend.
                      </td>
                    </tr>
                  ) : (
                    inventory.map((item) => {
                      const low = item.currentStock < item.reorderThreshold;
                      const statusBadge = getInventoryRowStatus(item);
                      return (
                        <tr key={item.id}>
                          <td>
                            <code>{item.sku}</code>
                          </td>
                          <td style={{ fontWeight: 600 }}>{item.name}</td>
                          <td style={{ color: low ? "#b91c1c" : "#065f46", fontWeight: 700 }}>
                            {item.currentStock} units{" "}
                            {low && (
                              <AlertTriangle
                                size={14}
                                style={{ verticalAlign: "text-bottom" }}
                                aria-label="Below reorder threshold"
                              />
                            )}
                          </td>
                          <td>{item.reorderThreshold} units</td>
                          <td>{item.avgDailyConsumption} / day</td>
                          <td>
                            <span className={statusBadge.className}>{statusBadge.label}</span>
                          </td>
                          <td>
                            <div className="action-group">
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => handleRunForecast(item.sku)}
                              >
                                Run ML Stockout Scan
                              </button>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                onClick={() => setMovementSku(item.sku)}
                              >
                                View Ledger
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* MOVEMENT HISTORY AUDIT LEDGER SECTION */}
          <section className="surface-card" aria-labelledby="movements-heading">
            <div className="section-header">
              <div>
                <h2 id="movements-heading" className="section-title">
                  <History size={18} aria-hidden="true" />
                  <span>Inventory Movement History & Audit Ledger</span>
                </h2>
                <p className="section-desc">
                  Append-only stock ledger recording supplier receipts, production issues, damage adjustments, and cycle corrections with full reason and reference audit trails.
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
                onClick={() => {
                  setMovementFrom("");
                  setMovementTo("");
                }}
              >
                Clear Dates
              </button>
            </div>

            <form
              onSubmit={handleRecordMovement}
              className="surface-card"
              style={{ marginBottom: 18, background: "#f8fafc" }}
            >
              <h3 className="section-title" style={{ fontSize: 15, marginBottom: 10 }}>
                Record Stock Movement ({movementSku || "Select SKU"})
              </h3>
              <div className="form-grid">
                <label className="field-label">
                  <span>Movement Type</span>
                  <select
                    className="form-control"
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
                      ? "Quantity Delta (+ or -)"
                      : "Quantity (units)"}
                  </span>
                  <input
                    type="number"
                    required
                    className="form-control"
                    value={movementForm.quantity}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, quantity: Number(e.target.value) })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>Reference (e.g., WO-104, PO-2026-0005)</span>
                  <input
                    className="form-control"
                    placeholder="Work order or PO ref"
                    value={movementForm.referenceCode}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, referenceCode: e.target.value })
                    }
                  />
                </label>

                <label className="field-label">
                  <span>Reason / Audit Note</span>
                  <input
                    className="form-control"
                    placeholder="Why stock changed or correction reason"
                    value={movementForm.reason}
                    onChange={(e) =>
                      setMovementForm({ ...movementForm, reason: e.target.value })
                    }
                  />
                </label>
              </div>

              <div className="action-group" style={{ marginTop: 12 }}>
                <button type="submit" className="btn btn-primary">
                  Record Movement
                </button>
              </div>
            </form>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>SKU</th>
                    <th>Movement</th>
                    <th>Quantity</th>
                    <th>Stock after</th>
                    <th>Reference</th>
                    <th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {movements.length === 0 ? (
                    <tr>
                      <td colSpan={7} style={{ textAlign: "center", color: "#475569", padding: 24 }}>
                        No movement history found for <code>{movementSku || "this SKU"}</code>.
                      </td>
                    </tr>
                  ) : (
                    movements.map((m) => {
                      const delta = Number(m.quantityDelta) || 0;
                      const formattedDate = m.createdAt
                        ? String(m.createdAt).replace("T", " ").slice(0, 16)
                        : "-";
                      return (
                        <tr key={m.id}>
                          <td>{formattedDate}</td>
                          <td>
                            <code>{m.sku}</code>
                          </td>
                          <td style={{ fontWeight: 600 }}>
                            {formatMovementTypeLabel(m.movementType)}
                          </td>
                          <td
                            style={{
                              fontWeight: 700,
                              color: delta >= 0 ? "#065f46" : "#b91c1c",
                            }}
                          >
                            {delta > 0 ? `+${delta}` : delta}
                          </td>
                          <td style={{ fontWeight: 700 }}>{m.stockAfter}</td>
                          <td>{m.referenceCode || "—"}</td>
                          <td style={{ fontSize: 13, color: "#334155" }}>{m.reason || "—"}</td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* TAB 2: PROCUREMENT OFFICER */}
      {activeTab === "PROCUREMENT" && (
        <section className="surface-card" aria-labelledby="procurement-heading">
          <div className="section-header">
            <div>
              <h2 id="procurement-heading" className="section-title">
                AI Quotation Extraction & Explainable Supplier Ranking
              </h2>
              <p className="section-desc">
                Select an open purchase requisition, upload supplier PDF quotes for structured extraction, review/verify extracted figures, and route the recommended bid for approval.
              </p>
            </div>
          </div>

          <div className="toolbar">
            <label className="inline-field">
              <span>Select Requisition:</span>
              <select
                value={selectedReqId || ""}
                onChange={(e) => setSelectedReqId(Number(e.target.value))}
                className="form-control"
              >
                {requisitions.map((r) => (
                  <option key={r.id} value={r.id}>
                    PR #{r.id} — {r.item?.name} ({r.requestedQuantity} units) [{r.status}]
                  </option>
                ))}
              </select>
            </label>

            <label className="btn btn-dark">
              <Upload size={15} aria-hidden="true" />
              <span>Upload Supplier PDF Quote</span>
              <input
                type="file"
                accept=".pdf"
                onChange={handleUploadPdf}
                style={{ display: "none" }}
              />
            </label>
          </div>

          {quoteDraft && (
            <form
              onSubmit={handleConfirmDraft}
              className="surface-card"
              style={{ marginBottom: 20, background: "#f8fafc" }}
            >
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
                    <strong>Total Mismatch:</strong> {qtyNum} × ₹{priceNum} = <strong>₹{computedTotal}</strong>, but Total Price is <strong>₹{totalNum}</strong>.
                  </div>
                  <button
                    type="button"
                    className="btn btn-warning"
                    onClick={() => setQuoteDraft({ ...quoteDraft, totalPrice: computedTotal })}
                  >
                    Set Total to ₹{computedTotal}
                  </button>
                </div>
              )}

              {quoteDraft.validationWarnings.map((w: string, i: number) => (
                <div key={i} className="alert-banner alert-banner--warning" style={{ marginBottom: 10 }}>
                  {w}
                </div>
              ))}

              <div className="form-grid">
                <label className="field-label">
                  <span>Supplier Name *</span>
                  <input
                    required
                    className="form-control"
                    value={quoteDraft.supplierName}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, supplierName: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Product / Item</span>
                  <input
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
                    className="form-control"
                    value={quoteDraft.deliveryDays}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, deliveryDays: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  <span>Payment Terms</span>
                  <input
                    className="form-control"
                    value={quoteDraft.paymentTerms}
                    onChange={(e) => setQuoteDraft({ ...quoteDraft, paymentTerms: e.target.value })}
                  />
                </label>
              </div>

              <div className="action-group" style={{ marginTop: 14 }}>
                <button type="submit" className="btn btn-success">
                  Confirm & Save Quotation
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
            <div className="table-wrap">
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
                      <td>
                        <strong>#{idx + 1}</strong>
                      </td>
                      <td style={{ fontWeight: 600 }}>{q.supplier?.name}</td>
                      <td>₹{q.unitPrice}</td>
                      <td>₹{q.totalPrice}</td>
                      <td>{q.deliveryDays} days</td>
                      <td>
                        <span className="badge badge-info">{q.aiOverallScore} / 100</span>
                      </td>
                      <td style={{ fontSize: 13, color: "#334155" }}>{q.aiRecommendationReason}</td>
                      <td>
                        {q.isSelected ? (
                          <span className="badge badge-success">Selected</span>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-primary"
                            onClick={() => handleSubmitForApproval(q.id)}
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
              <h2 id="manager-heading" className="section-title">
                Rule-Based Purchase Approval Inbox
              </h2>
              <p className="section-desc">
                Review routed purchase requisitions, verify approver tier thresholds, and issue purchase orders manually.
              </p>
            </div>
          </div>

          <div className="table-wrap">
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
                    <td colSpan={7} style={{ textAlign: "center", color: "#475569", padding: 24 }}>
                      No purchase requisitions found.
                    </td>
                  </tr>
                ) : (
                  requisitions.map((r) => {
                    const statusMeta = getRequisitionStatusMeta(r.status);
                    return (
                      <tr key={r.id}>
                        <td>
                          <strong>#{r.id}</strong>
                        </td>
                        <td style={{ fontWeight: 600 }}>{r.item?.name}</td>
                        <td>{r.requestedQuantity}</td>
                        <td>₹{r.estimatedTotalAmount}</td>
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

            <div className="table-wrap">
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
                      <td colSpan={6} style={{ textAlign: "center", color: "#475569", padding: 24 }}>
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
                        <td>₹{po.totalAmount}</td>
                        <td>{po.expectedDeliveryDate}</td>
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
                              className="btn btn-warning"
                              onClick={() => handleSimulateDelayWebhook(po.poNumber, false)}
                            >
                              Trigger Delay Alert
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              onClick={() => handleSimulateDelayWebhook(po.poNumber, true)}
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
                <h2 id="finance-heading" className="section-title">
                  <ShieldCheck size={18} aria-hidden="true" />
                  <span>Automated 3-Way Invoice Matching</span>
                </h2>
                <p className="section-desc">
                  Reconcile Purchase Order, Goods Receipt, and Supplier Invoice quantities and totals before updating warehouse stock.
                </p>
              </div>
            </div>

            <form onSubmit={handleThreeWayMatch} className="form-grid">
              <label className="field-label">
                <span>PO Number</span>
                <input
                  className="form-control"
                  value={matchForm.po_number}
                  onChange={(e) => setMatchForm({ ...matchForm, po_number: e.target.value })}
                />
              </label>
              <label className="field-label">
                <span>Goods Received Qty</span>
                <input
                  type="number"
                  className="form-control"
                  value={matchForm.received_quantity}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, received_quantity: Number(e.target.value) })
                  }
                />
              </label>
              <label className="field-label">
                <span>Invoice Number</span>
                <input
                  className="form-control"
                  value={matchForm.invoice_number}
                  onChange={(e) => setMatchForm({ ...matchForm, invoice_number: e.target.value })}
                />
              </label>
              <label className="field-label">
                <span>Invoice Billed Qty</span>
                <input
                  type="number"
                  className="form-control"
                  value={matchForm.invoice_quantity}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_quantity: Number(e.target.value) })
                  }
                />
              </label>
              <label className="field-label">
                <span>Invoice Unit Price (₹)</span>
                <input
                  type="number"
                  className="form-control"
                  value={matchForm.invoice_unit_price}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_unit_price: Number(e.target.value) })
                  }
                />
              </label>
              <label className="field-label">
                <span>Invoice Total (₹)</span>
                <input
                  type="number"
                  className="form-control"
                  value={matchForm.invoice_total_amount}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_total_amount: Number(e.target.value) })
                  }
                />
              </label>
              <button type="submit" className="btn btn-success">
                Verify 3-Way Match & Update Stock
              </button>
            </form>

            {invoices.length > 0 && (
              <div className="table-wrap" style={{ marginTop: 18 }}>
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
                        <td>{inv.discrepancyNotes}</td>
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