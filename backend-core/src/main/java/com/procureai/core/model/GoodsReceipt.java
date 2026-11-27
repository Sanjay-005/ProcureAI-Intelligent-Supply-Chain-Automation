package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.time.LocalDateTime;

@Entity
@Table(name = "goods_receipts")
@Data
public class GoodsReceipt {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @OneToOne
    @JoinColumn(name = "po_id", unique = true)
    private PurchaseOrder purchaseOrder;

    @Column(name = "received_quantity", nullable = false)
    private Integer receivedQuantity;

    @Column(name = "damaged_quantity")
    private Integer damagedQuantity = 0;

    @Column(name = "received_by")
    private Integer receivedBy;

    @Column(name = "received_at")
    private LocalDateTime receivedAt = LocalDateTime.now();
}