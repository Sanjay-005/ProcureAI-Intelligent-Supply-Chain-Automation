package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Entity
@Table(name = "suppliers")
@Data
public class Supplier {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @Column(nullable = false)
    private String name;

    @Column(name = "contact_email", nullable = false)
    private String contactEmail;

    @Column(name = "on_time_delivery_rate")
    private BigDecimal onTimeDeliveryRate;

    @Column(name = "quality_rating")
    private BigDecimal qualityRating;

    @Column(name = "total_orders_fulfilled")
    private Integer totalOrdersFulfilled;

    @Column(name = "created_at")
    private LocalDateTime createdAt = LocalDateTime.now();
}