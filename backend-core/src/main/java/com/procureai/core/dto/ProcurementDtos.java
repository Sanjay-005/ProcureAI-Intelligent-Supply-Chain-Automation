package com.procureai.core.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.math.BigDecimal;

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
    }

    public static class StockoutForecastResponse {
        private String sku;
        @JsonProperty("current_stock")
        private Integer currentStock;
        @JsonProperty("predicted_daily_demand")
        private Double predictedDailyDemand;
        @JsonProperty("estimated_days_until_stockout")
        private Double estimatedDaysUntilStockout;
        @JsonProperty("stockout_risk")
        private Boolean stockoutRisk;
        @JsonProperty("recommended_reorder_quantity")
        private Integer recommendedReorderQuantity;
        private String explanation;

        public String getSku() { return sku; }
        public void setSku(String sku) { this.sku = sku; }
        public Integer getCurrentStock() { return currentStock; }
        public void setCurrentStock(Integer currentStock) { this.currentStock = currentStock; }
        public Double getPredictedDailyDemand() { return predictedDailyDemand; }
        public void setPredictedDailyDemand(Double predictedDailyDemand) { this.predictedDailyDemand = predictedDailyDemand; }
        public Double getEstimatedDaysUntilStockout() { return estimatedDaysUntilStockout; }
        public void setEstimatedDaysUntilStockout(Double estimatedDaysUntilStockout) { this.estimatedDaysUntilStockout = estimatedDaysUntilStockout; }
        public Boolean getStockoutRisk() { return stockoutRisk; }
        public void setStockoutRisk(Boolean stockoutRisk) { this.stockoutRisk = stockoutRisk; }
        public Integer getRecommendedReorderQuantity() { return recommendedReorderQuantity; }
        public void setRecommendedReorderQuantity(Integer recommendedReorderQuantity) { this.recommendedReorderQuantity = recommendedReorderQuantity; }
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
}