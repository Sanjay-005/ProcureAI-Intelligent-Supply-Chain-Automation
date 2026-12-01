package com.procureai.core.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.Collections;
import java.util.List;

public class ProcurementDtos {

    public static class StockoutForecastRequest {
        private String sku;
        @JsonProperty("current_stock")
        private Integer currentStock;
        @JsonProperty("lead_time_days")
        private Integer leadTimeDays = 7;
        @JsonProperty("recent_7d_avg_consumption")
        private Double recent7dAvgConsumption;
        @JsonProperty("recent_30d_avg_consumption")
        private Double recent30dAvgConsumption;
        @JsonProperty("yesterday_consumption")
        private Double yesterdayConsumption;
        @JsonProperty("safety_buffer_days")
        private Double safetyBufferDays = 3.0;
        @JsonProperty("target_coverage_days")
        private Double targetCoverageDays;
        @JsonProperty("min_order_quantity")
        private Integer minOrderQuantity = 0;
        @JsonProperty("pack_size")
        private Integer packSize = 1;

        public String getSku() { return sku; }
        public void setSku(String sku) { this.sku = sku; }
        public Integer getCurrentStock() { return currentStock; }
        public void setCurrentStock(Integer currentStock) { this.currentStock = currentStock; }
        public Integer getLeadTimeDays() { return leadTimeDays; }
        public void setLeadTimeDays(Integer leadTimeDays) { this.leadTimeDays = leadTimeDays; }
        public Double getRecent7dAvgConsumption() { return recent7dAvgConsumption; }
        public void setRecent7dAvgConsumption(Double recent7dAvgConsumption) { this.recent7dAvgConsumption = recent7dAvgConsumption; }
        public Double getRecent30dAvgConsumption() { return recent30dAvgConsumption; }
        public void setRecent30dAvgConsumption(Double recent30dAvgConsumption) { this.recent30dAvgConsumption = recent30dAvgConsumption; }
        public Double getYesterdayConsumption() { return yesterdayConsumption; }
        public void setYesterdayConsumption(Double yesterdayConsumption) { this.yesterdayConsumption = yesterdayConsumption; }
        public Double getSafetyBufferDays() { return safetyBufferDays; }
        public void setSafetyBufferDays(Double safetyBufferDays) { this.safetyBufferDays = safetyBufferDays; }
        public Double getTargetCoverageDays() { return targetCoverageDays; }
        public void setTargetCoverageDays(Double targetCoverageDays) { this.targetCoverageDays = targetCoverageDays; }
        public Integer getMinOrderQuantity() { return minOrderQuantity; }
        public void setMinOrderQuantity(Integer minOrderQuantity) { this.minOrderQuantity = minOrderQuantity; }
        public Integer getPackSize() { return packSize; }
        public void setPackSize(Integer packSize) { this.packSize = packSize; }
    }

    public static class StockoutForecastResponse {
        private String sku;
        @JsonProperty("sku_supported_in_model")
        private Boolean skuSupportedInModel;
        @JsonProperty("current_stock")
        private Integer currentStock;
        @JsonProperty("predicted_daily_demand")
        private Double predictedDailyDemand;
        @JsonProperty("forecast_method")
        private String forecastMethod;
        @JsonProperty("estimated_days_until_stockout")
        private Double estimatedDaysUntilStockout;
        @JsonProperty("supplier_lead_time_days")
        private Integer supplierLeadTimeDays;
        @JsonProperty("expected_demand_during_lead_time")
        private Double expectedDemandDuringLeadTime;
        @JsonProperty("safety_stock")
        private Double safetyStock;
        @JsonProperty("safety_stock_basis")
        private String safetyStockBasis;
        @JsonProperty("reorder_point")
        private Double reorderPoint;
        @JsonProperty("at_or_below_reorder_point")
        private Boolean atOrBelowReorderPoint;
        @JsonProperty("stockout_risk")
        private Boolean stockoutRisk;
        @JsonProperty("target_coverage_days")
        private Double targetCoverageDays;
        @JsonProperty("target_stock_level")
        private Double targetStockLevel;
        @JsonProperty("base_order_quantity")
        private Integer baseOrderQuantity;
        @JsonProperty("recommended_reorder_quantity")
        private Integer recommendedReorderQuantity;
        @JsonProperty("ordering_adjustments_applied")
        private List<String> orderingAdjustmentsApplied = Collections.emptyList();
        @JsonProperty("confidence_interval_status")
        private String confidenceIntervalStatus;
        @JsonProperty("assumptions_and_warnings")
        private List<String> assumptionsAndWarnings = Collections.emptyList();
        private String explanation;

