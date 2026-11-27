package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.*;
import com.procureai.core.model.*;
import com.procureai.core.repository.*;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.math.BigDecimal;
import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.*;

@Service
public class ProcurementOrchestratorService {

    private final InventoryItemRepository inventoryRepo;
    private final SupplierRepository supplierRepo;
    private final PurchaseRequisitionRepository requisitionRepo;
    private final QuotationRepository quotationRepo;
    private final PurchaseOrderRepository poRepo;
    private final GoodsReceiptRepository goodsReceiptRepo;
    private final InvoiceRepository invoiceRepo;
    private final RestClient aiRestClient;
    private final StringRedisTemplate redisTemplate;
    private final ObjectMapper objectMapper;

    public ProcurementOrchestratorService(
            InventoryItemRepository inventoryRepo,
            SupplierRepository supplierRepo,
            PurchaseRequisitionRepository requisitionRepo,
            QuotationRepository quotationRepo,
            PurchaseOrderRepository poRepo,
            GoodsReceiptRepository goodsReceiptRepo,
            InvoiceRepository invoiceRepo,
            RestClient aiRestClient,
            StringRedisTemplate redisTemplate,
            ObjectMapper objectMapper) {
        this.inventoryRepo = inventoryRepo;
        this.supplierRepo = supplierRepo;
        this.requisitionRepo = requisitionRepo;
        this.quotationRepo = quotationRepo;
        this.poRepo = poRepo;
        this.goodsReceiptRepo = goodsReceiptRepo;
        this.invoiceRepo = invoiceRepo;
        this.aiRestClient = aiRestClient;
        this.redisTemplate = redisTemplate;
        this.objectMapper = objectMapper;
    }

    public List<InventoryItem> getAllInventory() {
        return inventoryRepo.findAll();
    }

    @Transactional
    public Map<String, Object> evaluateInventoryAndAutoRequisition(String sku) {
        try {
            InventoryItem item = inventoryRepo.findBySku(sku)
                    .orElseThrow(() -> new IllegalArgumentException("Unknown SKU: " + sku));

            double avgDaily = item.getAvgDailyConsumption().doubleValue();
            Map<String, Object> reqPayload = new LinkedHashMap<>();
            reqPayload.put("sku", item.getSku());
            reqPayload.put("current_stock", item.getCurrentStock());
            reqPayload.put("lead_time_days", 7);
            reqPayload.put("recent_7d_avg_consumption", avgDaily);
            reqPayload.put("recent_30d_avg_consumption", avgDaily * 0.95);
            reqPayload.put("yesterday_consumption", avgDaily * 1.05);

            String jsonBody = objectMapper.writeValueAsString(reqPayload);

            String rawResponse = aiRestClient.post()
                    .uri("/api/ai/forecast-stockout")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(jsonBody)
                    .retrieve()
                    .body(String.class);

            StockoutForecastResponse forecast = objectMapper.readValue(rawResponse, StockoutForecastResponse.class);

            Map<String, Object> result = new LinkedHashMap<>();
            result.put("forecast", forecast);

            if (forecast != null && Boolean.TRUE.equals(forecast.getStockoutRisk()) && forecast.getRecommendedReorderQuantity() > 0) {
                Optional<PurchaseRequisition> existingActive = requisitionRepo.findAll().stream()
                        .filter(r -> r.getItem().getId().equals(item.getId())
                                && !"CONVERTED_TO_PO".equals(r.getStatus()))
                        .findFirst();

                if (existingActive.isPresent()) {
                    result.put("auto_requisition_created", false);
                    result.put("requisition", existingActive.get());
                    return result;
                }

                BigDecimal estTotal = item.getUnitCostEstimate()
                        .multiply(BigDecimal.valueOf(forecast.getRecommendedReorderQuantity()));

                PurchaseRequisition pr = new PurchaseRequisition();
                pr.setItem(item);
                pr.setRequestedQuantity(forecast.getRecommendedReorderQuantity());
                pr.setEstimatedTotalAmount(estTotal);
                pr.setStatus("OPEN");
                pr.setRequiredApproverRole(determineApproverRole(estTotal));
                pr.setCreatedBy(1);
                PurchaseRequisition savedPr = requisitionRepo.save(pr);

                result.put("auto_requisition_created", true);
                result.put("requisition", savedPr);
            } else {
                result.put("auto_requisition_created", false);
            }
            return result;
        } catch (Exception e) {
            throw new RuntimeException("Forecast failed: " + e.getMessage(), e);
        }
    }

