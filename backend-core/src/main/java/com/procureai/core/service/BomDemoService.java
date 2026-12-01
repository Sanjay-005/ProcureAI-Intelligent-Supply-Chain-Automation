package com.procureai.core.service;

import com.procureai.core.dto.ProcurementDtos.*;
import com.procureai.core.model.*;
import com.procureai.core.repository.BomComponentRepository;
import com.procureai.core.repository.BomProductRepository;
import com.procureai.core.repository.DemoWorkOrderRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

@Service
public class BomDemoService {

    private final BomProductRepository bomProductRepo;
    private final BomComponentRepository bomComponentRepo;
    private final DemoWorkOrderRepository workOrderRepo;
    private final ProcurementOrchestratorService orchestratorService;

    public BomDemoService(
            BomProductRepository bomProductRepo,
            BomComponentRepository bomComponentRepo,
            DemoWorkOrderRepository workOrderRepo,
            ProcurementOrchestratorService orchestratorService) {
        this.bomProductRepo = bomProductRepo;
        this.bomComponentRepo = bomComponentRepo;
        this.workOrderRepo = workOrderRepo;
        this.orchestratorService = orchestratorService;
    }

    public List<BomProductDto> listBomProducts() {
        List<BomProduct> products = bomProductRepo.findAll();
        List<BomProductDto> out = new ArrayList<>();
        for (BomProduct p : products) {
            List<BomComponent> components = bomComponentRepo.findByBomProductIdOrderByIdAsc(p.getId());
            List<BomComponentDto> compDtos = components.stream()
                    .map(c -> new BomComponentDto(
                            c.getComponentSku(),
                            c.getItem().getName(),
                            c.getQuantityPerUnit(),
                            c.getItem().getCurrentStock(),
                            c.getItem().getReorderThreshold()
                    ))
                    .toList();
            out.add(new BomProductDto(p.getId(), p.getProductCode(), p.getProductName(), p.isDemo(), compDtos));
        }
        return out;
    }

    public List<DemoWorkOrder> listWorkOrders() {
        return workOrderRepo.findAllByOrderByWorkOrderDateDescIdDesc();
    }

    /**
     * Expands a demo work order using the Bill of Materials:
     * finishedQuantity * quantityPerUnit = derived component demand.
     * Writes DERIVED_BOM_DEMAND movements atomically and never labels them REAL_OPERATIONAL.
     */
    @Transactional
    public BomWorkOrderExpansionResponse expandDemoWorkOrder(ExpandBomWorkOrderRequest req) {
        if (req == null || req.workOrderCode() == null || req.workOrderCode().isBlank()) {
            throw new IllegalArgumentException("Work order code is required.");
        }
        if (req.productCode() == null || req.productCode().isBlank()) {
            throw new IllegalArgumentException("BOM product code is required.");
        }
        if (req.finishedQuantity() == null || req.finishedQuantity() <= 0) {
            throw new IllegalArgumentException("Finished quantity must be greater than zero.");
        }

        String cleanWoCode = req.workOrderCode().trim();
        if (workOrderRepo.findByWorkOrderCode(cleanWoCode).isPresent()) {
            throw new IllegalArgumentException("Demo work order already exists: " + cleanWoCode);
        }

        String normProv = (req.dataProvenance() == null || req.dataProvenance().isBlank())
                ? "SYNTHETIC_DEMO"
                : req.dataProvenance().trim().toUpperCase(Locale.ROOT);
        if ("REAL_OPERATIONAL".equals(normProv)
                || (!"SYNTHETIC_DEMO".equals(normProv) && !"MANUAL_TEST".equals(normProv))) {
            throw new IllegalArgumentException(
                    "Demo BOM work orders only allow SYNTHETIC_DEMO or MANUAL_TEST provenance, never REAL_OPERATIONAL.");
        }

        LocalDate woDate = req.workOrderDate() != null ? req.workOrderDate() : LocalDate.now();
        if (woDate.isAfter(LocalDate.now())) {
            throw new IllegalArgumentException("Work order date cannot be in the future: " + woDate);
        }

        BomProduct product = bomProductRepo.findByProductCode(req.productCode().trim())
                .orElseThrow(() -> new IllegalArgumentException("Unknown BOM product: " + req.productCode().trim()));

        List<BomComponent> components = bomComponentRepo.findByBomProductIdOrderByIdAsc(product.getId());
        if (components.isEmpty()) {
            throw new IllegalStateException("BOM product " + product.getProductCode() + " has no component lines.");
        }

        DemoWorkOrder wo = new DemoWorkOrder();
        wo.setWorkOrderCode(cleanWoCode);
        wo.setBomProduct(product);
        wo.setFinishedQuantity(req.finishedQuantity());
        wo.setWorkOrderDate(woDate);
        wo.setDataProvenance(normProv);
        wo.setStatus("EXPANDED");
        wo.setNotes(req.notes() != null && !req.notes().isBlank()
                ? req.notes().trim()
                : "BOM expansion: " + req.finishedQuantity() + " x " + product.getProductCode());
        DemoWorkOrder savedWo = workOrderRepo.save(wo);

        List<BomComponentExpansionLineDto> expandedLines = new ArrayList<>();
        for (BomComponent comp : components) {
            int derivedQty;
            try {
                derivedQty = Math.multiplyExact(req.finishedQuantity(), comp.getQuantityPerUnit());
            } catch (ArithmeticException ex) {
                throw new IllegalArgumentException("Derived BOM demand overflows integer limits.");
            }

            InventoryItem item = comp.getItem();
            int stockBefore = item.getCurrentStock() != null ? item.getCurrentStock() : 0;
            String reason = String.format(
                    "[%s] BOM expansion %s (%d x %s @ %d/unit)",
                    normProv,
                    cleanWoCode,
                    req.finishedQuantity(),
                    product.getProductCode(),
                    comp.getQuantityPerUnit()
            );

            InventoryMovement movement = orchestratorService.recordDerivedBomIssueMovement(
                    comp.getComponentSku(),
                    derivedQty,
                    cleanWoCode,
                    reason,
                    normProv,
                    woDate
            );

            int stockAfter = movement.getStockAfter();
            int threshold = item.getReorderThreshold() != null ? item.getReorderThreshold() : 0;
            boolean belowThreshold = stockAfter < threshold;
            String reorderStatus = belowThreshold ? "REORDER_BELOW_THRESHOLD" : "OK";

            expandedLines.add(new BomComponentExpansionLineDto(
                    comp.getComponentSku(),
                    item.getName(),
                    comp.getQuantityPerUnit(),
                    derivedQty,
                    stockBefore,
                    stockAfter,
                    threshold,
                    belowThreshold,
                    reorderStatus,
                    movement.getId(),
                    movement.getMovementType(),
                    movement.getDemandSource(),
                    movement.getDataProvenance()
            ));
        }

        return new BomWorkOrderExpansionResponse(
                savedWo.getId(),
                savedWo.getWorkOrderCode(),
                product.getProductCode(),
                product.getProductName(),
                savedWo.getFinishedQuantity(),
                savedWo.getWorkOrderDate().toString(),
                savedWo.getDataProvenance(),
                ProcurementOrchestratorService.DEMAND_SOURCE_DERIVED_BOM,
                savedWo.getStatus(),
                expandedLines
        );
    }
}
