package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.*;
import com.procureai.core.model.*;
import com.procureai.core.repository.*;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.core.io.Resource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.util.*;

@Service
public class ProcurementOrchestratorService {

    private final InventoryItemRepository inventoryRepo;
    private final InventoryMovementRepository movementRepo;
    private final SupplierRepository supplierRepo;
    private final PurchaseRequisitionRepository requisitionRepo;
    private final QuotationRepository quotationRepo;
    private final PurchaseOrderRepository poRepo;
    private final GoodsReceiptRepository goodsReceiptRepo;
    private final InvoiceRepository invoiceRepo;
    private final RestClient aiRestClient;
    private final StringRedisTemplate redisTemplate;
    private final ObjectMapper objectMapper;

    private static final Path QUOTATION_ROOT = Path.of("uploads", "quotations").toAbsolutePath().normalize();
    private static final Path STAGED_ROOT = QUOTATION_ROOT.resolve("staged").normalize();

    private static final String PROVENANCE_REAL = "REAL_OPERATIONAL";
    private static final String PROVENANCE_SYNTHETIC = "SYNTHETIC_DEMO";
    private static final String PROVENANCE_MANUAL_TEST = "MANUAL_TEST";
    private static final Set<String> VALID_PUBLIC_PROVENANCES = Set.of(
            PROVENANCE_SYNTHETIC, PROVENANCE_MANUAL_TEST);
    public static final String DEMAND_SOURCE_DIRECT = "DIRECT_PRODUCTION_ISSUE";
    public static final String DEMAND_SOURCE_DERIVED_BOM = "DERIVED_BOM_DEMAND";