    public String determineApproverRole(BigDecimal amount) {
        if (amount.compareTo(new BigDecimal("10000")) < 0) {
            return "DEPT_MANAGER";
        } else if (amount.compareTo(new BigDecimal("100000")) <= 0) {
            return "PROCUREMENT_MGR";
        } else {
            return "SENIOR_MANAGEMENT";
        }
    }

    @Transactional
    public List<Quotation> uploadAndRankQuotation(Integer requisitionId, MultipartFile file) throws IOException {
        PurchaseRequisition pr = requisitionRepo.findById(requisitionId)
                .orElseThrow(() -> new IllegalArgumentException("Requisition not found: " + requisitionId));

        if ("CONVERTED_TO_PO".equals(pr.getStatus())) {
            throw new IllegalStateException("Requisition #" + requisitionId + " is already converted to a Purchase Order.");
        }

        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("file", new ByteArrayResource(file.getBytes()) {
            @Override
            public String getFilename() {
                return file.getOriginalFilename() != null ? file.getOriginalFilename() : "quote.pdf";
            }
        });

        String rawExtract = aiRestClient.post()
                .uri("/api/ai/extract-quotation")
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(body)
                .retrieve()
                .body(String.class);

ExtractedQuotationDto extracted = objectMapper.readValue(rawExtract, ExtractedQuotationDto.class);

        String expectedItem = pr.getItem().getName().toLowerCase();
        String extractedItem = extracted.getProductName() != null ? extracted.getProductName().toLowerCase() : "";
        boolean itemMatches = extractedItem.contains("battery") && expectedItem.contains("battery")
                || extractedItem.contains("processor") && expectedItem.contains("processor")
                || extractedItem.contains("ssd") && expectedItem.contains("ssd")
                || extractedItem.contains(pr.getItem().getSku().toLowerCase());

        if (!itemMatches) {
            throw new IllegalArgumentException(
                    "Uploaded PDF is for '" + extracted.getProductName()
                    + "', which does not match Requisition #" + requisitionId + " (" + pr.getItem().getName() + ").");
        }

        Supplier supplier = supplierRepo.findByNameIgnoreCase(extracted.getSupplierName())
                .orElseGet(() -> {
                    Supplier s = new Supplier();
                    s.setName(extracted.getSupplierName());
                    s.setContactEmail("quotes@" + extracted.getSupplierName().toLowerCase().replaceAll("[^a-z0-9]", "") + ".com");
                    s.setOnTimeDeliveryRate(new BigDecimal("88.00"));
                    s.setQualityRating(new BigDecimal("4.50"));
                    s.setTotalOrdersFulfilled(15);
                    return supplierRepo.save(s);
                });

        BigDecimal alignedTotal = extracted.getUnitPrice()
                .multiply(BigDecimal.valueOf(pr.getRequestedQuantity()));

        Quotation quote = new Quotation();
        quote.setRequisition(pr);
        quote.setSupplier(supplier);
        quote.setUnitPrice(extracted.getUnitPrice());
        quote.setTotalPrice(alignedTotal);
        quote.setDeliveryDays(extracted.getDeliveryDays());
        quote.setPaymentTerms(extracted.getPaymentTerms());
        quote.setRawPdfPath(file.getOriginalFilename());
        quotationRepo.save(quote);

        List<Quotation> allQuotes = quotationRepo.findByRequisitionIdOrderByAiOverallScoreDesc(requisitionId);
        var rankInputs = new ArrayList<>();
        for (Quotation q : allQuotes) {
            Map<String, Object> itemMap = new LinkedHashMap<>();
            itemMap.put("supplier_id", q.getSupplier().getId());
            itemMap.put("supplier_name", q.getSupplier().getName());
            itemMap.put("unit_price", q.getUnitPrice().doubleValue());
            itemMap.put("delivery_days", q.getDeliveryDays());
            itemMap.put("shipping_mode", "Standard Class");
            itemMap.put("quantity", pr.getRequestedQuantity());
            itemMap.put("historical_on_time_rate", q.getSupplier().getOnTimeDeliveryRate().doubleValue());
            itemMap.put("quality_rating", q.getSupplier().getQualityRating().doubleValue());
            rankInputs.add(itemMap);
        }

        String rankJson = objectMapper.writeValueAsString(rankInputs);
        String rawRanked = aiRestClient.post()
                .uri("/api/ai/rank-suppliers")
                .contentType(MediaType.APPLICATION_JSON)
                .body(rankJson)
                .retrieve()
                .body(String.class);

        RankedSupplierOutputDto[] rankedOutputs = objectMapper.readValue(
                rawRanked, RankedSupplierOutputDto[].class);

        Map<Integer, RankedSupplierOutputDto> scoreMap = new HashMap<>();
        for (RankedSupplierOutputDto r : rankedOutputs) {
            scoreMap.put(r.getSupplierId(), r);
        }
        for (Quotation q : allQuotes) {
            RankedSupplierOutputDto scored = scoreMap.get(q.getSupplier().getId());
            if (scored != null) {
                q.setAiOverallScore(BigDecimal.valueOf(scored.getOverallScore()));
                q.setAiRecommendationReason(scored.getRecommendationReason());
                quotationRepo.save(q);
            }
        }

        pr.setStatus("QUOTES_RECEIVED");
        requisitionRepo.save(pr);
        return quotationRepo.findByRequisitionIdOrderByAiOverallScoreDesc(requisitionId);
    }

