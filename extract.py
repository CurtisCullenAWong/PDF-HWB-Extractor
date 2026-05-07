import pdfplumber
import re
import json
import os

import pandas as pd


def _normalize_text(value):
    return re.sub(r'\s+', ' ', value or '').strip()


def _looks_like_person_name(value):
    if not value:
        return False

    value = _normalize_text(value)
    if not value:
        return False

    upper_value = value.upper()
    blocked_prefixes = (
        'ADDRESS', 'CONTACT', 'FREIGHT', 'SERVICE', 'PAYMENT',
        'DECLARED', 'SHIPMENT', 'TOTAL', 'DIMENSION', 'COMMODITY'
    )
    if upper_value.startswith(blocked_prefixes):
        return False

    if re.search(r'[0-9/@,;]', value):
        return False

    return len(value.split()) <= 6


def _split_columns(text):
    return [part.strip() for part in re.split(r'\s{2,}', text) if part.strip()]

def extract_hwb_data(pdf_path):
    data = {
        "hwb_no": "", "shippers_address": "", "contact_person": "",
        "freight_mode": "", "date_shipped": "", "service_mode": "",
        "service_level": "Regular", "carrier": None, "commodity_class": "",
        "commodity_type": "", "payment_term": "", "shipment_details": "",
        "declared_value": "", "actual_weight_total": "", "dimensions": []
    }

    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        
        # layout=True maintains columns, but we need robust lookaheads to handle vertical spacing gaps
        text_layout = page.extract_text(layout=True)
        lines = text_layout.split('\n')
        
        for i, line in enumerate(lines):
            # 1. HWB and Date
            if "MNL" in line and not data["hwb_no"]:
                match = re.search(r'MNL(\d+)', line)
                if match: data["hwb_no"] = match.group(1)
                
            if "DATE" in line and not data["date_shipped"]:
                match = re.search(r'DATE\s+([A-Za-z]{3}\s+\d{2},\s+\d{4})', line)
                if match: data["date_shipped"] = match.group(1)

            # 2. Shipper Information
            if "COMPANY NAME" in line and "CONTACT PERSON" in line and not data["contact_person"]:
                for j in range(1, 4):
                    if i + j < len(lines):
                        columns = _split_columns(lines[i + j].strip())
                        if len(columns) >= 2:
                            data["contact_person"] = _normalize_text(columns[1])
                            break

            if line.strip().startswith("CONTACT PERSON") and "CONTACT NUMBER" in line and not data["contact_person"]:
                for j in range(1, 4):
                    if i + j < len(lines):
                        columns = _split_columns(lines[i + j].strip())
                        if columns:
                            candidate = _normalize_text(columns[0])
                            if _looks_like_person_name(candidate):
                                data["contact_person"] = candidate
                                break

            if line.strip().startswith("CONTACT PERSON") and not data["contact_person"]:
                inline_value = _normalize_text(line.split("CONTACT PERSON", 1)[-1])
                if inline_value and _looks_like_person_name(inline_value):
                    data["contact_person"] = inline_value

            if line.strip().startswith("ADDRESS") and not data["shippers_address"]:
                inline_value = _normalize_text(line.split("ADDRESS", 1)[-1])
                if inline_value and not inline_value.upper().startswith(("CONTACT", "FREIGHT", "SERVICE", "PAYMENT")):
                    data["shippers_address"] = inline_value
                else:
                    for j in range(1, 6):
                        if i + j < len(lines):
                            candidate = _normalize_text(lines[i + j])
                            if candidate and not candidate.upper().startswith((
                                "CONTACT PERSON", "FREIGHT MODE", "SERVICE MODE",
                                "PAYMENT TERMS", "DECLARED VALUE", "SHIPMENT DETAILS"
                            )):
                                data["shippers_address"] = candidate
                                break

            # 3. Shipment Details (COMMODITY FIX)
            if "3" in line and "Shipment Details" in line:
                for j in range(1, 5):
                    if i + j < len(lines):
                        # Split by 3+ spaces to cleanly separate the left column
                        parts = re.split(r'\s{3,}', lines[i+j].strip())
                        left_text = parts[0].strip()
                        
                        # Explicitly ignore empty lines and the legal disclaimer block
                        if left_text and not left_text.startswith("It is agreed") and not left_text.startswith("condition"):
                            data["shipment_details"] = left_text
                            data["commodity_class"] = left_text
                            data["commodity_type"] = left_text
                            break # Stop looking once found

            # Declared Value
            if "Declared Value" in line:
                match = re.search(r'Declared Value\s*.*?([\d,]+\.\d{2})', line)
                if match: data["declared_value"] = match.group(1).replace(',', '')

            # 4. Dimensions
            dim_match = re.search(r'^\s*(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)', line)
            if dim_match:
                data["dimensions"].append({
                    "pieces": dim_match.group(1),
                    "length": dim_match.group(2),
                    "width": dim_match.group(3),
                    "height": dim_match.group(4),
                    "volume_weight": dim_match.group(5)
                })

            # 5. Chargeable Weight (WEIGHT FIX)
            if "Total PCS" in line and "Total AW" in line:
                for j in range(1, 4):
                    if i + j < len(lines):
                        # Find the next line that starts with numbers
                        vals = lines[i+j].strip().split()
                        if len(vals) >= 2 and vals[0].isdigit():
                            data["actual_weight_total"] = vals[1]
                            break

            # 6. Freight / Service / Payment Modes (MODES FIX)
            if ("Freight Mode" in line and "Service Mode" in line) or "Payment Terms" in line:
                next_lines = [lines[i + j].strip() for j in range(1, 8) if i + j < len(lines)]
                candidate_lines = [text for text in next_lines if text and not text.isdigit()]

                for candidate_line in candidate_lines:
                    payment_match = re.search(r'\b(ON\s*ACCT(?:\.[-\s]*)?SHIPPER|ON\s*ACCT|CASH|COLLECT|PREPAID|CHARGE)\b\s*$', candidate_line, re.IGNORECASE)
                    if payment_match:
                        data["payment_term"] = _normalize_text(payment_match.group(1))
                        before_payment = candidate_line[:payment_match.start()].strip()

                        freight_match = re.search(r'\b(Air|Sea|Land|Ocean)\b', before_payment, re.IGNORECASE)
                        if freight_match:
                            data["freight_mode"] = freight_match.group(1).strip()
                            data["service_mode"] = _normalize_text(before_payment[freight_match.end():])
                            break

                    columns = _split_columns(candidate_line)
                    if len(columns) >= 3 and re.search(r'\b(Air|Sea|Land|Ocean)\b', columns[0], re.IGNORECASE):
                        data["freight_mode"] = re.search(r'\b(Air|Sea|Land|Ocean)\b', columns[0], re.IGNORECASE).group(1).strip()
                        data["service_mode"] = _normalize_text(columns[1])
                        data["payment_term"] = _normalize_text(columns[-1])
                        break
    return data


