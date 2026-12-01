package com.procureai.core.repository;

import com.procureai.core.model.BomComponent;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface BomComponentRepository extends JpaRepository<BomComponent, Integer> {
    List<BomComponent> findByBomProductIdOrderByIdAsc(Integer bomProductId);
}