    @Transactional
    public PurchaseRequisition submitForApproval(Integer requisitionId, Integer selectedQuotationId) {
        PurchaseRequisition pr = requisitionRepo.findById(requisitionId)
                .orElseThrow(() -> new IllegalArgumentException("Requisition not found"));

        if ("CONVERTED_TO_PO".equals(pr.getStatus())) {
            throw new IllegalStateException("Requisition #" + requisitionId + " has already been converted to a Purchase Order.");
        }

        List<Quotation> quotes = quotationRepo.findByRequisitionIdOrderByAiOverallScoreDesc(requisitionId);

        for (Quotation q : quotes) {
            boolean chosen = q.getId().equals(selectedQuotationId);
            q.setIsSelected(chosen);
            quotationRepo.save(q);
            if (chosen) {
                pr.setEstimatedTotalAmount(q.getTotalPrice());
                pr.setRequiredApproverRole(determineApproverRole(q.getTotalPrice()));
            }
        }
        pr.setStatus("PENDING_APPROVAL");
        return requisitionRepo.save(pr);
    }

    @Transactional
    public PurchaseOrder approveAndGeneratePO(Integer requisitionId, Integer approverUserId) {
        PurchaseRequisition pr = requisitionRepo.findById(requisitionId)
                .orElseThrow(() -> new IllegalArgumentException("Requisition not found"));

        if ("CONVERTED_TO_PO".equals(pr.getStatus())) {
            throw new IllegalStateException("Requisition #" + requisitionId + " has already been approved and converted to a Purchase Order.");
        }

        Quotation winningQuote = quotationRepo.findByRequisitionIdOrderByAiOverallScoreDesc(requisitionId)
                .stream()
                .filter(q -> Boolean.TRUE.equals(q.getIsSelected()))
                .findFirst()
                .orElseThrow(() -> new IllegalStateException("No quotation selected for this requisition."));

        pr.setStatus("CONVERTED_TO_PO");
        pr.setApprovedBy(approverUserId);
        requisitionRepo.save(pr);

        PurchaseOrder po = new PurchaseOrder();
        po.setPoNumber("PO-2026-" + String.format("%04d", pr.getId()));
        po.setRequisition(pr);
        po.setSupplier(winningQuote.getSupplier());
        po.setQuotation(winningQuote);
        po.setTotalAmount(winningQuote.getTotalPrice());
        po.setExpectedDeliveryDate(LocalDate.now().plusDays(winningQuote.getDeliveryDays()));
        po.setStatus("PO_SENT");
        return poRepo.save(po);
    }

    @Transactional
    public Map<String, Object> processShipmentWebhook(ShipmentWebhookEvent event) {
        String idempotencyKey = "webhook:shipment:" + event.getEventId();
        Boolean isNewEvent = redisTemplate.opsForValue()
                .setIfAbsent(idempotencyKey, "PROCESSED", Duration.ofHours(24));

        if (Boolean.FALSE.equals(isNewEvent)) {
            return Map.of(
                    "status", "DUPLICATE_IGNORED",
                    "event_id", event.getEventId(),
                    "message", "Webhook event already processed within idempotency window."
            );
        }

        PurchaseOrder po = poRepo.findByPoNumber(event.getPoNumber())
                .orElseThrow(() -> new IllegalArgumentException("Unknown PO Number: " + event.getPoNumber()));

        po.setStatus(event.getStatus());
        poRepo.save(po);

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "PROCESSED");
        response.put("po_number", po.getPoNumber());
        response.put("updated_po_status", po.getStatus());

