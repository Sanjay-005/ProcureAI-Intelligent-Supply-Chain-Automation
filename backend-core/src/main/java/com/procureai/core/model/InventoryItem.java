package com.procureai.core.model;

import jakarta.persistence.*;
import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Entity
@Table(name = "inventory_items")
@Data
public class InventoryItem {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @Column(unique = true, nullable = false)
    private String sku;

    @Column(nullable = false)
    private String name;

    private String category;

    @Column(name = "current_stock", nullable = false)
    private Integer currentStock;

    @Column(name = "reorder_threshold", nullable = false)
    private Integer reorderThreshold;

    @Column(name = "avg_daily_consumption")
    private BigDecimal avgDailyConsumption;

    @Column(name = "unit_cost_estimate")
    private BigDecimal unitCostEstimate;

    @Column(name = "updated_at")
    private LocalDateTime updatedAt = LocalDateTime.now();
}