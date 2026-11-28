package com.procureai.core.repository;

import com.procureai.core.model.InventoryMovement;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDateTime;
import java.util.List;

public interface InventoryMovementRepository extends JpaRepository<InventoryMovement, Integer> {
    List<InventoryMovement> findBySkuOrderByCreatedAtDescIdDesc(String sku);
    List<InventoryMovement> findBySkuAndCreatedAtBetweenOrderByCreatedAtDescIdDesc(
            String sku, LocalDateTime from, LocalDateTime to);
}