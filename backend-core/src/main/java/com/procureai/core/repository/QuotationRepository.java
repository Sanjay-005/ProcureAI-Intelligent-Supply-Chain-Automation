package com.procureai.core.repository;

import com.procureai.core.model.Quotation;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface QuotationRepository extends JpaRepository<Quotation, Integer> {
    List<Quotation> findByRequisitionIdOrderByAiOverallScoreDesc(Integer requisitionId);
}