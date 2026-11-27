package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Entity
@Table(name = "invoices")
@Data
public class Invoice {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @Column(name = "invoice_number", unique = true, nullable = false)
    private String invoiceNumber;

    @ManyToOne
    @JoinColumn(name = "po_id")
    private PurchaseOrder purchaseOrder;

    @Column(name = "extracted_quantity", nullable = false)
    private Integer extractedQuantity;

    @Column(name = "extracted_unit_price", nullable = false)
    private BigDecimal extractedUnitPrice;

    @Column(name = "extracted_total_amount", nullable = false)
    private BigDecimal extractedTotalAmount;

    @Column(name = "match_status")
    private String matchStatus = "PENDING";

    @Column(name = "discrepancy_notes")
    private String discrepancyNotes;

    @Column(name = "created_at")
    private LocalDateTime createdAt = LocalDateTime.now();
}