        public String getSku() { return sku; }
        public void setSku(String sku) { this.sku = sku; }
        public Boolean getSkuSupportedInModel() { return skuSupportedInModel; }
        public void setSkuSupportedInModel(Boolean skuSupportedInModel) { this.skuSupportedInModel = skuSupportedInModel; }
        public Integer getCurrentStock() { return currentStock; }
        public void setCurrentStock(Integer currentStock) { this.currentStock = currentStock; }
        public Double getPredictedDailyDemand() { return predictedDailyDemand; }
        public void setPredictedDailyDemand(Double predictedDailyDemand) { this.predictedDailyDemand = predictedDailyDemand; }
        public String getForecastMethod() { return forecastMethod; }
        public void setForecastMethod(String forecastMethod) { this.forecastMethod = forecastMethod; }
        public Double getEstimatedDaysUntilStockout() { return estimatedDaysUntilStockout; }
        public void setEstimatedDaysUntilStockout(Double estimatedDaysUntilStockout) { this.estimatedDaysUntilStockout = estimatedDaysUntilStockout; }
        public Integer getSupplierLeadTimeDays() { return supplierLeadTimeDays; }
        public void setSupplierLeadTimeDays(Integer supplierLeadTimeDays) { this.supplierLeadTimeDays = supplierLeadTimeDays; }
        public Double getExpectedDemandDuringLeadTime() { return expectedDemandDuringLeadTime; }
        public void setExpectedDemandDuringLeadTime(Double expectedDemandDuringLeadTime) { this.expectedDemandDuringLeadTime = expectedDemandDuringLeadTime; }
        public Double getSafetyStock() { return safetyStock; }
        public void setSafetyStock(Double safetyStock) { this.safetyStock = safetyStock; }
        public String getSafetyStockBasis() { return safetyStockBasis; }
        public void setSafetyStockBasis(String safetyStockBasis) { this.safetyStockBasis = safetyStockBasis; }
        public Double getReorderPoint() { return reorderPoint; }
        public void setReorderPoint(Double reorderPoint) { this.reorderPoint = reorderPoint; }
        public Boolean getAtOrBelowReorderPoint() { return atOrBelowReorderPoint; }
        public void setAtOrBelowReorderPoint(Boolean atOrBelowReorderPoint) { this.atOrBelowReorderPoint = atOrBelowReorderPoint; }
        public Boolean getStockoutRisk() { return stockoutRisk; }
        public void setStockoutRisk(Boolean stockoutRisk) { this.stockoutRisk = stockoutRisk; }
        public Double getTargetCoverageDays() { return targetCoverageDays; }
        public void setTargetCoverageDays(Double targetCoverageDays) { this.targetCoverageDays = targetCoverageDays; }
        public Double getTargetStockLevel() { return targetStockLevel; }
        public void setTargetStockLevel(Double targetStockLevel) { this.targetStockLevel = targetStockLevel; }
        public Integer getBaseOrderQuantity() { return baseOrderQuantity; }
        public void setBaseOrderQuantity(Integer baseOrderQuantity) { this.baseOrderQuantity = baseOrderQuantity; }
        public Integer getRecommendedReorderQuantity() { return recommendedReorderQuantity; }
        public void setRecommendedReorderQuantity(Integer recommendedReorderQuantity) { this.recommendedReorderQuantity = recommendedReorderQuantity; }
        public List<String> getOrderingAdjustmentsApplied() { return orderingAdjustmentsApplied; }
        public void setOrderingAdjustmentsApplied(List<String> orderingAdjustmentsApplied) { this.orderingAdjustmentsApplied = orderingAdjustmentsApplied; }
        public String getConfidenceIntervalStatus() { return confidenceIntervalStatus; }
        public void setConfidenceIntervalStatus(String confidenceIntervalStatus) { this.confidenceIntervalStatus = confidenceIntervalStatus; }
        public List<String> getAssumptionsAndWarnings() { return assumptionsAndWarnings; }
        public void setAssumptionsAndWarnings(List<String> assumptionsAndWarnings) { this.assumptionsAndWarnings = assumptionsAndWarnings; }
        public String getExplanation() { return explanation; }
        public void setExplanation(String explanation) { this.explanation = explanation; }
    }

    public static class ExtractedQuotationDto {
        @JsonProperty("supplier_name")
        private String supplierName;
        @JsonProperty("product_name")
        private String productName;
        private Integer quantity;
        @JsonProperty("unit_price")
        private BigDecimal unitPrice;
        @JsonProperty("total_price")
        private BigDecimal totalPrice;
        @JsonProperty("delivery_days")
        private Integer deliveryDays;
        @JsonProperty("payment_terms")
        private String paymentTerms;

