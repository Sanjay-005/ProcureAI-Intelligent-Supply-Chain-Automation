import os
from fpdf import FPDF

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_quotes")
os.makedirs(OUTPUT_DIR, exist_ok=True)

QUOTES = [
    # 1. 65Wh Li-Ion Laptop Battery (BAT-LI-65WH)
    {
        "filename": "quote_bat_apex_semiconductors.pdf",
        "supplier": "Apex Semiconductors Ltd",
        "quote_no": "Q-APX-2026-101",
        "item": "65Wh Li-Ion Laptop Battery (SKU: BAT-LI-65WH)",
        "qty": 420,
        "unit_price": "495.00",
        "total_price": "207900.00",
        "delivery_days": 5,
        "terms": "Net 30 Days",
    },
    {
        "filename": "quote_bat_nexgen_components.pdf",
        "supplier": "NexGen Components India",
        "quote_no": "Q-NXG-2026-204",
        "item": "65Wh Li-Ion Laptop Battery (SKU: BAT-LI-65WH)",
        "qty": 420,
        "unit_price": "475.00",
        "total_price": "199500.00",
        "delivery_days": 7,
        "terms": "Net 45 Days",
    },
    {
        "filename": "quote_bat_voltcore_power.pdf",
        "supplier": "VoltCore Power Solutions",
        "quote_no": "Q-VLT-2026-309",
        "item": "65Wh Li-Ion Laptop Battery (SKU: BAT-LI-65WH)",
        "qty": 420,
        "unit_price": "445.00",
        "total_price": "186900.00",
        "delivery_days": 14,
        "terms": "50% Advance, 50% on Delivery",
    },
    # 2. Intel Core i7-13700H Processor (CPU-I7-13700H)
    {
        "filename": "quote_cpu_apex_semiconductors.pdf",
        "supplier": "Apex Semiconductors Ltd",
        "quote_no": "Q-APX-2026-102",
        "item": "Intel Core i7-13700H Processor (SKU: CPU-I7-13700H)",
        "qty": 335,
        "unit_price": "14200.00",
        "total_price": "4757000.00",
        "delivery_days": 6,
        "terms": "Net 30 Days",
    },
    {
        "filename": "quote_cpu_nexgen_components.pdf",
        "supplier": "NexGen Components India",
        "quote_no": "Q-NXG-2026-205",
        "item": "Intel Core i7-13700H Processor (SKU: CPU-I7-13700H)",
        "qty": 335,
        "unit_price": "13950.00",
        "total_price": "4673250.00",
        "delivery_days": 9,
        "terms": "Net 45 Days",
    },
    # 3. 1TB PCIe Gen4 NVMe SSD (SSD-NVME-1TB)
    {
        "filename": "quote_ssd_apex_semiconductors.pdf",
        "supplier": "Apex Semiconductors Ltd",
        "quote_no": "Q-APX-2026-103",
        "item": "1TB PCIe Gen4 NVMe SSD (SKU: SSD-NVME-1TB)",
        "qty": 457,
        "unit_price": "4100.00",
        "total_price": "1873700.00",
        "delivery_days": 4,
        "terms": "Net 30 Days",
    },
    {
        "filename": "quote_ssd_voltcore_power.pdf",
        "supplier": "VoltCore Power Solutions",
        "quote_no": "Q-VLT-2026-310",
        "item": "1TB PCIe Gen4 NVMe SSD (SKU: SSD-NVME-1TB)",
        "qty": 457,
        "unit_price": "3850.00",
        "total_price": "1759450.00",
        "delivery_days": 11,
        "terms": "Net 30 Days",
    },
]


def build_pdf(q: dict):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, f"SUPPLIER QUOTATION - {q['supplier']}", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"Quotation Reference: {q['quote_no']}   |   Client: ABC Electronics Pvt Ltd", ln=True)
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Quoted Line Item Details:", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, f"Product Description: {q['item']}", ln=True)
    pdf.cell(0, 7, f"Quoted Quantity: {q['qty']} units", ln=True)
    pdf.cell(0, 7, f"Unit Price (INR): {q['unit_price']}", ln=True)
    pdf.cell(0, 7, f"Total Quoted Price (INR): {q['total_price']}", ln=True)
    pdf.cell(0, 7, f"Guaranteed Delivery Lead Time: {q['delivery_days']} days", ln=True)
    pdf.cell(0, 7, f"Payment Terms: {q['terms']}", ln=True)

    out_path = os.path.join(OUTPUT_DIR, q["filename"])
    pdf.output(out_path)
    print(f"Generated: {out_path}")


if __name__ == "__main__":
    for item in QUOTES:
        build_pdf(item)