package com.procureai.core.repository;

import com.procureai.core.model.Invoice;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface InvoiceRepository extends JpaRepository<Invoice, Integer> {
    List<Invoice> findByPurchaseOrderId(Integer poId);
}