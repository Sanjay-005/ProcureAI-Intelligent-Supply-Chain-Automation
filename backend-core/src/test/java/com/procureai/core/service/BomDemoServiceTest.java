package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.BomWorkOrderExpansionResponse;
import com.procureai.core.dto.ProcurementDtos.ExpandBomWorkOrderRequest;
import com.procureai.core.model.*;
import com.procureai.core.repository.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.web.client.RestClient;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class BomDemoServiceTest {

    @Mock private BomProductRepository bomProductRepo;
    @Mock private BomComponentRepository bomComponentRepo;
    @Mock private DemoWorkOrderRepository workOrderRepo;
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

    private BomDemoService bomDemoService;

    @BeforeEach
    void setUp() {
        ProcurementOrchestratorService orchestratorService = new ProcurementOrchestratorService(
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
        bomDemoService = new BomDemoService(
                bomProductRepo,
                bomComponentRepo,
                workOrderRepo,
                orchestratorService
        );
    }

    @Test
    void bomExpansionMultipliesQuantitiesRecordsDerivedDemandAndReportsReorderStatus() {
        BomProduct product = new BomProduct();
        product.setId(2);
        product.setProductCode("LAPTOP-WORKSTATION-2BAT");
        product.setProductName("ABC Mobile Workstation Dual-Battery Pack (Demo BOM)");

        InventoryItem bat = new InventoryItem();
        bat.setId(1);
        bat.setSku("BAT-LI-65WH");
        bat.setName("65Wh Li-Ion Laptop Battery");
        bat.setCurrentStock(85);
        bat.setReorderThreshold(150);

        InventoryItem cpu = new InventoryItem();
        cpu.setId(2);
        cpu.setSku("CPU-I7-13700H");
        cpu.setName("Intel Core i7-13700H Processor");
        cpu.setCurrentStock(549);
        cpu.setReorderThreshold(100);

        BomComponent cBat = new BomComponent();
        cBat.setBomProduct(product);
        cBat.setItem(bat);
        cBat.setComponentSku("BAT-LI-65WH");
        cBat.setQuantityPerUnit(2);

        BomComponent cCpu = new BomComponent();
        cCpu.setBomProduct(product);
        cCpu.setItem(cpu);
        cCpu.setComponentSku("CPU-I7-13700H");
        cCpu.setQuantityPerUnit(1);

        when(workOrderRepo.findByWorkOrderCode("DEMO-WO-100")).thenReturn(Optional.empty());
        when(bomProductRepo.findByProductCode("LAPTOP-WORKSTATION-2BAT")).thenReturn(Optional.of(product));
        when(bomComponentRepo.findByBomProductIdOrderByIdAsc(2)).thenReturn(List.of(cBat, cCpu));
        when(workOrderRepo.save(any(DemoWorkOrder.class))).thenAnswer(inv -> {
            DemoWorkOrder w = inv.getArgument(0);
            w.setId(10);
            return w;
        });
        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(bat));
        when(inventoryRepo.findBySku("CPU-I7-13700H")).thenReturn(Optional.of(cpu));
        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> inv.getArgument(0));
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> {
            InventoryMovement m = inv.getArgument(0);
            m.setId("BAT-LI-65WH".equals(m.getSku()) ? 101 : 102);
            return m;
        });

        BomWorkOrderExpansionResponse res = bomDemoService.expandDemoWorkOrder(
                new ExpandBomWorkOrderRequest(
                        "DEMO-WO-100",
                        "LAPTOP-WORKSTATION-2BAT",
                        3,
                        LocalDate.of(2026, 12, 1),
                        "SYNTHETIC_DEMO",
                        "End-to-end demo run"
                )
        );

        assertEquals("DEMO-WO-100", res.workOrderCode());
        assertEquals("SYNTHETIC_DEMO", res.dataProvenance());
        assertEquals("DERIVED_BOM_DEMAND", res.demandSource());
        assertEquals(2, res.lines().size());

        // BAT-LI-65WH: 3 * 2 = 6 -> 85 - 6 = 79 (below 150 threshold)
        assertEquals("BAT-LI-65WH", res.lines().get(0).componentSku());
        assertEquals(6, res.lines().get(0).derivedQuantity());
        assertEquals(85, res.lines().get(0).stockBefore());
        assertEquals(79, res.lines().get(0).stockAfter());
        assertTrue(res.lines().get(0).belowReorderThreshold());
        assertEquals("DERIVED_BOM_DEMAND", res.lines().get(0).demandSource());

        // CPU-I7-13700H: 3 * 1 = 3 -> 549 - 3 = 546 (above 100 threshold)
        assertEquals("CPU-I7-13700H", res.lines().get(1).componentSku());
        assertEquals(3, res.lines().get(1).derivedQuantity());
        assertEquals(549, res.lines().get(1).stockBefore());
        assertEquals(546, res.lines().get(1).stockAfter());
        assertFalse(res.lines().get(1).belowReorderThreshold());
    }

    @Test
    void bomExpansionRejectsRealOperationalDuplicateWorkOrderAndInsufficientStock() {
        assertThrows(IllegalArgumentException.class, () -> bomDemoService.expandDemoWorkOrder(
                new ExpandBomWorkOrderRequest("DEMO-WO-101", "LAPTOP-PRO-15", 2, LocalDate.now(), "REAL_OPERATIONAL", "Nope")
        ));

        DemoWorkOrder existing = new DemoWorkOrder();
        existing.setWorkOrderCode("DEMO-WO-DUP");
        when(workOrderRepo.findByWorkOrderCode("DEMO-WO-DUP")).thenReturn(Optional.of(existing));
        assertThrows(IllegalArgumentException.class, () -> bomDemoService.expandDemoWorkOrder(
                new ExpandBomWorkOrderRequest("DEMO-WO-DUP", "LAPTOP-PRO-15", 2, LocalDate.now(), "MANUAL_TEST", "Dup")
        ));

        BomProduct product = new BomProduct();
        product.setId(1);
        product.setProductCode("LAPTOP-PRO-15");
        InventoryItem bat = new InventoryItem();
        bat.setSku("BAT-LI-65WH");
        bat.setName("Battery");
        bat.setCurrentStock(4);
        BomComponent cBat = new BomComponent();
        cBat.setBomProduct(product);
        cBat.setItem(bat);
        cBat.setComponentSku("BAT-LI-65WH");
        cBat.setQuantityPerUnit(2);

        when(workOrderRepo.findByWorkOrderCode("DEMO-WO-LOW")).thenReturn(Optional.empty());
        when(bomProductRepo.findByProductCode("LAPTOP-PRO-15")).thenReturn(Optional.of(product));
        when(bomComponentRepo.findByBomProductIdOrderByIdAsc(1)).thenReturn(List.of(cBat));
        when(workOrderRepo.save(any(DemoWorkOrder.class))).thenAnswer(inv -> inv.getArgument(0));
        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenReturn(Optional.of(bat));

        assertThrows(IllegalArgumentException.class, () -> bomDemoService.expandDemoWorkOrder(
                new ExpandBomWorkOrderRequest("DEMO-WO-LOW", "LAPTOP-PRO-15", 5, LocalDate.now(), "SYNTHETIC_DEMO", "Too large")
        ));
        assertEquals(4, bat.getCurrentStock());
        verify(movementRepo, never()).save(any());
    }
}
