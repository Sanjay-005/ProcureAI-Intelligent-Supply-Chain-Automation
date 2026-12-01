package com.procureai.core.model;

import jakarta.persistence.*;
import java.time.LocalDate;
import java.time.LocalDateTime;

@Entity
@Table(name = "demo_work_orders")
public class DemoWorkOrder {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @Column(name = "work_order_code", unique = true, nullable = false, length = 80)
    private String workOrderCode;

    @ManyToOne(fetch = FetchType.EAGER, optional = false)
    @JoinColumn(name = "bom_product_id", nullable = false)
    private BomProduct bomProduct;

    @Column(name = "finished_quantity", nullable = false)
    private Integer finishedQuantity;

    @Column(name = "work_order_date", nullable = false)
    private LocalDate workOrderDate;

    @Column(name = "data_provenance", nullable = false, length = 30)
    private String dataProvenance = "SYNTHETIC_DEMO";

    @Column(nullable = false, length = 30)
    private String status = "EXPANDED";

    @Column(length = 255)
    private String notes;

    @Column(name = "created_at", nullable = false)
    private LocalDateTime createdAt = LocalDateTime.now();

    public Integer getId() { return id; }
    public void setId(Integer id) { this.id = id; }
    public String getWorkOrderCode() { return workOrderCode; }
    public void setWorkOrderCode(String workOrderCode) { this.workOrderCode = workOrderCode; }
    public BomProduct getBomProduct() { return bomProduct; }
    public void setBomProduct(BomProduct bomProduct) { this.bomProduct = bomProduct; }
    public Integer getFinishedQuantity() { return finishedQuantity; }
    public void setFinishedQuantity(Integer finishedQuantity) { this.finishedQuantity = finishedQuantity; }
    public LocalDate getWorkOrderDate() { return workOrderDate; }
    public void setWorkOrderDate(LocalDate workOrderDate) { this.workOrderDate = workOrderDate; }
    public String getDataProvenance() { return dataProvenance; }
    public void setDataProvenance(String dataProvenance) { this.dataProvenance = dataProvenance; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public String getNotes() { return notes; }
    public void setNotes(String notes) { this.notes = notes; }
    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
