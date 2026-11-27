package com.procureai.core.repository;

import com.procureai.core.model.Supplier;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;

public interface SupplierRepository extends JpaRepository<Supplier, Integer> {
    Optional<Supplier> findByNameIgnoreCase(String name);
}