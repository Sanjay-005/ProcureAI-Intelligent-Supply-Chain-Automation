package com.procureai.core.model;

import jakarta.persistence.*;

@Entity
@Table(name = "bom_components")
public class BomComponent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @ManyToOne(fetch = FetchType.EAGER, optional = false)
    @JoinColumn(name = "bom_product_id", nullable = false)
    private BomProduct bomProduct;

    @ManyToOne(fetch = FetchType.EAGER, optional = false)
    @JoinColumn(name = "item_id", nullable = false)
    private InventoryItem item;

    @Column(name = "component_sku", nullable = false, length = 50)
    private String componentSku;

    @Column(name = "quantity_per_unit", nullable = false)
    private Integer quantityPerUnit;

    public Integer getId() { return id; }
    public void setId(Integer id) { this.id = id; }
    public BomProduct getBomProduct() { return bomProduct; }
    public void setBomProduct(BomProduct bomProduct) { this.bomProduct = bomProduct; }
    public InventoryItem getItem() { return item; }
    public void setItem(InventoryItem item) { this.item = item; }
    public String getComponentSku() { return componentSku; }
    public void setComponentSku(String componentSku) { this.componentSku = componentSku; }
    public Integer getQuantityPerUnit() { return quantityPerUnit; }
    public void setQuantityPerUnit(Integer quantityPerUnit) { this.quantityPerUnit = quantityPerUnit; }
}