        public String getSupplierName() { return supplierName; }
        public void setSupplierName(String supplierName) { this.supplierName = supplierName; }
        public String getProductName() { return productName; }
        public void setProductName(String productName) { this.productName = productName; }
        public Integer getQuantity() { return quantity; }
        public void setQuantity(Integer quantity) { this.quantity = quantity; }
        public BigDecimal getUnitPrice() { return unitPrice; }
        public void setUnitPrice(BigDecimal unitPrice) { this.unitPrice = unitPrice; }
        public BigDecimal getTotalPrice() { return totalPrice; }
        public void setTotalPrice(BigDecimal totalPrice) { this.totalPrice = totalPrice; }
        public Integer getDeliveryDays() { return deliveryDays; }
        public void setDeliveryDays(Integer deliveryDays) { this.deliveryDays = deliveryDays; }
        public String getPaymentTerms() { return paymentTerms; }
        public void setPaymentTerms(String paymentTerms) { this.paymentTerms = paymentTerms; }
    }

    public static class SupplierQuoteInputDto {
        @JsonProperty("supplier_id")
        private Integer supplierId;
        @JsonProperty("supplier_name")
        private String supplierName;
        @JsonProperty("unit_price")
        private Double unitPrice;
        @JsonProperty("delivery_days")
        private Integer deliveryDays;
        @JsonProperty("shipping_mode")
        private String shippingMode = "Standard Class";
        private Integer quantity;
        @JsonProperty("historical_on_time_rate")
        private Double historicalOnTimeRate;
        @JsonProperty("quality_rating")
        private Double qualityRating;

        public Integer getSupplierId() { return supplierId; }
        public void setSupplierId(Integer supplierId) { this.supplierId = supplierId; }
        public String getSupplierName() { return supplierName; }
        public void setSupplierName(String supplierName) { this.supplierName = supplierName; }
        public Double getUnitPrice() { return unitPrice; }
        public void setUnitPrice(Double unitPrice) { this.unitPrice = unitPrice; }
        public Integer getDeliveryDays() { return deliveryDays; }
        public void setDeliveryDays(Integer deliveryDays) { this.deliveryDays = deliveryDays; }
        public String getShippingMode() { return shippingMode; }
        public void setShippingMode(String shippingMode) { this.shippingMode = shippingMode; }
        public Integer getQuantity() { return quantity; }
        public void setQuantity(Integer quantity) { this.quantity = quantity; }
        public Double getHistoricalOnTimeRate() { return historicalOnTimeRate; }
        public void setHistoricalOnTimeRate(Double historicalOnTimeRate) { this.historicalOnTimeRate = historicalOnTimeRate; }
        public Double getQualityRating() { return qualityRating; }
        public void setQualityRating(Double qualityRating) { this.qualityRating = qualityRating; }
    }

    public static class RankedSupplierOutputDto {
        @JsonProperty("supplier_id")
        private Integer supplierId;
        @JsonProperty("supplier_name")
        private String supplierName;
        @JsonProperty("unit_price")
        private Double unitPrice;
        @JsonProperty("delivery_days")
        private Integer deliveryDays;
        @JsonProperty("ml_late_delivery_probability")
        private Double mlLateDeliveryProbability;
        @JsonProperty("overall_score")
        private Double overallScore;
        private Integer rank;
        @JsonProperty("recommendation_reason")
        private String recommendationReason;

        public Integer getSupplierId() { return supplierId; }
        public void setSupplierId(Integer supplierId) { this.supplierId = supplierId; }
        public String getSupplierName() { return supplierName; }
        public void setSupplierName(String supplierName) { this.supplierName = supplierName; }
        public Double getUnitPrice() { return unitPrice; }
        public void setUnitPrice(Double unitPrice) { this.unitPrice = unitPrice; }
        public Integer getDeliveryDays() { return deliveryDays; }
        public void setDeliveryDays(Integer deliveryDays) { this.deliveryDays = deliveryDays; }
        public Double getMlLateDeliveryProbability() { return mlLateDeliveryProbability; }
        public void setMlLateDeliveryProbability(Double mlLateDeliveryProbability) { this.mlLateDeliveryProbability = mlLateDeliveryProbability; }
        public Double getOverallScore() { return overallScore; }
        public void setOverallScore(Double overallScore) { this.overallScore = overallScore; }
        public Integer getRank() { return rank; }
        public void setRank(Integer rank) { this.rank = rank; }
        public String getRecommendationReason() { return recommendationReason; }
        public void setRecommendationReason(String recommendationReason) { this.recommendationReason = recommendationReason; }
    }

    public static class ShipmentWebhookEvent {
        @JsonProperty("event_id")
        private String eventId;
        @JsonProperty("po_number")
        private String poNumber;
        private String status;
        @JsonProperty("delay_days")
        private Integer delayDays = 0;
        private String reason;

        public String getEventId() { return eventId; }
        public void setEventId(String eventId) { this.eventId = eventId; }
        public String getPoNumber() { return poNumber; }
        public void setPoNumber(String poNumber) { this.poNumber = poNumber; }
        public String getStatus() { return status; }
        public void setStatus(String status) { this.status = status; }
        public Integer getDelayDays() { return delayDays; }
        public void setDelayDays(Integer delayDays) { this.delayDays = delayDays; }
        public String getReason() { return reason; }
        public void setReason(String reason) { this.reason = reason; }
    }

