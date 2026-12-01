package com.procureai.core.repository;

import com.procureai.core.model.BomProduct;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface BomProductRepository extends JpaRepository<BomProduct, Integer> {
    Optional<BomProduct> findByProductCode(String productCode);
}