    public ProcurementOrchestratorService(
            InventoryItemRepository inventoryRepo,
            InventoryMovementRepository movementRepo,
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
        this.movementRepo = movementRepo;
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
    public InventoryMovement recordInventoryMovement(RecordMovementRequest req) {
        if (req == null || req.sku() == null || req.sku().isBlank()) {
            throw new IllegalArgumentException("SKU is required to record an inventory movement.");
        }
        if (req.movementType() == null || req.movementType().isBlank()) {
            throw new IllegalArgumentException("Movement type is required.");
        }
        if (req.quantity() == null || req.quantity() == 0) {
            throw new IllegalArgumentException("Quantity must be non-zero.");
        }

        InventoryItem item = inventoryRepo.findBySku(req.sku().trim())
                .orElseThrow(() -> new IllegalArgumentException("Unknown SKU: " + req.sku().trim()));

        String normalizedType = req.movementType().trim().toUpperCase(Locale.ROOT);
        int delta;

        switch (normalizedType) {
            case "SUPPLIER_RECEIPT" -> {
                if (req.quantity() <= 0) {
                    throw new IllegalArgumentException("Supplier receipt quantity must be positive.");
                }
                delta = req.quantity();
            }
            case "PRODUCTION_ISSUE", "DAMAGE_ADJUSTMENT" -> {
                if (req.quantity() <= 0) {
                    throw new IllegalArgumentException(normalizedType + " quantity must be positive.");
                }
                delta = -req.quantity();
            }
            case "CYCLE_ADJUSTMENT" -> {
                if (req.reason() == null || req.reason().isBlank()) {
                    throw new IllegalArgumentException("A reason is required for cycle adjustments.");
                }
                delta = req.quantity();
            }
            default -> throw new IllegalArgumentException("Unsupported movement type: " + req.movementType());
        }

        String refCode = (req.referenceCode() == null || req.referenceCode().isBlank())
                ? null : req.referenceCode().trim();
        String reasonText = (req.reason() == null || req.reason().isBlank())
                ? "Manual ledger entry (" + normalizedType + ")" : req.reason().trim();
        String provenance = resolveMovementProvenance(req.dataProvenance(), refCode, reasonText);
        LocalDate movementDate = req.movementDate() != null ? req.movementDate() : LocalDate.now();
        if (movementDate.isAfter(LocalDate.now())) {
            throw new IllegalArgumentException("Movement date cannot be in the future: " + movementDate);
        }

        String demandSource = "PRODUCTION_ISSUE".equals(normalizedType) ? DEMAND_SOURCE_DIRECT : null;

        return recordInventoryMovementInternal(
                item, normalizedType, delta, refCode, reasonText, provenance, demandSource, movementDate);
    }

    /**
     * Records a derived component PRODUCTION_ISSUE created from expanding a demo BOM work order.
     * Strictly separates DERIVED_BOM_DEMAND from DIRECT_PRODUCTION_ISSUE and forbids REAL_OPERATIONAL.
     */
    @Transactional
    public InventoryMovement recordDerivedBomIssueMovement(
            String sku,
            int quantity,
            String workOrderCode,
            String reason,
            String requestedProvenance,
            LocalDate movementDate) {
        if (sku == null || sku.isBlank()) {
            throw new IllegalArgumentException("Component SKU is required for BOM demand issue.");
        }
        if (quantity <= 0) {
            throw new IllegalArgumentException("Derived BOM issue quantity must be positive.");
        }
        if (workOrderCode == null || workOrderCode.isBlank()) {
            throw new IllegalArgumentException("Work order code is required for BOM demand issue.");
        }

        String normProv = (requestedProvenance == null || requestedProvenance.isBlank())
                ? PROVENANCE_SYNTHETIC
                : requestedProvenance.trim().toUpperCase(Locale.ROOT);
        if (PROVENANCE_REAL.equals(normProv) || !VALID_PUBLIC_PROVENANCES.contains(normProv)) {
            throw new IllegalArgumentException(
                    "Demo BOM movements cannot be labeled REAL_OPERATIONAL; allowed: SYNTHETIC_DEMO, MANUAL_TEST.");
        }

        LocalDate effectiveDate = movementDate != null ? movementDate : LocalDate.now();
        if (effectiveDate.isAfter(LocalDate.now())) {
            throw new IllegalArgumentException("Work order date cannot be in the future: " + effectiveDate);
        }

        InventoryItem item = inventoryRepo.findBySku(sku.trim())
                .orElseThrow(() -> new IllegalArgumentException("Unknown component SKU: " + sku.trim()));

        String reasonText = (reason == null || reason.isBlank())
                ? "[" + normProv + "] Derived BOM demand from work order " + workOrderCode.trim()
                : reason.trim();

        return recordInventoryMovementInternal(
                item,
                "PRODUCTION_ISSUE",
                -quantity,
                workOrderCode.trim(),
                reasonText,
                normProv,
                DEMAND_SOURCE_DERIVED_BOM,
                effectiveDate
        );
    }

    /**
     * Trusted backend entry point for verified operational production workflows.
     * Not exposed on the generic browser movement endpoint so REAL_OPERATIONAL cannot be self-declared.
     */
    @Transactional
    public InventoryMovement recordTrustedOperationalMovement(
            String sku,
            String movementType,
            int quantity,
            String referenceCode,
            String reason,
            LocalDate movementDate) {
        if (sku == null || sku.isBlank()) {
            throw new IllegalArgumentException("SKU is required to record an operational movement.");
        }
        if (movementType == null || movementType.isBlank()) {
            throw new IllegalArgumentException("Movement type is required.");
        }
        if (quantity == 0) {
            throw new IllegalArgumentException("Quantity must be non-zero.");
        }
        if (referenceCode == null || referenceCode.isBlank()) {
            throw new IllegalArgumentException("Operational reference code is required for REAL_OPERATIONAL movements.");
        }
        if (reason == null || reason.isBlank()) {
            throw new IllegalArgumentException("Operational reason is required for REAL_OPERATIONAL movements.");
        }
        String cleanRef = referenceCode.trim();
        String cleanReason = reason.trim();
        if (hasSyntheticMarkers(cleanRef, cleanReason) || "WO-104".equalsIgnoreCase(cleanRef)) {
            throw new IllegalArgumentException("Cannot record synthetic or test markers as REAL_OPERATIONAL.");
        }

        InventoryItem item = inventoryRepo.findBySku(sku.trim())
                .orElseThrow(() -> new IllegalArgumentException("Unknown SKU: " + sku.trim()));

        String normalizedType = movementType.trim().toUpperCase(Locale.ROOT);
        int delta = switch (normalizedType) {
            case "SUPPLIER_RECEIPT" -> {
                if (quantity <= 0) throw new IllegalArgumentException("Supplier receipt quantity must be positive.");
                yield quantity;
            }
            case "PRODUCTION_ISSUE", "DAMAGE_ADJUSTMENT" -> {
                if (quantity <= 0) throw new IllegalArgumentException(normalizedType + " quantity must be positive.");
                yield -quantity;
            }
            case "CYCLE_ADJUSTMENT" -> quantity;
            default -> throw new IllegalArgumentException("Unsupported movement type: " + movementType);
        };

        LocalDate effectiveDate = movementDate != null ? movementDate : LocalDate.now();
        if (effectiveDate.isAfter(LocalDate.now())) {
            throw new IllegalArgumentException("Movement date cannot be in the future: " + effectiveDate);
        }

        String demandSource = "PRODUCTION_ISSUE".equals(normalizedType) ? DEMAND_SOURCE_DIRECT : null;

        return recordInventoryMovementInternal(
                item, normalizedType, delta, cleanRef, cleanReason, PROVENANCE_REAL, demandSource, effectiveDate);
    }

    private boolean hasSyntheticMarkers(String referenceCode, String reason) {
        String combined = ((reason != null ? reason : "") + " " + (referenceCode != null ? referenceCode : ""))
                .toUpperCase(Locale.ROOT);
        return combined.contains("[SYNTHETIC_DEMO]")
                || combined.contains("SYNTHETIC")
                || combined.contains("SYN-WO-");
    }

    private String resolveMovementProvenance(String requestedProvenance, String referenceCode, String reason) {
        boolean syntheticDetected = hasSyntheticMarkers(referenceCode, reason);
        if (requestedProvenance != null && !requestedProvenance.isBlank()) {
            String normalized = requestedProvenance.trim().toUpperCase(Locale.ROOT);
            if (PROVENANCE_REAL.equals(normalized)) {
                throw new IllegalArgumentException(
                        "REAL_OPERATIONAL provenance cannot be self-declared via the generic movement endpoint; "
                                + "only trusted backend production workflows may record REAL_OPERATIONAL movements.");
            }
            if (!VALID_PUBLIC_PROVENANCES.contains(normalized)) {
                throw new IllegalArgumentException(
                        "Unsupported dataProvenance: " + requestedProvenance
                                + ". Allowed values for generic entry: MANUAL_TEST, SYNTHETIC_DEMO.");
            }
            return normalized;
        }
        // Never infer REAL_OPERATIONAL merely because synthetic markers are absent.
        return syntheticDetected ? PROVENANCE_SYNTHETIC : PROVENANCE_MANUAL_TEST;
    }

    private LocalDate effectiveMovementDate(InventoryMovement movement) {
        if (movement.getMovementDate() != null) {
            return movement.getMovementDate();
        }
        return movement.getCreatedAt() != null ? movement.getCreatedAt().toLocalDate() : LocalDate.now();
    }

    private InventoryMovement recordInventoryMovementInternal(
            InventoryItem item,
            String movementType,
            int quantityDelta,
            String referenceCode,
            String reason,
            String dataProvenance,
            String demandSource,
            LocalDate movementDate) {
        if (quantityDelta == 0) {
            throw new IllegalArgumentException("Movement quantity delta cannot be zero.");
        }
        int currentStock = item.getCurrentStock() != null ? item.getCurrentStock() : 0;
        int nextStock;
        try {
            nextStock = Math.addExact(currentStock, quantityDelta);
        } catch (ArithmeticException ex) {
            throw new IllegalArgumentException("Stock update overflows integer limits.");
        }
        if (nextStock < 0) {
            throw new IllegalArgumentException(
                    "Insufficient stock for SKU " + item.getSku()
                            + ": available " + currentStock + ", requested change " + quantityDelta + ".");
        }

        LocalDateTime now = LocalDateTime.now();
        item.setCurrentStock(nextStock);
        item.setUpdatedAt(now);
        inventoryRepo.save(item);

        InventoryMovement movement = new InventoryMovement();
        movement.setItem(item);
        movement.setSku(item.getSku());
        movement.setMovementType(movementType);
        movement.setQuantityDelta(quantityDelta);
        movement.setStockAfter(nextStock);
        movement.setReferenceCode(referenceCode);
        movement.setReason(reason);
        movement.setDataProvenance(dataProvenance != null ? dataProvenance : PROVENANCE_MANUAL_TEST);
        movement.setDemandSource(demandSource);
        movement.setMovementDate(movementDate != null ? movementDate : now.toLocalDate());
        movement.setCreatedAt(now);
        return movementRepo.save(movement);
    }

    public List<InventoryMovement> getMovementsForSku(String sku, LocalDate from, LocalDate to) {
        if (sku == null || sku.isBlank()) {
            throw new IllegalArgumentException("SKU is required.");
        }
        String cleanSku = sku.trim();
        if (from != null && to != null) {
            if (from.isAfter(to)) {
                throw new IllegalArgumentException("'from' date cannot be after 'to' date.");
            }
            return movementRepo.findBySkuAndMovementDateBetweenOrderByMovementDateDescCreatedAtDescIdDesc(
                    cleanSku, from, to);
        }
        if (from != null) {
            return movementRepo.findBySkuOrderByMovementDateDescCreatedAtDescIdDesc(cleanSku).stream()
                    .filter(m -> !effectiveMovementDate(m).isBefore(from))
                    .toList();
        }
        if (to != null) {
            return movementRepo.findBySkuOrderByMovementDateDescCreatedAtDescIdDesc(cleanSku).stream()
                    .filter(m -> !effectiveMovementDate(m).isAfter(to))
                    .toList();
        }
        return movementRepo.findBySkuOrderByMovementDateDescCreatedAtDescIdDesc(cleanSku);
    }

    public List<DailyDemandPointDto> getDailyProductionDemand(String sku, LocalDate from, LocalDate to) {
        List<InventoryMovement> rows = getMovementsForSku(sku, from, to);
        Map<LocalDate, int[]> dailyAgg = new TreeMap<>();

        for (InventoryMovement m : rows) {
            if (!"PRODUCTION_ISSUE".equalsIgnoreCase(m.getMovementType())) {
                continue;
            }
            if (!PROVENANCE_REAL.equalsIgnoreCase(m.getDataProvenance())) {
                continue;
            }
            if (DEMAND_SOURCE_DERIVED_BOM.equalsIgnoreCase(m.getDemandSource())) {
                continue;
            }
            LocalDate day = effectiveMovementDate(m);
            int issuedUnits = Math.abs(m.getQuantityDelta() != null ? m.getQuantityDelta() : 0);
            int[] bucket = dailyAgg.computeIfAbsent(day, k -> new int[]{0, 0});
            bucket[0] += issuedUnits;
            bucket[1] += 1;
        }

        List<DailyDemandPointDto> result = new ArrayList<>();
        for (Map.Entry<LocalDate, int[]> entry : dailyAgg.entrySet()) {
            result.add(new DailyDemandPointDto(
                    entry.getKey().toString(),
                    entry.getValue()[0],
                    entry.getValue()[1]
            ));
        }
        return result;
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

    private boolean isComponentMatchingRequisition(String extractedProductName, PurchaseRequisition pr) {
        if (extractedProductName == null || extractedProductName.isBlank() || pr == null || pr.getItem() == null) {
            return false;
        }
        String extracted = extractedProductName.toLowerCase(Locale.ROOT);
        String itemName = pr.getItem().getName() != null ? pr.getItem().getName().toLowerCase(Locale.ROOT) : "";
        String sku = pr.getItem().getSku() != null ? pr.getItem().getSku().toLowerCase(Locale.ROOT) : "";

        if (!sku.isBlank() && extracted.contains(sku)) {
            return true;
        }

        String[][] groups = {
            {"battery", "li-ion", "wh"},
            {"ssd", "nvme"},
            {"processor", "cpu", "core i7", "intel"},
            {"display", "oled", "lcd", "fhd", "panel"},
            {"webcam", "camera", "4k", "autofocus", "cam"}
        };

        for (String[] group : groups) {
            boolean quoteHasKeyword = false;
            boolean reqHasKeyword = false;
            for (String kw : group) {
                if (extracted.contains(kw)) quoteHasKeyword = true;
                if (itemName.contains(kw)) reqHasKeyword = true;
            }
            if (quoteHasKeyword && reqHasKeyword) {
                return true;
            }
        }
        return false;
    }

    private String sanitizePdfFileName(String rawName) {
        String baseName = Path.of(rawName != null && !rawName.isBlank() ? rawName : "quote.pdf")
                .getFileName()
                .toString()
                .replaceAll("[^a-zA-Z0-9._-]", "_");
        if (!baseName.toLowerCase(Locale.ROOT).endsWith(".pdf")) {
            throw new IllegalArgumentException("Only .pdf quotation files are supported.");
        }
        return baseName;
    }

    private Path resolveSafeStagedPdf(String draftId) {
        if (draftId == null || draftId.isBlank()) {
            return null;
        }
        String cleanId = draftId.replaceAll("[^a-zA-Z0-9-]", "");
        if (cleanId.isBlank()) {
            throw new IllegalArgumentException("Invalid quotation draft ID.");
        }
        Path stagedFile = STAGED_ROOT.resolve(cleanId + ".pdf").normalize();
        if (!stagedFile.startsWith(STAGED_ROOT)) {
            throw new SecurityException("Invalid staged quotation path.");
        }
        return stagedFile;
    }

    private Path promoteStagedPdf(String draftId) throws IOException {
        Path stagedFile = resolveSafeStagedPdf(draftId);
        if (stagedFile == null || !Files.exists(stagedFile)) {
            return null;
        }
        Files.createDirectories(QUOTATION_ROOT);
        Path finalFile = QUOTATION_ROOT.resolve(stagedFile.getFileName().toString()).normalize();
        if (!finalFile.startsWith(QUOTATION_ROOT)) {
            throw new SecurityException("Invalid quotation storage path.");
        }
        Files.move(stagedFile, finalFile, StandardCopyOption.REPLACE_EXISTING);
        return finalFile;
    }

    public QuotationPreviewDto extractQuotationPreview(Integer requisitionId, MultipartFile file) throws IOException {
        PurchaseRequisition pr = requisitionRepo.findById(requisitionId)
                .orElseThrow(() -> new IllegalArgumentException("Requisition not found: " + requisitionId));

        if ("CONVERTED_TO_PO".equals(pr.getStatus())) {
            throw new IllegalStateException("Requisition #" + requisitionId + " is already converted to a Purchase Order.");
        }
        if (file == null || file.isEmpty()) {
            throw new IllegalArgumentException("Uploaded PDF file must not be empty.");
        }

        String safeFileName = sanitizePdfFileName(file.getOriginalFilename());
        Files.createDirectories(STAGED_ROOT);
        String draftId = UUID.randomUUID().toString();
        Path stagedFile = STAGED_ROOT.resolve(draftId + ".pdf").normalize();
        if (!stagedFile.startsWith(STAGED_ROOT)) {
            throw new SecurityException("Invalid staged quotation path.");
        }
        file.transferTo(stagedFile.toFile());

        byte[] pdfBytes = Files.readAllBytes(stagedFile);
        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("file", new ByteArrayResource(pdfBytes) {
            @Override
            public String getFilename() {
                return safeFileName;
            }
        });

        String rawExtract = aiRestClient.post()
                .uri("/api/ai/extract-quotation")
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(body)
                .retrieve()
                .body(String.class);

        ExtractedQuotationDto extracted = objectMapper.readValue(rawExtract, ExtractedQuotationDto.class);

        List<String> missingFields = new ArrayList<>();
        List<String> warnings = new ArrayList<>();

        String supplierName = extracted.getSupplierName() != null ? extracted.getSupplierName().trim() : null;
        String productName = extracted.getProductName() != null ? extracted.getProductName().trim() : null;
        Integer qty = extracted.getQuantity();
        BigDecimal unitPrice = extracted.getUnitPrice();
        BigDecimal totalPrice = extracted.getTotalPrice();
        Integer deliveryDays = extracted.getDeliveryDays();
        String paymentTerms = extracted.getPaymentTerms() != null ? extracted.getPaymentTerms().trim() : null;

        if (supplierName == null || supplierName.isBlank()) {
            missingFields.add("supplierName");
            warnings.add("Supplier name was not clearly extracted; enter or verify before saving.");
        }
        if (productName == null || productName.isBlank()) {
            missingFields.add("productName");
            warnings.add("Product name was not clearly extracted; verify against requisition item '" + pr.getItem().getName() + "'.");
        } else if (!isComponentMatchingRequisition(productName, pr)) {
            warnings.add("Component mismatch: '" + productName + "' does not match Requisition #"
                    + requisitionId + " (" + pr.getItem().getName() + ").");
        }
        if (qty == null || qty <= 0) {
            missingFields.add("quantity");
            warnings.add("Quantity is missing or <= 0; review before saving.");
        }
        if (unitPrice == null || unitPrice.compareTo(BigDecimal.ZERO) <= 0) {
            missingFields.add("unitPrice");
            warnings.add("Unit price is missing or <= 0; review before saving.");
        }
        if (totalPrice == null || totalPrice.compareTo(BigDecimal.ZERO) <= 0) {
            missingFields.add("totalPrice");
            warnings.add("Total price is missing or <= 0; review before saving.");
        }
        if (deliveryDays == null || deliveryDays < 1) {
            missingFields.add("deliveryDays");
            warnings.add("Delivery days is missing or < 1; review before saving.");
        }
        if (paymentTerms == null || paymentTerms.isBlank()) {
            missingFields.add("paymentTerms");
            warnings.add("Payment terms were not extracted; defaulting to reviewable value.");
        }

        QuotationArithmeticCheckDto arithmeticCheck = null;
        if (qty != null && qty > 0 && unitPrice != null && unitPrice.compareTo(BigDecimal.ZERO) > 0 && totalPrice != null) {
            BigDecimal expectedTotal = unitPrice.multiply(BigDecimal.valueOf(qty));
            BigDecimal diff = expectedTotal.subtract(totalPrice).abs();
            boolean matches = diff.compareTo(new BigDecimal("0.05")) <= 0;
            arithmeticCheck = new QuotationArithmeticCheckDto(
                    qty,
                    unitPrice.doubleValue(),
                    totalPrice.doubleValue(),
                    expectedTotal.doubleValue(),
                    matches,
                    diff.doubleValue()
            );
            if (!matches) {
                warnings.add(String.format(
                        "Arithmetic mismatch: %d × ₹%s = ₹%s, but extracted total is ₹%s (diff: ₹%s).",
                        qty, unitPrice.toPlainString(), expectedTotal.toPlainString(),
                        totalPrice.toPlainString(), diff.toPlainString()
                ));
            }
        }

        return new QuotationPreviewDto(
                draftId,
                safeFileName,
                supplierName,
                productName,
                qty,
                unitPrice != null ? unitPrice.doubleValue() : null,
                totalPrice != null ? totalPrice.doubleValue() : null,
                deliveryDays,
                paymentTerms,
                missingFields,
                warnings,
                arithmeticCheck
        );
    }

    @Transactional
    public List<Quotation> confirmAndSaveQuotation(Integer requisitionId, ConfirmQuotationRequest req) throws IOException {
        PurchaseRequisition pr = requisitionRepo.findById(requisitionId)
                .orElseThrow(() -> new IllegalArgumentException("Requisition not found: " + requisitionId));

        if ("CONVERTED_TO_PO".equals(pr.getStatus())) {
            throw new IllegalStateException("Requisition #" + requisitionId + " is already converted to a Purchase Order.");
        }
        if (req == null || req.supplierName() == null || req.supplierName().isBlank()) {
            throw new IllegalArgumentException("Supplier name is required before saving a quotation.");
        }
        if (!isComponentMatchingRequisition(req.productName(), pr)) {
            throw new IllegalArgumentException(
                    "Component mismatch: '" + req.productName()
                            + "' does not match Requisition #" + pr.getId() + " (" + pr.getItem().getName() + ").");
        }
        if (req.quantity() == null || req.quantity() <= 0) {
            throw new IllegalArgumentException("Quantity must be greater than 0.");
        }
        if (req.unitPrice() == null || req.unitPrice() <= 0) {
            throw new IllegalArgumentException("Unit price must be greater than 0.");
        }
        if (req.totalPrice() == null || req.totalPrice() <= 0) {
            throw new IllegalArgumentException("Total price must be greater than 0.");
        }
        if (req.deliveryDays() == null || req.deliveryDays() < 1) {
            throw new IllegalArgumentException("Delivery days must be at least 1.");
        }

        String trimmedSupplier = req.supplierName().trim();
        Supplier supplier = supplierRepo.findByNameIgnoreCase(trimmedSupplier)
                .orElseGet(() -> {
                    Supplier s = new Supplier();
                    s.setName(trimmedSupplier);
                    s.setContactEmail("quotes@" + trimmedSupplier.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]", "") + ".com");
                    s.setOnTimeDeliveryRate(new BigDecimal("88.00"));
                    s.setQualityRating(new BigDecimal("4.50"));
                    s.setTotalOrdersFulfilled(15);
                    return supplierRepo.save(s);
                });

        Path promotedPdf = promoteStagedPdf(req.draftId());

        Quotation quote = new Quotation();
        quote.setRequisition(pr);
        quote.setSupplier(supplier);
        quote.setUnitPrice(BigDecimal.valueOf(req.unitPrice()));
        quote.setTotalPrice(BigDecimal.valueOf(req.totalPrice()));
        quote.setDeliveryDays(req.deliveryDays());
        quote.setPaymentTerms(
                (req.paymentTerms() == null || req.paymentTerms().isBlank()) ? "Net 30" : req.paymentTerms().trim()
        );
        quote.setRawPdfPath(promotedPdf != null ? promotedPdf.toString() : null);
        quotationRepo.save(quote);

        return rankQuotationsInternal(pr);
    }

    public ResponseEntity<Resource> getQuotationDocumentResource(Integer quotationId) throws IOException {
        Quotation q = quotationRepo.findById(quotationId)
                .orElseThrow(() -> new IllegalArgumentException("Quotation not found: " + quotationId));

        if (q.getRawPdfPath() == null || q.getRawPdfPath().isBlank()) {
            return ResponseEntity.notFound().build();
        }

        Path candidate = Path.of(q.getRawPdfPath()).toAbsolutePath().normalize();
        if (!candidate.startsWith(QUOTATION_ROOT) || !Files.exists(candidate)) {
            return ResponseEntity.notFound().build();
        }

        ByteArrayResource resource = new ByteArrayResource(Files.readAllBytes(candidate));
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .header(HttpHeaders.CONTENT_DISPOSITION, "inline; filename=\"" + candidate.getFileName() + "\"")
                .body(resource);
    }

    private List<Quotation> rankQuotationsInternal(PurchaseRequisition pr) throws IOException {
        Integer requisitionId = pr.getId();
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

        if (!isComponentMatchingRequisition(extracted.getProductName(), pr)) {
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

        return rankQuotationsInternal(pr);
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

            if (goodReceivedQty > 0) {
                InventoryItem item = po.getRequisition().getItem();
                recordInventoryMovementInternal(
                        item,
                        "SUPPLIER_RECEIPT",
                        goodReceivedQty,
                        po.getPoNumber(),
                        "3-Way Match verified for invoice " + req.getInvoiceNumber(),
                        PROVENANCE_MANUAL_TEST,
                        null,
                        LocalDate.now()
                );
            }
        } else {
            invoice.setMatchStatus("DISCREPANCY_FLAGGED");
            invoice.setDiscrepancyNotes(String.join(" | ", discrepancies));
        }

        return invoiceRepo.save(invoice);
    }
}