    public static class ThreeWayMatchRequest {
        @JsonProperty("po_number")
        private String poNumber;
        @JsonProperty("received_quantity")
        private Integer receivedQuantity;
        @JsonProperty("damaged_quantity")
        private Integer damagedQuantity = 0;
        @JsonProperty("invoice_number")
        private String invoiceNumber;
        @JsonProperty("invoice_quantity")
        private Integer invoiceQuantity;
        @JsonProperty("invoice_unit_price")
        private BigDecimal invoiceUnitPrice;
        @JsonProperty("invoice_total_amount")
        private BigDecimal invoiceTotalAmount;

        public String getPoNumber() { return poNumber; }
        public void setPoNumber(String poNumber) { this.poNumber = poNumber; }
        public Integer getReceivedQuantity() { return receivedQuantity; }
        public void setReceivedQuantity(Integer receivedQuantity) { this.receivedQuantity = receivedQuantity; }
        public Integer getDamagedQuantity() { return damagedQuantity; }
        public void setDamagedQuantity(Integer damagedQuantity) { this.damagedQuantity = damagedQuantity; }
        public String getInvoiceNumber() { return invoiceNumber; }
        public void setInvoiceNumber(String invoiceNumber) { this.invoiceNumber = invoiceNumber; }
        public Integer getInvoiceQuantity() { return invoiceQuantity; }
        public void setInvoiceQuantity(Integer invoiceQuantity) { this.invoiceQuantity = invoiceQuantity; }
        public BigDecimal getInvoiceUnitPrice() { return invoiceUnitPrice; }
        public void setInvoiceUnitPrice(BigDecimal invoiceUnitPrice) { this.invoiceUnitPrice = invoiceUnitPrice; }
        public BigDecimal getInvoiceTotalAmount() { return invoiceTotalAmount; }
        public void setInvoiceTotalAmount(BigDecimal invoiceTotalAmount) { this.invoiceTotalAmount = invoiceTotalAmount; }
    }

    public record QuotationArithmeticCheckDto(
        Integer quantity,
        Double unitPrice,
        Double providedTotalPrice,
        Double expectedTotalPrice,
        boolean matches,
        Double absoluteDifference
) {}

public record QuotationPreviewDto(
        String draftId,
        String originalFileName,
        String supplierName,
        String productName,
        Integer quantity,
        Double unitPrice,
        Double totalPrice,
        Integer deliveryDays,
        String paymentTerms,
        List<String> missingFields,
        List<String> validationWarnings,
        QuotationArithmeticCheckDto arithmeticCheck
) {}

public record ConfirmQuotationRequest(
        String draftId,
        String supplierName,
        String productName,
        Integer quantity,
        Double unitPrice,
        Double totalPrice,
        Integer deliveryDays,
        String paymentTerms
) {}

public record RecordMovementRequest(
            String sku,
            String movementType,
            Integer quantity,
            String referenceCode,
            String reason,
            String dataProvenance,
            LocalDate movementDate
    ) {
        public RecordMovementRequest(
                String sku,
                String movementType,
                Integer quantity,
                String referenceCode,
                String reason) {
            this(sku, movementType, quantity, referenceCode, reason, null, null);
        }
    }

    public record DailyDemandPointDto(
            String date,
            Integer productionIssuedUnits,
            Integer movementCount
    ) {}

    public record BomComponentDto(
            String componentSku,
            String componentName,
            Integer quantityPerUnit,
            Integer currentStock,
            Integer reorderThreshold
    ) {}

    public record BomProductDto(
            Integer id,
            String productCode,
            String productName,
            boolean demo,
            List<BomComponentDto> components
    ) {}

    public record ExpandBomWorkOrderRequest(
            String workOrderCode,
            String productCode,
            Integer finishedQuantity,
            LocalDate workOrderDate,
            String dataProvenance,
            String notes
    ) {}

    public record BomComponentExpansionLineDto(
            String componentSku,
            String componentName,
            Integer quantityPerUnit,
            Integer derivedQuantity,
            Integer stockBefore,
            Integer stockAfter,
            Integer reorderThreshold,
            boolean belowReorderThreshold,
            String reorderStatus,
            Integer movementId,
            String movementType,
            String demandSource,
            String dataProvenance
    ) {}

    public record BomWorkOrderExpansionResponse(
            Integer workOrderId,
            String workOrderCode,
            String productCode,
            String productName,
            Integer finishedQuantity,
            String workOrderDate,
            String dataProvenance,
            String demandSource,
            String status,
            List<BomComponentExpansionLineDto> lines
    ) {}
}