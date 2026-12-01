package com.procureai.core.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.procureai.core.dto.ProcurementDtos.RecordMovementRequest;
import com.procureai.core.model.InventoryItem;
import com.procureai.core.model.InventoryMovement;
import com.procureai.core.repository.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.test.context.junit.jupiter.SpringJUnitConfig;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.annotation.EnableTransactionManagement;
import org.springframework.transaction.support.AbstractPlatformTransactionManager;
import org.springframework.transaction.support.DefaultTransactionStatus;
import org.springframework.web.client.RestClient;

import java.util.*;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

@SpringJUnitConfig(InventoryMovementTransactionRollbackTest.TestConfig.class)
class InventoryMovementTransactionRollbackTest {

    @Configuration
    @EnableTransactionManagement
    static class TestConfig {
        @Bean
        InMemoryLedgerTxManager transactionManager() {
            return new InMemoryLedgerTxManager();
        }

        @Bean
        InventoryItemRepository inventoryItemRepository() {
            return mock(InventoryItemRepository.class);
        }

        @Bean
        InventoryMovementRepository inventoryMovementRepository() {
            return mock(InventoryMovementRepository.class);
        }

        @Bean
        ProcurementOrchestratorService procurementOrchestratorService(
                InventoryItemRepository inventoryRepo,
                InventoryMovementRepository movementRepo) {
            return new ProcurementOrchestratorService(
                    inventoryRepo,
                    movementRepo,
                    mock(SupplierRepository.class),
                    mock(PurchaseRequisitionRepository.class),
                    mock(QuotationRepository.class),
                    mock(PurchaseOrderRepository.class),
                    mock(GoodsReceiptRepository.class),
                    mock(InvoiceRepository.class),
                    mock(RestClient.class),
                    mock(StringRedisTemplate.class),
                    new ObjectMapper()
            );
        }
    }

    /**
     * Minimal PlatformTransactionManager that snapshots and restores the in-memory
     * stock and ledger stores to verify real Spring @Transactional proxy behavior.
     */
    static class InMemoryLedgerTxManager extends AbstractPlatformTransactionManager {
        final Map<String, Integer> stockStore = new HashMap<>();
        final List<InventoryMovement> ledgerStore = new ArrayList<>();
        int commitCount = 0;
        int rollbackCount = 0;

        static class TxState {
            final Map<String, Integer> stockSnapshot;
            final List<InventoryMovement> ledgerSnapshot;

            TxState(Map<String, Integer> stockSnapshot, List<InventoryMovement> ledgerSnapshot) {
                this.stockSnapshot = new HashMap<>(stockSnapshot);
                this.ledgerSnapshot = new ArrayList<>(ledgerSnapshot);
            }
        }

        void reset(String sku, int initialStock) {
            stockStore.clear();
            stockStore.put(sku, initialStock);
            ledgerStore.clear();
            commitCount = 0;
            rollbackCount = 0;
        }

        @Override
        protected Object doGetTransaction() {
            return new TxState(stockStore, ledgerStore);
        }

        @Override
        protected void doBegin(Object transaction, TransactionDefinition definition) {
            // Snapshot already captured in doGetTransaction
        }

        @Override
        protected void doCommit(DefaultTransactionStatus status) {
            commitCount++;
        }

        @Override
        protected void doRollback(DefaultTransactionStatus status) {
            TxState snapshot = (TxState) status.getTransaction();
            stockStore.clear();
            stockStore.putAll(snapshot.stockSnapshot);
            ledgerStore.clear();
            ledgerStore.addAll(snapshot.ledgerSnapshot);
            rollbackCount++;
        }
    }

    @Autowired
    private ProcurementOrchestratorService service;

    @Autowired
    private InventoryItemRepository inventoryRepo;

    @Autowired
    private InventoryMovementRepository movementRepo;

    @Autowired
    private InMemoryLedgerTxManager txManager;

    @BeforeEach
    void setUp() {
        txManager.reset("BAT-LI-65WH", 100);

        when(inventoryRepo.findBySku("BAT-LI-65WH")).thenAnswer(inv -> {
            InventoryItem item = new InventoryItem();
            item.setId(1);
            item.setSku("BAT-LI-65WH");
            item.setName("65Wh Li-Ion Laptop Battery");
            item.setCurrentStock(txManager.stockStore.get("BAT-LI-65WH"));
            return Optional.of(item);
        });

        when(inventoryRepo.save(any(InventoryItem.class))).thenAnswer(inv -> {
            InventoryItem item = inv.getArgument(0);
            txManager.stockStore.put(item.getSku(), item.getCurrentStock());
            return item;
        });
    }

    @Test
    void successfulMovementCommitsStockAndLedgerInOneTransaction() {
        when(movementRepo.save(any(InventoryMovement.class))).thenAnswer(inv -> {
            InventoryMovement movement = inv.getArgument(0);
            txManager.ledgerStore.add(movement);
            return movement;
        });

        InventoryMovement saved = service.recordInventoryMovement(
                new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 25, "PROD-WO-2026-001", "Line A")
        );

        assertEquals(1, txManager.commitCount);
        assertEquals(0, txManager.rollbackCount);
        assertEquals(75, txManager.stockStore.get("BAT-LI-65WH"));
        assertEquals(1, txManager.ledgerStore.size());
        assertEquals(75, saved.getStockAfter());
    }

    @Test
    void failedLedgerInsertRollsBackInventoryStockUpdate() {
        when(movementRepo.save(any(InventoryMovement.class)))
                .thenThrow(new DataIntegrityViolationException("Simulated ledger constraint failure"));

        assertThrows(
                DataIntegrityViolationException.class,
                () -> service.recordInventoryMovement(
                        new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 25, "PROD-WO-2026-002", "Line B")
                )
        );

        assertEquals(0, txManager.commitCount);
        assertEquals(1, txManager.rollbackCount);
        assertEquals(100, txManager.stockStore.get("BAT-LI-65WH"));
        assertTrue(txManager.ledgerStore.isEmpty());
    }

    @Test
    void insufficientStockRollsBackAndLeavesStoreUnchanged() {
        assertThrows(
                IllegalArgumentException.class,
                () -> service.recordInventoryMovement(
                        new RecordMovementRequest("BAT-LI-65WH", "PRODUCTION_ISSUE", 150, "PROD-WO-2026-003", "Over-issue")
                )
        );

        assertEquals(0, txManager.commitCount);
        assertEquals(1, txManager.rollbackCount);
        assertEquals(100, txManager.stockStore.get("BAT-LI-65WH"));
        assertTrue(txManager.ledgerStore.isEmpty());
    }
}
