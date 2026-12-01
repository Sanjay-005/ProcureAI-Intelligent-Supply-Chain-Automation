package com.procureai.core.controller;

import com.procureai.core.dto.ProcurementDtos.*;
import com.procureai.core.model.*;
import com.procureai.core.repository.*;
import com.procureai.core.service.BomDemoService;
import com.procureai.core.service.ProcurementOrchestratorService;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.Resource;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/procurement")
@RequiredArgsConstructor
public class ProcurementController {

    private final ProcurementOrchestratorService orchestratorService;
    private final BomDemoService bomDemoService;
    private final PurchaseRequisitionRepository requisitionRepo;
    private final QuotationRepository quotationRepo;
    private final PurchaseOrderRepository poRepo;
    private final InvoiceRepository invoiceRepo;
    private final SupplierRepository supplierRepo;

    @GetMapping("/inventory")
    public List<InventoryItem> getInventory() {
        return orchestratorService.getAllInventory();
    }

    @PostMapping("/inventory/{sku}/forecast")
    public ResponseEntity<?> forecastAndRequisition(@PathVariable String sku) {
        return ResponseEntity.ok(orchestratorService.evaluateInventoryAndAutoRequisition(sku));
    }

    @GetMapping("/suppliers")
    public List<Supplier> getSuppliers() {
        return supplierRepo.findAll();
    }

    @GetMapping("/requisitions")
    public List<PurchaseRequisition> getRequisitions() {
        return requisitionRepo.findAll();
    }

    @GetMapping("/requisitions/{id}/quotations")
    public List<Quotation> getQuotationsForRequisition(@PathVariable Integer id) {
        return quotationRepo.findByRequisitionIdOrderByAiOverallScoreDesc(id);
    }

    @PostMapping("/requisitions/{id}/quotations/upload")
    public ResponseEntity<List<Quotation>> uploadQuotation(
            @PathVariable Integer id,
            @RequestParam("file") MultipartFile file) throws IOException {
        return ResponseEntity.ok(orchestratorService.uploadAndRankQuotation(id, file));
    }

    @PostMapping("/requisitions/{reqId}/quotations/extract-preview")
    public ResponseEntity<QuotationPreviewDto> previewQuotation(
            @PathVariable Integer reqId,
            @RequestParam("file") MultipartFile file
    ) throws Exception {
        return ResponseEntity.ok(orchestratorService.extractQuotationPreview(reqId, file));
    }

    @PostMapping("/requisitions/{reqId}/quotations/confirm")
    public ResponseEntity<List<Quotation>> confirmQuotation(
            @PathVariable Integer reqId,
            @RequestBody ConfirmQuotationRequest request
    ) throws Exception {
        return ResponseEntity.ok(orchestratorService.confirmAndSaveQuotation(reqId, request));
    }

    @GetMapping("/quotations/{quotationId}/document")
    public ResponseEntity<Resource> downloadQuotationDocument(@PathVariable Integer quotationId) throws Exception {
        return orchestratorService.getQuotationDocumentResource(quotationId);
    }

    @PostMapping("/requisitions/{id}/submit-approval")
    public ResponseEntity<PurchaseRequisition> submitApproval(
            @PathVariable Integer id,
            @RequestParam Integer quotationId) {
        return ResponseEntity.ok(orchestratorService.submitForApproval(id, quotationId));
    }

    @PostMapping("/requisitions/{id}/approve")
    public ResponseEntity<PurchaseOrder> approveRequisition(
            @PathVariable Integer id,
            @RequestParam(defaultValue = "3") Integer approverId) {
        return ResponseEntity.ok(orchestratorService.approveAndGeneratePO(id, approverId));
    }

    @GetMapping("/purchase-orders")
    public List<PurchaseOrder> getPurchaseOrders() {
        return poRepo.findAll();
    }

    @PostMapping("/webhooks/shipment-status")
    public ResponseEntity<?> handleShipmentWebhook(@RequestBody ShipmentWebhookEvent event) {
        return ResponseEntity.ok(orchestratorService.processShipmentWebhook(event));
    }

    @PostMapping("/invoices/three-way-match")
    public ResponseEntity<Invoice> threeWayMatch(@RequestBody ThreeWayMatchRequest request) {
        return ResponseEntity.ok(orchestratorService.performThreeWayMatch(request));
    }

    @GetMapping("/invoices")
    public List<Invoice> getInvoices() {
        return invoiceRepo.findAll();
    }

    @PostMapping("/inventory/movements")
    public ResponseEntity<InventoryMovement> recordInventoryMovement(@RequestBody RecordMovementRequest request) {
        return ResponseEntity.ok(orchestratorService.recordInventoryMovement(request));
    }

    @GetMapping("/inventory/{sku}/movements")
    public List<InventoryMovement> getInventoryMovements(
            @PathVariable String sku,
            @RequestParam(required = false) LocalDate from,
            @RequestParam(required = false) LocalDate to) {
        return orchestratorService.getMovementsForSku(sku, from, to);
    }

    @GetMapping("/inventory/{sku}/demand-history")
    public List<DailyDemandPointDto> getInventoryDemandHistory(
            @PathVariable String sku,
            @RequestParam(required = false) LocalDate from,
            @RequestParam(required = false) LocalDate to) {
        return orchestratorService.getDailyProductionDemand(sku, from, to);
    }

    @GetMapping("/bom/products")
    public List<BomProductDto> getBomProducts() {
        return bomDemoService.listBomProducts();
    }

    @GetMapping("/bom/work-orders")
    public List<DemoWorkOrder> getBomWorkOrders() {
        return bomDemoService.listWorkOrders();
    }

    @PostMapping("/bom/work-orders/expand")
    public ResponseEntity<BomWorkOrderExpansionResponse> expandBomWorkOrder(
            @RequestBody ExpandBomWorkOrderRequest request) {
        return ResponseEntity.ok(bomDemoService.expandDemoWorkOrder(request));
    }
}