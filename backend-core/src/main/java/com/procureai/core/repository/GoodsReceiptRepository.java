package com.procureai.core.repository;

import com.procureai.core.model.GoodsReceipt;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;

public interface GoodsReceiptRepository extends JpaRepository<GoodsReceipt, Integer> {
    Optional<GoodsReceipt> findByPurchaseOrderId(Integer poId);
}