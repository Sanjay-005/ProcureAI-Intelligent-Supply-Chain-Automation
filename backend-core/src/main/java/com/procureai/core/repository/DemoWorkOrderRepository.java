package com.procureai.core.repository;

import com.procureai.core.model.DemoWorkOrder;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface DemoWorkOrderRepository extends JpaRepository<DemoWorkOrder, Integer> {
    Optional<DemoWorkOrder> findByWorkOrderCode(String workOrderCode);
    List<DemoWorkOrder> findAllByOrderByWorkOrderDateDescIdDesc();
}
