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
} from "lucide-react";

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

      setInventory(Array.isArray(invData) ? invData : []);
      setRequisitions(Array.isArray(reqData) ? reqData : []);
      setPurchaseOrders(Array.isArray(poData) ? poData : []);
      setInvoices(Array.isArray(invcData) ? invcData : []);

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
      const res = await fetch(`${API_BASE}/requisitions/${selectedReqId}/quotations/upload`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        alert(`Upload Error (${res.status}): ${data.message || data.error || JSON.stringify(data)}`);
        return;
      }
      if (Array.isArray(data)) {
        setQuotations(data);
      }
      await refreshAll();
    } catch (err: any) {
      alert(`Upload Failed: ${err.message}`);
    } finally {
      setLoading(false);
      e.target.value = "";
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

  return (
    <div style={styles.page}>
      <header style={styles.header}>
        <div>
          <h1 style={styles.title}>ProcureAI — Intelligent Supply Chain Automation</h1>
          <p style={styles.subtitle}>
            ABC Electronics • DataCo ML Forecasting + Groq LLM Document Intelligence + Spring Boot Orchestration
          </p>
        </div>
        <button onClick={refreshAll} style={styles.refreshBtn}>
          <RefreshCw size={16} /> Sync State
        </button>
      </header>

      {/* Role-Based Navigation */}
      <nav style={styles.nav}>
        <button
          style={activeTab === "INVENTORY" ? styles.activeTab : styles.tab}
          onClick={() => setActiveTab("INVENTORY")}
        >
          <Package size={16} /> 1. Inventory Manager (ML Forecast)
        </button>
        <button
          style={activeTab === "PROCUREMENT" ? styles.activeTab : styles.tab}
          onClick={() => setActiveTab("PROCUREMENT")}
        >
          <FileText size={16} /> 2. Procurement Officer (AI Quotes)
        </button>
        <button
          style={activeTab === "MANAGER" ? styles.activeTab : styles.tab}
          onClick={() => setActiveTab("MANAGER")}
        >
          <CheckCircle2 size={16} /> 3. Purchase Manager (Approvals)
        </button>
        <button
          style={activeTab === "FINANCE" ? styles.activeTab : styles.tab}
          onClick={() => setActiveTab("FINANCE")}
        >
          <Truck size={16} /> 4. Logistics & Finance (3-Way Match)
        </button>
      </nav>

      {loading && <div style={styles.loadingBar}>Processing AI / Backend Request...</div>}

      {/* TAB 1: INVENTORY MANAGER */}
      {activeTab === "INVENTORY" && (
        <section style={styles.card}>
          <h2 style={styles.cardTitle}>Warehouse Component Stock & ML Demand Forecasting</h2>
          {forecastBanner && (
            <div
              style={{
                ...styles.alertBox,
                backgroundColor: forecastBanner.forecast?.stockout_risk ? "#FEF2F2" : "#ECFDF5",
                borderColor: forecastBanner.forecast?.stockout_risk ? "#EF4444" : "#10B981",
              }}
            >
              <strong>
                <Sparkles size={16} style={{ verticalAlign: "middle" }} /> ML Forecast Output (
                {forecastBanner.forecast?.sku}):
              </strong>{" "}
              {forecastBanner.forecast?.explanation}
              {forecastBanner.auto_requisition_created && (
                <div style={{ marginTop: 6, fontWeight: 600, color: "#B91C1C" }}>
                  Auto-Created Purchase Requisition #{forecastBanner.requisition?.id} (Routed to:{" "}
                  {forecastBanner.requisition?.requiredApproverRole})
                </div>
              )}
            </div>
          )}

          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>SKU</th>
                <th style={styles.th}>Component</th>
                <th style={styles.th}>Current Stock</th>
                <th style={styles.th}>Reorder Threshold</th>
                <th style={styles.th}>Avg Daily Usage</th>
                <th style={styles.th}>ML Action</th>
              </tr>
            </thead>
            <tbody>
              {inventory.map((item) => {
                const low = item.currentStock < item.reorderThreshold;
                return (
                  <tr key={item.id}>
                    <td style={styles.td}><code>{item.sku}</code></td>
                    <td style={styles.td}>{item.name}</td>
                    <td style={{ ...styles.td, color: low ? "#DC2626" : "#059669", fontWeight: 700 }}>
                      {item.currentStock} units {low && <AlertTriangle size={14} />}
                    </td>
                    <td style={styles.td}>{item.reorderThreshold} units</td>
                    <td style={styles.td}>{item.avgDailyConsumption} / day</td>
                    <td style={styles.td}>
                      <button style={styles.primaryBtn} onClick={() => handleRunForecast(item.sku)}>
                        Run ML Stockout Scan
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      )}

      {/* TAB 2: PROCUREMENT OFFICER */}
      {activeTab === "PROCUREMENT" && (
        <section style={styles.card}>
          <h2 style={styles.cardTitle}>AI Quotation Extraction & Explainable Supplier Ranking</h2>
          <div style={{ display: "flex", gap: 16, alignItems: "center", marginBottom: 20 }}>
            <label>
              <strong>Select Requisition: </strong>
              <select
                value={selectedReqId || ""}
                onChange={(e) => setSelectedReqId(Number(e.target.value))}
                style={styles.select}
              >
                {requisitions.map((r) => (
                  <option key={r.id} value={r.id}>
                    PR #{r.id} — {r.item?.name} ({r.requestedQuantity} units) [{r.status}]
                  </option>
                ))}
              </select>
            </label>

            <label style={styles.uploadBtn}>
              <Upload size={16} /> Upload Supplier PDF Quote
              <input type="file" accept=".pdf" onChange={handleUploadPdf} style={{ display: "none" }} />
            </label>
          </div>

          {quotations.length === 0 ? (
            <p style={{ color: "#64748B" }}>
              No quotations uploaded yet for this requisition. Upload the sample PDFs from{" "}
              <code>ai-ml-service/sample_quotes/</code> to see Groq LLM extraction + ML ranking.
            </p>
          ) : (
            <table style={styles.table}>
              <thead>
                <tr>
                  <th style={styles.th}>Rank</th>
                  <th style={styles.th}>Supplier</th>
                  <th style={styles.th}>Unit Price</th>
                  <th style={styles.th}>Total Price</th>
                  <th style={styles.th}>Lead Time</th>
                  <th style={styles.th}>AI Overall Score</th>
                  <th style={styles.th}>Explainable AI Reasoning</th>
                  <th style={styles.th}>Action</th>
                </tr>
              </thead>
              <tbody>
                {quotations.map((q, idx) => (
                  <tr key={q.id} style={idx === 0 ? { backgroundColor: "#F0FDF4" } : {}}>
                    <td style={styles.td}><strong>#{idx + 1}</strong></td>
                    <td style={styles.td}>{q.supplier?.name}</td>
                    <td style={styles.td}>₹{q.unitPrice}</td>
                    <td style={styles.td}>₹{q.totalPrice}</td>
                    <td style={styles.td}>{q.deliveryDays} days</td>
                    <td style={styles.td}>
                      <span style={styles.scoreBadge}>{q.aiOverallScore} / 100</span>
                    </td>
                    <td style={{ ...styles.td, fontSize: 13 }}>{q.aiRecommendationReason}</td>
                    <td style={styles.td}>
                      {q.isSelected ? (
                        <span style={{ color: "#059669", fontWeight: 700 }}>Selected</span>
                      ) : (
                        <button
                          style={styles.primaryBtn}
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
          )}
        </section>
      )}

      {/* TAB 3: PURCHASE MANAGER */}
      {activeTab === "MANAGER" && (
        <section style={styles.card}>
          <h2 style={styles.cardTitle}>Rule-Based Purchase Approval Inbox</h2>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>PR ID</th>
                <th style={styles.th}>Item</th>
                <th style={styles.th}>Qty</th>
                <th style={styles.th}>Total Value</th>
                <th style={styles.th}>Required Approver Tier</th>
                <th style={styles.th}>Status</th>
                <th style={styles.th}>Decision</th>
              </tr>
            </thead>
            <tbody>
              {requisitions.map((r) => (
                <tr key={r.id}>
                  <td style={styles.td}>#{r.id}</td>
                  <td style={styles.td}>{r.item?.name}</td>
                  <td style={styles.td}>{r.requestedQuantity}</td>
                  <td style={styles.td}>₹{r.estimatedTotalAmount}</td>
                  <td style={styles.td}><code>{r.requiredApproverRole}</code></td>
                  <td style={styles.td}>{r.status}</td>
                  <td style={styles.td}>
                    {r.status === "PENDING_APPROVAL" ? (
                      <button style={styles.approveBtn} onClick={() => handleApprovePO(r.id)}>
                        Approve & Issue PO
                      </button>
                    ) : (
                      <span style={{ color: "#64748B" }}>{r.status}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {/* TAB 4: LOGISTICS & FINANCE */}
      {activeTab === "FINANCE" && (
        <div style={{ display: "grid", gap: 20 }}>
          <section style={styles.card}>
            <h2 style={styles.cardTitle}>Active Purchase Orders & Redis-Idempotent Shipment Webhooks</h2>
            {webhookBanner && (
              <div
                style={{
                  ...styles.alertBox,
                  backgroundColor: webhookBanner.status === "DUPLICATE_IGNORED" ? "#F1F5F9" : "#FFFBEB",
                  borderColor: webhookBanner.status === "DUPLICATE_IGNORED" ? "#64748B" : "#F59E0B",
                }}
              >
                <strong>Webhook Response ({webhookBanner.status}):</strong>{" "}
                {webhookBanner.message || webhookBanner.suggested_supplier_email}
              </div>
            )}
            <table style={styles.table}>
              <thead>
                <tr>
                  <th style={styles.th}>PO Number</th>
                  <th style={styles.th}>Supplier</th>
                  <th style={styles.th}>Total Amount</th>
                  <th style={styles.th}>Expected Delivery</th>
                  <th style={styles.th}>Status</th>
                  <th style={styles.th}>Simulate Carrier Event</th>
                </tr>
              </thead>
              <tbody>
                {purchaseOrders.map((po) => (
                  <tr key={po.id}>
                    <td style={styles.td}><strong>{po.poNumber}</strong></td>
                    <td style={styles.td}>{po.supplier?.name}</td>
                    <td style={styles.td}>₹{po.totalAmount}</td>
                    <td style={styles.td}>{po.expectedDeliveryDate}</td>
                    <td style={styles.td}>{po.status}</td>
                    <td style={styles.td}>
                      <button
                        style={styles.warnBtn}
                        onClick={() => handleSimulateDelayWebhook(po.poNumber, false)}
                      >
                        Trigger Delay Alert
                      </button>{" "}
                      <button
                        style={styles.secondaryBtn}
                        onClick={() => handleSimulateDelayWebhook(po.poNumber, true)}
                      >
                        Test Redis Deduplication
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section style={styles.card}>
            <h2 style={styles.cardTitle}>
              <ShieldCheck size={18} style={{ verticalAlign: "middle" }} /> Automated 3-Way Invoice Matching
            </h2>
            <form onSubmit={handleThreeWayMatch} style={styles.formGrid}>
              <label>
                PO Number
                <input
                  style={styles.input}
                  value={matchForm.po_number}
                  onChange={(e) => setMatchForm({ ...matchForm, po_number: e.target.value })}
                />
              </label>
              <label>
                Goods Received Qty
                <input
                  type="number"
                  style={styles.input}
                  value={matchForm.received_quantity}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, received_quantity: Number(e.target.value) })
                  }
                />
              </label>
              <label>
                Invoice Number
                <input
                  style={styles.input}
                  value={matchForm.invoice_number}
                  onChange={(e) => setMatchForm({ ...matchForm, invoice_number: e.target.value })}
                />
              </label>
              <label>
                Invoice Billed Qty
                <input
                  type="number"
                  style={styles.input}
                  value={matchForm.invoice_quantity}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_quantity: Number(e.target.value) })
                  }
                />
              </label>
              <label>
                Invoice Unit Price (₹)
                <input
                  type="number"
                  style={styles.input}
                  value={matchForm.invoice_unit_price}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_unit_price: Number(e.target.value) })
                  }
                />
              </label>
              <label>
                Invoice Total (₹)
                <input
                  type="number"
                  style={styles.input}
                  value={matchForm.invoice_total_amount}
                  onChange={(e) =>
                    setMatchForm({ ...matchForm, invoice_total_amount: Number(e.target.value) })
                  }
                />
              </label>
              <button type="submit" style={styles.approveBtn}>
                Verify 3-Way Match & Update Stock
              </button>
            </form>

            {invoices.length > 0 && (
              <table style={{ ...styles.table, marginTop: 16 }}>
                <thead>
                  <tr>
                    <th style={styles.th}>Invoice #</th>
                    <th style={styles.th}>PO #</th>
                    <th style={styles.th}>Match Status</th>
                    <th style={styles.th}>Audit Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {invoices.map((inv) => (
                    <tr key={inv.id}>
                      <td style={styles.td}>{inv.invoiceNumber}</td>
                      <td style={styles.td}>{inv.purchaseOrder?.poNumber}</td>
                      <td
                        style={{
                          ...styles.td,
                          fontWeight: 700,
                          color: inv.matchStatus === "MATCHED" ? "#059669" : "#DC2626",
                        }}
                      >
                        {inv.matchStatus}
                      </td>
                      <td style={styles.td}>{inv.discrepancyNotes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { fontFamily: "Inter, system-ui, sans-serif", maxWidth: 1200, margin: "0 auto", padding: 24, color: "#0F172A", backgroundColor: "#F8FAFC", minHeight: "100vh" },
  header: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, backgroundColor: "#0F172A", color: "#FFF", padding: "20px 24px", borderRadius: 12 },
  title: { margin: 0, fontSize: 22 },
  subtitle: { margin: "4px 0 0", fontSize: 13, color: "#94A3B8" },
  nav: { display: "flex", gap: 10, marginBottom: 20, flexWrap: "wrap" },
  tab: { display: "flex", alignItems: "center", gap: 6, padding: "10px 16px", borderRadius: 8, border: "1px solid #CBD5E1", backgroundColor: "#FFF", cursor: "pointer", fontWeight: 500 },
  activeTab: { display: "flex", alignItems: "center", gap: 6, padding: "10px 16px", borderRadius: 8, border: "1px solid #2563EB", backgroundColor: "#2563EB", color: "#FFF", cursor: "pointer", fontWeight: 600 },
  card: { backgroundColor: "#FFF", padding: 24, borderRadius: 12, boxShadow: "0 1px 3px rgba(0,0,0,0.08)" },
  cardTitle: { marginTop: 0, fontSize: 18, marginBottom: 16 },
  table: { width: "100%", borderCollapse: "collapse", textAlign: "left" },
  th: { padding: "10px 12px", borderBottom: "2px solid #E2E8F0", fontSize: 13, color: "#475569" },
  td: { padding: "12px", borderBottom: "1px solid #F1F5F9", fontSize: 14 },
  primaryBtn: { backgroundColor: "#2563EB", color: "#FFF", border: "none", padding: "7px 12px", borderRadius: 6, cursor: "pointer", fontWeight: 500 },
  approveBtn: { backgroundColor: "#059669", color: "#FFF", border: "none", padding: "8px 14px", borderRadius: 6, cursor: "pointer", fontWeight: 600 },
  warnBtn: { backgroundColor: "#D97706", color: "#FFF", border: "none", padding: "6px 10px", borderRadius: 6, cursor: "pointer", fontSize: 12 },
  secondaryBtn: { backgroundColor: "#475569", color: "#FFF", border: "none", padding: "6px 10px", borderRadius: 6, cursor: "pointer", fontSize: 12 },
  refreshBtn: { display: "flex", alignItems: "center", gap: 6, backgroundColor: "#1E293B", color: "#FFF", border: "1px solid #334155", padding: "8px 14px", borderRadius: 8, cursor: "pointer" },
  uploadBtn: { display: "inline-flex", alignItems: "center", gap: 6, backgroundColor: "#0F172A", color: "#FFF", padding: "8px 14px", borderRadius: 6, cursor: "pointer", fontWeight: 500 },
  select: { padding: "8px 12px", borderRadius: 6, border: "1px solid #CBD5E1", marginLeft: 8 },
  scoreBadge: { backgroundColor: "#DBEAFE", color: "#1E40AF", padding: "4px 8px", borderRadius: 6, fontWeight: 700 },
  alertBox: { padding: 14, borderRadius: 8, border: "1px solid", marginBottom: 16, fontSize: 14 },
  loadingBar: { backgroundColor: "#EFF6FF", color: "#1D4ED8", padding: "8px 14px", borderRadius: 6, marginBottom: 14, fontWeight: 600 },
  formGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, alignItems: "end" },
  input: { display: "block", width: "100%", padding: "8px", marginTop: 4, borderRadius: 6, border: "1px solid #CBD5E1", boxSizing: "border-box" },
};