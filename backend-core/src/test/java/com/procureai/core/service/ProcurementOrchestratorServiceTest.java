package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.DailyDemandPointDto;
import com.procureai.core.dto.ProcurementDtos.RecordMovementRequest;
import com.procureai.core.dto.ProcurementDtos.StockoutForecastResponse;
import com.procureai.core.model.InventoryItem;
import com.procureai.core.model.InventoryMovement;
import com.procureai.core.model.PurchaseRequisition;
import com.procureai.core.repository.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;
import org.springframework.web.client.RestClient;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class ProcurementOrchestratorServiceTest {

    @Mock private InventoryItemRepository inventoryRepo;
    @Mock private InventoryMovementRepository movementRepo;
    @Mock private SupplierRepository supplierRepo;
    @Mock private PurchaseRequisitionRepository requisitionRepo;
    @Mock private QuotationRepository quotationRepo;
    @Mock private PurchaseOrderRepository poRepo;
    @Mock private GoodsReceiptRepository goodsReceiptRepo;
    @Mock private InvoiceRepository invoiceRepo;
    @Mock private RestClient aiRestClient;
    @Mock private StringRedisTemplate redisTemplate;
    @Mock private ValueOperations<String, String> valueOperations;

    private ProcurementOrchestratorService service;

    @BeforeEach
    void setUp() {
        service = new ProcurementOrchestratorService(
                inventoryRepo,
                movementRepo,
                supplierRepo,
                requisitionRepo,
                quotationRepo,
                poRepo,
                goodsReceiptRepo,
                invoiceRepo,
                aiRestClient,
                redisTemplate,
                new ObjectMapper()
        );
    }

    @Test
    void approvalTiersMatchThresholds() {
        assertEquals("DEPT_MANAGER", service.determineApproverRole(new BigDecimal("9999.99")));
        assertEquals("PROCUREMENT_MGR", service.determineApproverRole(new BigDecimal("10000.00")));
        assertEquals("PROCUREMENT_MGR", service.determineApproverRole(new BigDecimal("100000.00")));
        assertEquals("SENIOR_MANAGEMENT", service.determineApproverRole(new BigDecimal("100000.01")));
    }

    @Test
    void unknownSkuThrowsIllegalArgumentException() {
        when(inventoryRepo.findBySku("MISSING-SKU")).thenReturn(Optional.empty());

        RuntimeException ex = assertThrows(
                RuntimeException.class,
                () -> service.evaluateInventoryAndAutoRequisition("MISSING-SKU")
        );
        assertTrue(ex.getCause() instanceof IllegalArgumentException || ex.getMessage().contains("Unknown SKU"));
    }

    @Test
    void doesNotCreateDuplicateRequisitionWhenActiveOneExists() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setName("65Wh Li-Ion Laptop Battery");
        item.setCurrentStock(85);
        item.setReorderThreshold(150);
        item.setAvgDailyConsumption(new BigDecimal("20.00"));
        item.setUnitCostEstimate(new BigDecimal("480.00"));

        PurchaseRequisition openPr = new PurchaseRequisition();
        openPr.setId(10);
        openPr.setItem(item);
        openPr.setStatus("OPEN");

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(requisitionRepo.findAll()).thenReturn(List.of(openPr));

        RestClient.RequestBodyUriSpec uriSpec = mock(RestClient.RequestBodyUriSpec.class);
        RestClient.RequestBodySpec bodySpec = mock(RestClient.RequestBodySpec.class);
        RestClient.ResponseSpec responseSpec = mock(RestClient.ResponseSpec.class);

        when(aiRestClient.post()).thenReturn(uriSpec);
        when(uriSpec.uri("/api/ai/forecast-stockout")).thenReturn(bodySpec);
        when(bodySpec.contentType(any())).thenReturn(bodySpec);
        when(bodySpec.body(any(Object.class))).thenReturn(bodySpec);
        when(bodySpec.retrieve()).thenReturn(responseSpec);
        when(responseSpec.body(String.class)).thenReturn(
                "{\"sku\":\"BAT-LI-65WH\",\"current_stock\":85,\"predicted_daily_demand\":20.0,"
                        + "\"estimated_days_until_stockout\":4.3,\"stockout_risk\":true,"
                        + "\"recommended_reorder_quantity\":200,\"reorder_point\":200.0,"
                        + "\"confidence_interval_status\":\"not_available\",\"explanation\":\"Reorder recommended\"}"
        );

        Map<String, Object> result = service.evaluateInventoryAndAutoRequisition("BAT-LI-65WH");

        assertEquals(false, result.get("auto_requisition_created"));
        assertSame(openPr, result.get("requisition"));
        verify(requisitionRepo, never()).save(any());
        StockoutForecastResponse fc = (StockoutForecastResponse) result.get("forecast");
        assertEquals(200.0, fc.getReorderPoint());
        assertEquals("not_available", fc.getConfidenceIntervalStatus());
    }

    @Test
    void alreadyConvertedRequisitionCannotBeReApproved() {
        PurchaseRequisition converted = new PurchaseRequisition();
        converted.setId(5);
        converted.setStatus("CONVERTED_TO_PO");

        when(requisitionRepo.findById(5)).thenReturn(Optional.of(converted));

        assertThrows(
                IllegalStateException.class,
                () -> service.approveAndGeneratePO(5, 3)
        );
        verify(poRepo, never()).save(any());
    }

    @Test
    void productionIssueUpdatesStockAndAppendsLedgerEntry() {
        InventoryItem item = new InventoryItem();
        item.setId(2);
        item.setSku("BAT-LI-65WH");
        item.setName("65Wh Li-Ion Laptop Battery");
        item.setCurrentStock(505);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> inv.getArgument(0));

        InventoryMovement saved = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 20, "WO-104", "Assembly batch")
        );

        assertEquals(485, item.getCurrentStock());
        assertEquals(-20, saved.getQuantityDelta());
        assertEquals(485, saved.getStockAfter());
        assertEquals("WO-104", saved.getReferenceCode());
        verify(inventoryRepo, times(1)).save(item);
        verify(movementRepo, times(1)).save(any(InventoryMovement.class));
    }

    @Test
    void productionIssueRejectsWhenStockInsufficient() {
        InventoryItem item = new InventoryItem();
        item.setId(2);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(10);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));

        assertThrows(
                IllegalArgumentException.class,
                () -> service.recordInventoryMovement(
                        new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 20, "WO-105", "Over-issue test")
                )
        );

        assertEquals(10, item.getCurrentStock());
        verify(inventoryRepo, never()).save(any());
        verify(movementRepo, never()).save(any());
    }

    @Test
    void dailyProductionDemandCountsOnlyRealOperationalProductionIssuesByMovementDate() {
        LocalDateTime enteredDay = LocalDateTime.of(2026, 11, 25, 10, 0);
        LocalDate eventDay = LocalDate.of(2026, 11, 20);

        InventoryMovement issue1 = new InventoryMovement();
        issue1.setSku("BAT-LI-65WH");
        issue1.setMovementType("PRODUCTION_ISSUE");
        issue1.setDataProvenance("REAL_OPERATIONAL");
        issue1.setMovementDate(eventDay);
        issue1.setQuantityDelta(-20);
        issue1.setCreatedAt(enteredDay);

        InventoryMovement issue2 = new InventoryMovement();
        issue2.setSku("BAT-LI-65WH");
        issue2.setMovementType("PRODUCTION_ISSUE");
        issue2.setDataProvenance("REAL_OPERATIONAL");
        issue2.setMovementDate(eventDay);
        issue2.setQuantityDelta(-15);
        issue2.setCreatedAt(enteredDay.plusHours(3));

        InventoryMovement syntheticIssue = new InventoryMovement();
        syntheticIssue.setSku("BAT-LI-65WH");
        syntheticIssue.setMovementType("PRODUCTION_ISSUE");
        syntheticIssue.setDataProvenance("SYNTHETIC_DEMO");
        syntheticIssue.setMovementDate(eventDay);
        syntheticIssue.setQuantityDelta(-22);
        syntheticIssue.setCreatedAt(enteredDay);

        InventoryMovement manualIssue = new InventoryMovement();
        manualIssue.setSku("BAT-LI-65WH");
        manualIssue.setMovementType("PRODUCTION_ISSUE");
        manualIssue.setDataProvenance("MANUAL_TEST");
        manualIssue.setMovementDate(eventDay);
        manualIssue.setQuantityDelta(-200);
        manualIssue.setCreatedAt(enteredDay);

        InventoryMovement derivedBom = new InventoryMovement();
        derivedBom.setSku("BAT-LI-65WH");
        derivedBom.setMovementType("PRODUCTION_ISSUE");
        derivedBom.setDataProvenance("REAL_OPERATIONAL");
        derivedBom.setDemandSource("DERIVED_BOM_DEMAND");
        derivedBom.setMovementDate(eventDay);
        derivedBom.setQuantityDelta(-40);
        derivedBom.setCreatedAt(enteredDay);

        InventoryMovement receipt = new InventoryMovement();
        receipt.setSku("BAT-LI-65WH");
        receipt.setMovementType("SUPPLIER_RECEIPT");
        receipt.setDataProvenance("REAL_OPERATIONAL");
        receipt.setMovementDate(eventDay);
        receipt.setQuantityDelta(100);
        receipt.setCreatedAt(enteredDay.plusHours(4));

        InventoryMovement damage = new InventoryMovement();
        damage.setSku("BAT-LI-65WH");
        damage.setMovementType("DAMAGE_ADJUSTMENT");
        damage.setDataProvenance("REAL_OPERATIONAL");
        damage.setMovementDate(eventDay);
        damage.setQuantityDelta(-5);
        damage.setCreatedAt(enteredDay.plusHours(5));

        when(movementRepo.findBySkuOrderByMovementDateDescCreatedAtDescIdDesc("BAT-LI-65WH"))
                .thenReturn(List.of(damage, receipt, derivedBom, manualIssue, syntheticIssue, issue2, issue1));

        List<DailyDemandPointDto> points = service.getDailyProductionDemand("BAT-LI-65WH", null, null);

        assertEquals(1, points.size());
        assertEquals("2026-11-20", points.get(0).date());
        assertEquals(35, points.get(0).productionIssuedUnits());
        assertEquals(2, points.get(0).movementCount());
    }

    @Test
    void supplierReceiptIncreasesStockAndAppendsPositiveDelta() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(85);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> inv.getArgument(0));

        InventoryMovement saved = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "SUPPLIER_RECEIPT", 120, "PO-2026-0001", "Restock")
        );

        assertEquals(205, item.getCurrentStock());
        assertEquals(120, saved.getQuantityDelta());
        assertEquals(205, saved.getStockAfter());
        assertEquals("SUPPLIER_RECEIPT", saved.getMovementType());
        verify(inventoryRepo, times(1)).save(item);
        verify(movementRepo, times(1)).save(any(InventoryMovement.class));
    }

    @Test
    void damageAdjustmentDecreasesStockAndAppendsNegativeDelta() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(85);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> inv.getArgument(0));

        InventoryMovement saved = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "DAMAGE_ADJUSTMENT", 5, "DMG-01", "Water damage")
        );

        assertEquals(80, item.getCurrentStock());
        assertEquals(-5, saved.getQuantityDelta());
        assertEquals(80, saved.getStockAfter());
    }

    @Test
    void cycleAdjustmentAllowsPositiveAndNegativeWithReason() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(100);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> inv.getArgument(0));

        InventoryMovement up = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "CYCLE_ADJUSTMENT", 12, "CC-01", "Physical count found 12 extra")
        );
        assertEquals(112, item.getCurrentStock());
        assertEquals(12, up.getQuantityDelta());
        assertEquals(112, up.getStockAfter());
        assertEquals("MANUAL_TEST", up.getDataProvenance());
        assertNull(up.getDemandSource());

        InventoryMovement down = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "CYCLE_ADJUSTMENT", -7, "CC-02", "Physical count shrinkage")
        );
        assertEquals(105, item.getCurrentStock());
        assertEquals(-7, down.getQuantityDelta());
        assertEquals(105, down.getStockAfter());
    }

    @Test
    void cycleAdjustmentRejectsMissingReason() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(100);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));

        assertThrows(
                IllegalArgumentException.class,
                () -> service.recordInventoryMovement(
                        new RecordMovementRequest("BAT-LI-65WH", "CYCLE_ADJUSTMENT", -5, "CC-03", "   ")
                )
        );
        assertEquals(100, item.getCurrentStock());
        verify(inventoryRepo, never()).save(any());
        verify(movementRepo, never()).save(any());
    }

    @Test
    void invalidQuantitiesUnknownSkuAndUnsupportedMovementTypeAreRejected() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(100);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.findBySku("NO-SUCH-SKU")).thenReturn(Optional.empty());

        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("NO-SUCH-SKU", "PRODUCTION_ISSUE", 5, "PROD-WO-1", "Valid")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 0, "PROD-WO-1", "Zero")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", -5, "PROD-WO-1", "Negative")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "SUPPLIER_RECEIPT", -10, "PO-1", "Negative")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "DAMAGE_ADJUSTMENT", -3, "DMG-1", "Negative")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "TRANSFER_OUT", 5, "TR-1", "Unsupported")));

        assertEquals(100, item.getCurrentStock());
        verify(inventoryRepo, never()).save(any());
        verify(movementRepo, never()).save(any());
    }

    @Test
    void insufficientStockRejectedForDamageAndNegativeCycleAdjustment() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(10);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));

        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "DAMAGE_ADJUSTMENT", 11, "DMG-02", "Exceeds stock")));
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "CYCLE_ADJUSTMENT", -15, "CC-04", "Cycle count below zero")));

        assertEquals(10, item.getCurrentStock());
        verify(inventoryRepo, never()).save(any());
        verify(movementRepo, never()).save(any());
    }

    @Test
    void movementProvenanceAndMovementDateRulesAreEnforced() {
        InventoryItem item = new InventoryItem();
        item.setId(1);
        item.setSku("BAT-LI-65WH");
        item.setCurrentStock(200);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(item));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> inv.getArgument(0));

        // Unspecified provenance must default to MANUAL_TEST (never REAL_OPERATIONAL)
        InventoryMovement unlabeled = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 10, "BATCH-99", "Line 1 usage")
        );
        assertEquals("MANUAL_TEST", unlabeled.getDataProvenance());
        assertEquals(LocalDate.now(), unlabeled.getMovementDate());

        // Synthetic marker without explicit provenance resolves to SYNTHETIC_DEMO
        InventoryMovement synthetic = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 10, "SYN-WO-999", "[SYNTHETIC_DEMO] seed", null, LocalDate.of(2026, 11, 28))
        );
        assertEquals("SYNTHETIC_DEMO", synthetic.getDataProvenance());
        assertEquals(LocalDate.of(2026, 11, 28), synthetic.getMovementDate());

        // Generic browser endpoint MUST reject self-declared REAL_OPERATIONAL
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 15, "PROD-WO-2026-042", "Assembly Line 2", "REAL_OPERATIONAL", LocalDate.now())));

        // Generic endpoint rejects unsupported provenance
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 5, "PROD-WO-1", "Test", "UNKNOWN_PROV", LocalDate.now())));

        // Reject future movement date on generic endpoint
        assertThrows(IllegalArgumentException.class, () -> service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 5, "PROD-WO-1", "Future", "MANUAL_TEST", LocalDate.now().plusDays(1))));

        // Trusted backend workflow method can record REAL_OPERATIONAL with clean reference & reason
        LocalDate occurred = LocalDate.now().minusDays(2);
        InventoryMovement real = service.recordTrustedOperationalMovement(
                "BAT-LI-65WH", "PRODUCTION_ISSUE", 15, "PROD-WO-2026-042", "Assembly Line 2", occurred
        );
        assertEquals("REAL_OPERATIONAL", real.getDataProvenance());
        assertEquals(occurred, real.getMovementDate());

        // Trusted workflow still rejects synthetic/test markers, missing reference/reason, and future dates
        assertThrows(IllegalArgumentException.class, () -> service.recordTrustedOperationalMovement(
                "BAT-LI-65WH", "PRODUCTION_ISSUE", 5, "WO-104", "Test", LocalDate.now()));
        assertThrows(IllegalArgumentException.class, () -> service.recordTrustedOperationalMovement(
                "BAT-LI-65WH", "PRODUCTION_ISSUE", 5, "", "Missing ref", LocalDate.now()));
        assertThrows(IllegalArgumentException.class, () -> service.recordTrustedOperationalMovement(
                "BAT-LI-65WH", "PRODUCTION_ISSUE", 5, "PROD-WO-1", "Future", LocalDate.now().plusDays(1)));
    }
}