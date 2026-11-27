package com.procureai.core.repository;

import com.procureai.core.model.PurchaseRequisition;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface PurchaseRequisitionRepository extends JpaRepository<PurchaseRequisition, Integer> {
    List<PurchaseRequisition> findByStatusOrderByCreatedAtDesc(String status);
}