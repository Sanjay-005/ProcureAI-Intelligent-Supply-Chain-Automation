package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Entity
@Table(name = "quotations")
@Data
public class Quotation {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @ManyToOne
    @JoinColumn(name = "requisition_id")
    private PurchaseRequisition requisition;

    @ManyToOne
    @JoinColumn(name = "supplier_id")
    private Supplier supplier;

    @Column(name = "unit_price", nullable = false)
    private BigDecimal unitPrice;

    @Column(name = "total_price", nullable = false)
    private BigDecimal totalPrice;

    @Column(name = "delivery_days", nullable = false)
    private Integer deliveryDays;

    @Column(name = "payment_terms")
    private String paymentTerms;

    @Column(name = "ai_overall_score")
    private BigDecimal aiOverallScore;

    @Column(name = "ai_recommendation_reason")
    private String aiRecommendationReason;

    @Column(name = "raw_pdf_path")
    private String rawPdfPath;

    @Column(name = "is_selected")
    private Boolean isSelected = false;

    @Column(name = "created_at")
    private LocalDateTime createdAt = LocalDateTime.now();
}