        if ("DELAYED".equalsIgnoreCase(event.getStatus())) {
            InventoryItem item = po.getRequisition().getItem();
            double daysOfStockLeft = item.getCurrentStock() / Math.max(item.getAvgDailyConsumption().doubleValue(), 1.0);
            long daysUntilArrival = Duration.between(LocalDateTime.now(),
                    po.getExpectedDeliveryDate().plusDays(event.getDelayDays()).atStartOfDay()).toDays();

            boolean criticalStockoutRisk = daysOfStockLeft < daysUntilArrival;
            response.put("critical_stockout_risk", criticalStockoutRisk);
            response.put("stock_runway_days", Math.round(daysOfStockLeft * 10.0) / 10.0);
            response.put("suggested_supplier_email",
                    String.format("Urgent Escalation (%s): Shipment delayed by %d days (%s). Current factory runway is %.1f days. Please confirm expedited dispatch immediately.",
                            po.getPoNumber(), event.getDelayDays(), event.getReason(), daysOfStockLeft));
        }
        return response;
    }

    @Transactional
    public Invoice performThreeWayMatch(ThreeWayMatchRequest req) {
        PurchaseOrder po = poRepo.findByPoNumber(req.getPoNumber())
                .orElseThrow(() -> new IllegalArgumentException("Unknown PO: " + req.getPoNumber()));

        if ("COMPLETED".equals(po.getStatus())) {
            throw new IllegalStateException("Purchase Order " + req.getPoNumber() + " has already been matched and completed.");
        }

        GoodsReceipt gr = goodsReceiptRepo.findByPurchaseOrderId(po.getId())
                .orElseGet(GoodsReceipt::new);
        gr.setPurchaseOrder(po);
        gr.setReceivedQuantity(req.getReceivedQuantity());
        gr.setDamagedQuantity(req.getDamagedQuantity());
        gr.setReceivedBy(1);
        gr = goodsReceiptRepo.save(gr);

        int orderedQty = po.getRequisition().getRequestedQuantity();
        int goodReceivedQty = gr.getReceivedQuantity() - gr.getDamagedQuantity();
        BigDecimal poUnitPrice = po.getQuotation().getUnitPrice();

        List<String> discrepancies = new ArrayList<>();
        if (goodReceivedQty != orderedQty) {
            discrepancies.add(String.format("Quantity mismatch: Ordered %d, Good Received %d", orderedQty, goodReceivedQty));
        }
        if (!req.getInvoiceQuantity().equals(goodReceivedQty)) {
            discrepancies.add(String.format("Invoice qty (%d) != Good received qty (%d)", req.getInvoiceQuantity(), goodReceivedQty));
        }
        if (req.getInvoiceUnitPrice().compareTo(poUnitPrice) != 0) {
            discrepancies.add(String.format("Unit price mismatch: PO ₹%s vs Invoice ₹%s", poUnitPrice, req.getInvoiceUnitPrice()));
        }

        Invoice invoice = invoiceRepo.findAll().stream()
                .filter(inv -> inv.getInvoiceNumber().equalsIgnoreCase(req.getInvoiceNumber()))
                .findFirst()
                .orElseGet(Invoice::new);
        invoice.setInvoiceNumber(req.getInvoiceNumber());
        invoice.setPurchaseOrder(po);
        invoice.setExtractedQuantity(req.getInvoiceQuantity());
        invoice.setExtractedUnitPrice(req.getInvoiceUnitPrice());
        invoice.setExtractedTotalAmount(req.getInvoiceTotalAmount());

        if (discrepancies.isEmpty()) {
            invoice.setMatchStatus("MATCHED");
            invoice.setDiscrepancyNotes("3-Way Match Verified: PO, Goods Receipt, and Invoice match 100%.");
            po.setStatus("COMPLETED");
            poRepo.save(po);

            InventoryItem item = po.getRequisition().getItem();
            item.setCurrentStock(item.getCurrentStock() + goodReceivedQty);
            item.setUpdatedAt(LocalDateTime.now());
            inventoryRepo.save(item);
        } else {
            invoice.setMatchStatus("DISCREPANCY_FLAGGED");
            invoice.setDiscrepancyNotes(String.join(" | ", discrepancies));
        }

        return invoiceRepo.save(invoice);
    }
}