package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Entity
@Table(name = "purchase_requisitions")
@Data
public class PurchaseRequisition {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @ManyToOne
    @JoinColumn(name = "item_id")
    private InventoryItem item;

    @Column(name = "requested_quantity", nullable = false)
    private Integer requestedQuantity;

    @Column(name = "estimated_total_amount", nullable = false)
    private BigDecimal estimatedTotalAmount;

    @Column(nullable = false)
    private String status = "OPEN";

    @Column(name = "required_approver_role")
    private String requiredApproverRole;

    @Column(name = "created_by")
    private Integer createdBy;

    @Column(name = "approved_by")
    private Integer approvedBy;

    @Column(name = "created_at")
    private LocalDateTime createdAt = LocalDateTime.now();
}