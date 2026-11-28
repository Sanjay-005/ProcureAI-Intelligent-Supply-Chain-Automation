package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.StockoutForecastResponse;
import com.procureai.core.model.InventoryItem;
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
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class ProcurementOrchestratorServiceTest {

    @Mock private InventoryItemRepository inventoryRepo;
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
}