def extract_pdfs_to_excel(directory_path, output_excel_path):
    main_records = []
    dimension_records = []

    for filename in sorted(os.listdir(directory_path)):
        if not filename.lower().endswith('.pdf'):
            continue

        file_path = os.path.join(directory_path, filename)

        try:
            data = extract_hwb_data(file_path)
            hwb_no = data.get('hwb_no') or os.path.splitext(filename)[0]
            data['hwb_no'] = hwb_no

            dimensions = data.pop('dimensions', [])
            for dimension in dimensions:
                dimension_records.append({
                    'hwb_no': hwb_no,
                    'source_pdf': filename,
                    **dimension,
                })

            data['source_pdf'] = filename
            main_records.append(data)

        except Exception as exc:
            main_records.append({
                'source_pdf': filename,
                'hwb_no': os.path.splitext(filename)[0],
                'extract_error': str(exc),
            })

    df_main = pd.DataFrame(main_records)
    df_dims = pd.DataFrame(dimension_records)

    if not df_main.empty and 'hwb_no' in df_main.columns:
        cols = df_main.columns.tolist()
        cols.insert(0, cols.pop(cols.index('hwb_no')))
        df_main = df_main[cols]

    if not df_dims.empty and 'hwb_no' in df_dims.columns:
        cols = df_dims.columns.tolist()
        cols.insert(0, cols.pop(cols.index('hwb_no')))
        df_dims = df_dims[cols]

    with pd.ExcelWriter(output_excel_path, engine='openpyxl') as writer:
        df_main.to_excel(writer, sheet_name='Waybill Summaries', index=False)
        df_dims.to_excel(writer, sheet_name='Dimensions Detail', index=False)

    return {
        'pdf_count': len([name for name in os.listdir(directory_path) if name.lower().endswith('.pdf')]),
        'main_rows': len(df_main),
        'dimension_rows': len(df_dims),
        'output_excel_path': output_excel_path,
    }

if __name__ == "__main__":
    pdf_directory = os.path.join(os.path.dirname(__file__), 'waybills_folder')
    output_excel_file = os.path.join(os.path.dirname(__file__), 'compiled_waybills_data.xlsx')

    try:
        result = extract_pdfs_to_excel(pdf_directory, output_excel_file)
        print(json.dumps(result, indent=4))
    except Exception as e:
        print(f"Error exporting PDFs to Excel: {e}")