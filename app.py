import streamlit as st
import streamlit.components.v1 as components
import io
import json
import re

from google import genai
from google.genai import types
from supabase import create_client
from streamlit_js_eval import streamlit_js_eval
from urllib.parse import parse_qs

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from xml.sax.saxutils import escape


# SUPABASE CONNECTION


def build_formula_pdf(item, settings):
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=28,
        leftMargin=28,
        topMargin=25,
        bottomMargin=25
    )

    styles = getSampleStyleSheet()
    story = []

    page_width = A4[0] - 56

    normal = ParagraphStyle(
        "SmallText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10
    )

    white_center = ParagraphStyle(
        "WhiteCenter",
        parent=normal,
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        alignment=TA_CENTER,
        textColor=colors.white
    )

    white_address = ParagraphStyle(
        "WhiteAddress",
        parent=normal,
        fontSize=8,
        alignment=TA_CENTER,
        textColor=colors.white
    )

    cell_style = ParagraphStyle(
        "Cell",
        parent=normal,
        fontSize=8,
        leading=10
    )

    center_style = ParagraphStyle(
        "CellCenter",
        parent=cell_style,
        alignment=TA_CENTER
    )

    company = settings.get("company_name") or "COMPANY NAME"
    address = settings.get("company_address") or ""

    # COMPANY HEADER
    header_data = [[
        Paragraph(escape(company.upper()), white_center)
    ]]

    if address:
        header_data.append([
            Paragraph(escape(address), white_address)
        ])

    header_table = Table(
        header_data,
        colWidths=[page_width]
    )

    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.black),
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))

    story.append(header_table)
    story.append(Spacer(1, 12))

    # PRODUCT DETAILS
    product = item.get("product_name", "")
    batch = float(item.get("batch_size") or 0)
    target_ph = item.get("target_ph") or ""
    date = str(item.get("created_at", ""))[:10]

    details_data = [
        [
            Paragraph("<b>Product Name</b>", normal),
            Paragraph(escape(str(product)), normal),
            Paragraph("<b>pH</b>", normal),
            Paragraph(escape(str(target_ph)), normal)
        ],
        [
            Paragraph("<b>Batch No.</b>", normal),
            "",
            Paragraph("<b>Date</b>", normal),
            Paragraph(escape(date), normal)
        ]
    ]

    details_table = Table(
        details_data,
        colWidths=[75, 225, 55, 184],
        rowHeights=[30, 30]
    )

    details_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8E8E8")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E8E8E8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(details_table)
    story.append(Spacer(1, 12))

    # SECTION HEADING
    def section_heading(title):
        heading = Table(
            [[Paragraph(title, white_center)]],
            colWidths=[page_width],
            rowHeights=[27]
        )

        heading.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.black),
            ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))

        return heading

    story.append(section_heading("FORMULATION SHEET"))
    story.append(Spacer(1, 4))

    # FORMULA DATA
    report = item.get("generated_formula") or ""
    formula_rows = []
    total_percent = 0.0

    for line in report.splitlines():

        if not line.strip().startswith("|"):
            continue

        cells = [
            x.strip()
            for x in line.strip().strip("|").split("|")
        ]

        if len(cells) < 6:
            continue

        if "Ingredient Name" in line or "---" in line:
            continue

        phase, ingredient, inci, function, pct, quantity = cells[:6]

        if ingredient.upper() in ["TOTAL", ""]:
            continue

        phase = phase.replace("*", "").strip()
        ingredient = ingredient.replace("*", "").strip()
        pct = pct.replace("*", "").strip()

        if not phase or phase.lower() == "phase":
            continue

        formula_rows.append({
            "phase": phase,
            "ingredient": ingredient,
            "pct": pct
        })

        if "q.s" not in pct.lower():
            match = re.search(r"\d+(?:\.\d+)?", pct)

            if match and "water" not in ingredient.lower():
                total_percent += float(match.group())

    water_percent = max(0, 100 - total_percent)

    table_data = [[
        "Sr. No.",
        "PHASE",
        "INGREDIENTS",
        "%",
        "QTY (KG)"
    ]]

    displayed_total = 0.0

    for index, row in enumerate(formula_rows, 1):

        pct = row["pct"]
        ingredient = row["ingredient"]

        if "water" in ingredient.lower() and "q.s" in pct.lower():

            pct_value = water_percent
            pct_text = f"{pct_value:.3f}"
            qty_text = f"{batch * pct_value / 100:.3f}"

            displayed_total += pct_value

        else:

            match = re.search(r"\d+(?:\.\d+)?", pct)

            if match:
                pct_value = float(match.group())
                pct_text = f"{pct_value:.3f}"
                qty_text = f"{batch * pct_value / 100:.3f}"

                if "q.s" not in pct.lower():
                    displayed_total += pct_value
            else:
                pct_text = pct
                qty_text = "Q.S."

        table_data.append([
            Paragraph(str(index), center_style),
            Paragraph(escape(row["phase"]), center_style),
            Paragraph(escape(ingredient), cell_style),
            Paragraph(pct_text, center_style),
            Paragraph(qty_text, center_style)
        ])

    table_data.append([
        "",
        "",
        Paragraph("<b>TOTAL</b>", cell_style),
        Paragraph(f"<b>{displayed_total:.3f}</b>", center_style),
        Paragraph(f"<b>{batch:.3f}</b>", center_style)
    ])

    formula_table = Table(
        table_data,
        colWidths=[42, 55, 245, 75, 122],
        repeatRows=1
    )

    formula_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.black),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E8E8E8")),
        ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))

    story.append(formula_table)
    story.append(Spacer(1, 12))

    # MANUFACTURING PROCESS
    story.append(section_heading("MANUFACTURING PROCESS"))
    story.append(Spacer(1, 4))

    process_data = [[
        "Sr. No.",
        "MANUFACTURING PROCESS"
    ]]

    for i in range(1, 7):
        process_data.append([
            str(i),
            ""
        ])

    process_table = Table(
        process_data,
        colWidths=[55, 484],
        rowHeights=[25] + [32] * 6
    )

    process_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.black),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))

    story.append(process_table)
    story.append(Spacer(1, 14))

    # SIGNATURE SECTION
    sign_data = [
        [
            Paragraph("<b>PREPARED BY</b>", center_style),
            Paragraph("<b>PRODUCTION BY</b>", center_style),
            Paragraph("<b>APPROVED BY</b>", center_style)
        ],
        [
            Paragraph(
                escape(settings.get("prepared_by") or ""),
                center_style
            ),
            Paragraph(
                escape(settings.get("production_by") or ""),
                center_style
            ),
            Paragraph(
                escape(settings.get("approved_by") or ""),
                center_style
            )
        ],
        ["", "", ""]
    ]

    sign_table = Table(
        sign_data,
        colWidths=[page_width / 3] * 3,
        rowHeights=[25, 25, 35]
    )

    sign_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
        ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))

    story.append(sign_table)

    doc.build(story)
    buffer.seek(0)

    return buffer.getvalue()


def init_supabase():
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)

if "supabase_client" not in st.session_state:
    st.session_state.supabase_client = init_supabase()

supabase = st.session_state.supabase_client


st.set_page_config(
    page_title="COSMO AI LAB",
    page_icon="🧪",
    layout="wide"
)

def build_bmr_pdf(record, settings):
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=28,
        leftMargin=28,
        topMargin=30,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()
    story = []

    page_width = A4[0] - 56

    normal = ParagraphStyle(
        "BMRNormal",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11
    )

    small = ParagraphStyle(
        "BMRSmall",
        parent=normal,
        fontSize=7,
        leading=9
    )

    title_style = ParagraphStyle(
        "BMRTitle",
        parent=normal,
        fontName="Helvetica-Bold",
        fontSize=14,
        alignment=TA_CENTER,
        textColor=colors.white
    )

    section_style = ParagraphStyle(
        "BMRSection",
        parent=normal,
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=colors.white
    )

    def safe(value):
        return escape(str(value if value is not None else ""))

    def section(title):
        table = Table(
            [[Paragraph(safe(title), section_style)]],
            colWidths=[page_width]
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#263746")),
            ("BOX", (0, 0), (-1, -1), 0.7, colors.black),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(table)
        story.append(Spacer(1, 5))

    company = settings.get("company_name") or "COMPANY NAME"
    address = settings.get("company_address") or ""

    header = Table(
        [[
            Paragraph(safe(company.upper()), title_style)
        ], [
            Paragraph(safe(address), ParagraphStyle(
                "BMRAddress",
                parent=normal,
                alignment=TA_CENTER,
                textColor=colors.white
            ))
        ], [
            Paragraph(
                "<b>BATCH MANUFACTURING RECORD</b>",
                ParagraphStyle(
                    "BMRSubtitle",
                    parent=normal,
                    fontName="Helvetica-Bold",
                    alignment=TA_CENTER,
                    textColor=colors.white,
                    fontSize=10
                )
            )
        ]],
        colWidths=[page_width]
    )

    header.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#263746")),
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(header)
    story.append(Spacer(1, 8))

    # DOCUMENT CONTROL

    section("01. DOCUMENT CONTROL")

    control_data = [
        ["Document Serial No.", safe(record.get("serial_number")),
         "Revision", safe(record.get("document_revision") or "00")],
        ["Batch Number", safe(record.get("batch_number")),
         "Record ID", safe(record.get("id"))]
    ]

    control_table = Table(
        control_data,
        colWidths=[100, 175, 70, page_width - 345]
    )

    control_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EDF2")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E8EDF2")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(control_table)
    story.append(Spacer(1, 8))

    # BATCH INFORMATION

    section("02. PRODUCT & BATCH INFORMATION")

    batch_data = [
        ["Product Name", safe(record.get("product_name")),
         "Batch Size", safe(record.get("batch_size")) + " kg"],
        ["Manufacturing Date", safe(record.get("manufacturing_date")),
         "Target pH", safe(record.get("target_ph"))],
        ["Start Time", safe(record.get("manufacturing_start")),
         "End Time", safe(record.get("manufacturing_end"))],
        ["Actual Production", safe(record.get("actual_production_kg")) + " kg",
         "Formula ID", safe(record.get("formula_id"))]
    ]

    batch_table = Table(
        batch_data,
        colWidths=[100, 175, 75, page_width - 350]
    )

    batch_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EDF2")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E8EDF2")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(batch_table)
    story.append(Spacer(1, 8))

    # RAW MATERIALS

    section("03. RAW MATERIAL DISPENSING & TRACEABILITY")

    materials = record.get("raw_material_details") or []

    material_data = [[
        "Sr.",
        "Raw Material / Lot Details",
        "Planned Qty",
        "Actual Qty",
        "QC / COA Ref."
    ]]

    for index, material in enumerate(materials, 1):
        material_data.append([
            str(index),
            Paragraph(safe(material), small),
            "",
            "",
            ""
        ])

    if len(material_data) == 1:
        material_data.append(["", "No material details recorded", "", "", ""])

    material_table = Table(
        material_data,
        colWidths=[30, 190, 75, 75, page_width - 370],
        repeatRows=1
    )

    material_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE4EB")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(material_table)
    story.append(Spacer(1, 8))

    # MANUFACTURING

    section("04. MANUFACTURING PROCESS & EQUIPMENT")

    process = record.get("manufacturing_process") or "Not recorded"
    equipment = record.get("equipment_details") or "Not recorded"

    process_table = Table([
        [Paragraph("<b>Manufacturing Instructions / Actual Process</b>", normal)],
        [Paragraph(safe(process).replace("\n", "<br/>"), normal)],
        [Paragraph("<b>Equipment Used</b>", normal)],
        [Paragraph(safe(equipment).replace("\n", "<br/>"), normal)]
    ], colWidths=[page_width])

    process_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#E8EDF2")),
        ("BACKGROUND", (0, 2), (0, 2), colors.HexColor("#E8EDF2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(process_table)
    story.append(Spacer(1, 8))

    # QC

    section("05. IN-PROCESS QUALITY CONTROL")

    qc = record.get("qc_observations") or "Not recorded"

    qc_table = Table([
        ["Test / Parameter", "Acceptance Criteria", "Actual Result", "Checked By"],
        [
            Paragraph(safe(qc).replace("\n", "<br/>"), small),
            "As per approved specification",
            "Refer to recorded QC result",
            ""
        ],
        ["pH", safe(record.get("target_ph")), "", ""],
        ["Viscosity", "As per approved specification", "", ""],
        ["Appearance / Colour / Odour", "As per approved specification", "", ""]
    ], colWidths=[125, 130, 130, page_width - 385], repeatRows=1)

    qc_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE4EB")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(qc_table)
    story.append(Spacer(1, 8))

    # YIELD AND PACKING

    section("06. PRODUCTION YIELD & PACKING")

    packing = record.get("packing_particulars") or []

    packing_text = "\n".join(
        str(x) for x in packing
    ) or "Not recorded"

    yield_table = Table([
        ["Actual Bulk Produced (kg)", safe(record.get("actual_production_kg"))],
        ["Packing Particulars", Paragraph(safe(packing_text).replace("\n", "<br/>"), small)],
        ["Finished Pack Release Date", safe(record.get("finished_pack_release_date"))]
    ], colWidths=[180, page_width - 180])

    yield_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EDF2")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(yield_table)
    story.append(Spacer(1, 8))

    # DEVIATION

    section("07. DEVIATION & CORRECTIVE ACTION")

    deviation = record.get("deviation_details") or "No deviation details recorded"

    deviation_table = Table([
        [Paragraph(safe(deviation).replace("\n", "<br/>"), normal)]
    ], colWidths=[page_width])

    deviation_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))

    story.append(deviation_table)
    story.append(Spacer(1, 8))

    # APPROVALS

    section("08. REVIEW & AUTHORIZATION")

    signatures = Table([
        ["Prepared By", "Checked By", "Approved By"],
        [
            safe(record.get("prepared_by")),
            safe(record.get("checked_by")),
            safe(record.get("approved_by"))
        ],
        ["Signature / Date", "Signature / Date", "Signature / Date"],
        ["", "", ""]
    ], colWidths=[page_width / 3] * 3, rowHeights=[25, 25, 25, 35])

    signatures.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE4EB")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    story.append(signatures)
    story.append(Spacer(1, 8))

    story.append(Paragraph(
        "<b>Document Note:</b> This is a generated batch record. "
        "All entries, QC results, signatures and release decisions "
        "must be verified and completed by authorized personnel. "
        "Blank fields do not indicate approval.",
        small
    ))

    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(28, 18, "COSMO AI LAB - Controlled BMR Record")
        canvas.drawRightString(
            A4[0] - 28,
            18,
            f"Page {doc.page}"
        )
        canvas.restoreState()

    doc.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number
    )

    buffer.seek(0)
    return buffer.getvalue()

def build_bpr_pdf(record, settings):

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=35,
        leftMargin=35,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()
    story = []

    def cell(value):
        value = "" if value is None else str(value)
        return Paragraph(
            escape(value).replace("\n", "<br/>"),
            styles["BodyText"]
        )

    company_name = settings.get("company_name", "COSMO AI LAB")
    company_address = settings.get("company_address", "")

    story.append(Paragraph(
        escape(company_name),
        ParagraphStyle(
            "CompanyTitle",
            parent=styles["Title"],
            alignment=TA_CENTER,
            fontSize=16
        )
    ))

    if company_address:
        story.append(Paragraph(
            escape(company_address),
            ParagraphStyle(
                "CompanyAddress",
                parent=styles["Normal"],
                alignment=TA_CENTER,
                fontSize=9
            )
        ))

    story.append(Spacer(1, 15))

    story.append(Paragraph(
        "BATCH PACKING RECORD (BPR)",
        ParagraphStyle(
            "BPRTitle",
            parent=styles["Heading1"],
            alignment=TA_CENTER,
            fontSize=13
        )
    ))

    
    story.append(Spacer(1, 12))

    story.append(Paragraph(
        "01. DOCUMENT CONTROL & PRODUCT INFORMATION",
        styles["Heading2"]
    ))

    details = [
        ["Document Serial No.", record.get("serial_number"),
         "Revision No.", record.get("document_revision") or "00"],
        ["Product Name", record.get("product_name"),
         "Batch Number", record.get("batch_number")],
        ["Packing Date", record.get("packing_date"),
         "Pack Size", record.get("pack_size")],
        ["Planned Units", record.get("total_units_planned"),
         "Packed Units", record.get("total_units_packed")],
        ["Rejected Units", record.get("rejected_units"),
         "Damaged Units", record.get("damaged_units")]
    ]

    detail_table = Table(
        [[cell(x) for x in row] for row in details],
        colWidths=[105, 157, 105, 158]
    )

    detail_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (0, -1), colors.lightgrey),
        ("BACKGROUND", (2, 0), (2, -1), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(detail_table)

    story.append(Spacer(1, 15))


    story.append(Paragraph(
        "02. PACKAGING MATERIAL TRACEABILITY",
        styles["Heading2"]
    ))

    materials = record.get("packaging_materials") or []

    material_data = [
        ["Sr. No.", "Packaging Material", "Lot / Batch Reference"]
    ]

    for index, material in enumerate(materials, start=1):
        material_data.append([
            str(index),
            cell(material),
            ""
        ])

    if not materials:
        material_data.append(["1", "No details entered", ""])

    material_table = Table(
        material_data,
        colWidths=[55, 265, 205],
        repeatRows=1
    )

    material_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(material_table)
    story.append(Spacer(1, 12))

    story.append(Paragraph(
        "03. MATERIAL LOT & QUANTITY RECONCILIATION",
        styles["Heading2"]
    ))

    reconciliation = record.get("material_reconciliation") or []

    reconciliation_data = [
        ["Material", "Lot No.", "Issued", "Used", "Returned"]
    ]

    for item in reconciliation:
        reconciliation_data.append([
            cell(item.get("material_name")),
            cell(item.get("lot_number")),
            cell(item.get("issued_qty")),
            cell(item.get("used_qty")),
            cell(item.get("returned_qty"))
        ])

    if not reconciliation:
        reconciliation_data.append([
            "No details entered", "", "", "", ""
        ])

    reconciliation_table = Table(
        reconciliation_data,
        colWidths=[125, 110, 75, 75, 75],
        repeatRows=1
    )

    reconciliation_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 5)
    ]))

    story.append(reconciliation_table)
    story.append(Spacer(1, 15))


    if not materials:
        material_data.append(["1", "No details entered", ""])

    material_table = Table(
        material_data,
        colWidths=[55, 265, 205],
        repeatRows=1
    )

    material_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(material_table)
    story.append(Spacer(1, 15))

    sections = [
        ("03. PACKING PROCESS", "packing_process"),
        ("04. QUALITY CONTROL OBSERVATIONS", "qc_observations"),
        ("05. PACKING RECONCILIATION", "reconciliation_details")
    ]

    for heading, field in sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        story.append(Paragraph(
            escape(str(record.get(field) or "Not entered")).replace(
                "\n", "<br/>"
            ),
            styles["BodyText"]
        ))
        story.append(Spacer(1, 12))


    story.append(Paragraph(
        "05. PACKING QC CHECKLIST",
        styles["Heading2"]
    ))

    qc_records = record.get("packing_qc_checklist") or []

    qc_data = [
        ["Inspection Point", "Status", "Remarks"]
    ]

    for item in qc_records:
        qc_data.append([
            cell(item.get("inspection_point")),
            cell(item.get("status")),
            cell(item.get("remarks"))
        ])

    if not qc_records:
        qc_data.append(["No QC details entered", "", ""])

    qc_table = Table(
        qc_data,
        colWidths=[170, 100, 255],
        repeatRows=1
    )

    qc_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(qc_table)
    story.append(Spacer(1, 15))
    
    story.append(Paragraph(
        "06. PACKING QUANTITY SUMMARY",
        styles["Heading2"]
    ))

    planned = record.get("total_units_planned") or 0
    packed = record.get("total_units_packed") or 0
    rejected = record.get("rejected_units") or 0
    damaged = record.get("damaged_units") or 0

    accounted = packed + rejected + damaged
    balance = planned - accounted

    if balance == 0:
        reconciliation_status = "COMPLETE"
    elif balance > 0:
        reconciliation_status = "PENDING - UNACCOUNTED UNITS"
    else:
        reconciliation_status = "ERROR - QUANTITY EXCEEDS PLAN"

    summary_data = [
        ["Particulars", "Quantity"],
        ["Total Planned", str(planned)],
        ["Total Packed", str(packed)],
        ["Rejected", str(rejected)],
        ["Damaged", str(damaged)],
        ["Total Accounted", str(accounted)],
        ["Unaccounted / Balance", str(balance)],
        ["Reconciliation Status", reconciliation_status]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[350, 175]
    )

    summary_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 20))

    
    story.append(Paragraph(
        "07. REVIEW & AUTHORIZATION",
        styles["Heading2"]
    ))

    approval_data = [
        ["Prepared By", "Checked By", "Approved By"],
        [
            cell(record.get("prepared_by")),
            cell(record.get("checked_by")),
            cell(record.get("approved_by"))
        ],
        ["Signature: __________", "Signature: __________",
         "Signature: __________"],
        ["Date: __________", "Date: __________", "Date: __________"]
    ]

    approval_table = Table(
        approval_data,
        colWidths=[175, 175, 175]
    )

    approval_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    story.append(approval_table)
    story.append(Spacer(1, 12))

    
    story.append(Paragraph(
        "Document Approval Status: " +
        escape(str(record.get("approval_status") or "Draft")),
        styles["BodyText"]
    ))


    story.append(Spacer(1, 8))

    story.append(Paragraph(
        "Approval / Review Remarks",
        styles["Heading3"]
    ))

    
    story.append(Paragraph(
        escape(str(record.get("approval_remarks") or "No remarks entered")),
        styles["BodyText"]
    ))


    story.append(Spacer(1, 15))


    approval_table = Table(
        approval_data,
        colWidths=[175, 175, 175]
    )

    approval_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    story.append(approval_table)

    story.append(Spacer(1, 20))

    story.append(Paragraph(
        "COSMO AI LAB - Batch Packing Record",
        ParagraphStyle(
            "FooterText",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=8
        )
    ))

    doc.build(story)
    buffer.seek(0)

    return buffer.getvalue()

# USER LOGIN AND SIGNUP



if "auth_user" not in st.session_state:
    st.session_state.auth_user = None



# DETECT PASSWORD RECOVERY AND INVITATION

recovery_hash = streamlit_js_eval(
    js_expressions="window.top.location.hash",
    key="auth_hash_reader"
)

if isinstance(recovery_hash, str):

    from urllib.parse import parse_qs

    token_data = parse_qs(recovery_hash.lstrip("#"))

    auth_type = token_data.get("type", [None])[0]
    access_token = token_data.get("access_token", [None])[0]
    refresh_token = token_data.get("refresh_token", [None])[0]

    if auth_type in ["recovery", "invite"]:

        if access_token and refresh_token:
            try:
                supabase.auth.set_session(
                    access_token,
                    refresh_token
                )

                st.session_state.password_recovery_mode = True
                st.session_state.invitation_mode = (
                    auth_type == "invite"
                )

            except Exception as e:
                st.session_state.password_recovery_mode = False
                st.session_state.invitation_mode = False
                st.error("Authentication link failed.")
                st.caption(str(e))

        else:
            st.error("Authentication tokens are missing.")
            
        except Exception:
            st.error("Recovery link is invalid or expired.")
            st.session_state.password_recovery_mode = False
    else:
        st.error("Recovery token is missing.")
        st.session_state.password_recovery_mode = False


# PASSWORD RECOVERY SCREEN
if st.session_state.get("password_recovery_mode"):

    st.title("🔐 Set New Password")
    st.write("Create a new password.")

    new_password = st.text_input(
        "New Password",
        type="password",
        key="recovery_new_password"
    )

    confirm_password = st.text_input(
        "Confirm New Password",
        type="password",
        key="recovery_confirm_password"
    )

    if st.button("Update Password"):

        if len(new_password) < 8:
            st.warning("Password must be at least 8 characters.")

        elif new_password != confirm_password:
            st.error("Passwords do not match.")

        else:
            
            try:
                supabase.auth.update_user({
                    "password": new_password
                })

                supabase.auth.sign_out()

                st.session_state.password_recovery_mode = False
                st.session_state.auth_user = None

                st.success("Password updated successfully! Please login.")
                st.rerun()

            except Exception as e:
                st.error("Password update failed.")
                st.caption(str(e))


    st.stop()

if st.session_state.auth_user is None:

    st.title("🔐 COSMO AI LAB")
    st.subheader("Login or Create Account")

    login_tab, signup_tab = st.tabs(["Login", "Sign Up"])

    with login_tab:
        email = st.text_input("Email Address", key="login_email")
        password = st.text_input(
            "Password",
            type="password",
            key="login_password"
        )

  
        
        
        
        if st.button("Login"):
            try:
                result = supabase.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                user_id = result.user.id
                user_email = result.user.email

                # FIND COMPANY MEMBERSHIP
                member_result = (
                    supabase.table("company_members")
                    .select("company_id, role")
                    .eq("user_id", user_id)
                    .execute()
                )

                if member_result.data:
                    company_id = member_result.data[0]["company_id"]
                    company_role = member_result.data[0]["role"]

                else:
                    # CHECK IF USER IS COMPANY OWNER
                    company_result = (
                        supabase.table("companies")
                        .select("id")
                        .eq("owner_user_id", user_id)
                        .execute()
                    )

                    if company_result.data:
                        company_id = company_result.data[0]["id"]
                        company_role = "No Role"
                    else:
                        company_id = None
                        company_role = "No Role"

                st.session_state.auth_user = {
                    "id": user_id,
                    "email": user_email,
                    "company_id": company_id,
                    "role": company_role
                }

                st.success("Login successful!")
                st.rerun()

            except Exception as e:
                st.error("Login failed.")
                st.caption(str(e))


        if st.button("Forgot Password"):
            try:
                reset_email = st.session_state.get("login_email", "").strip()

                if reset_email:
                    supabase.auth.reset_password_for_email(reset_email)
                    st.success("Reset link sent. Check your email.")
                else:
                    st.warning("Please enter your email first.")

            except Exception as e:
                st.error("Password reset failed.")
                st.caption(str(e))


    st.stop()

# CHECK ADMIN STATUS
try:
    admin_result = supabase.rpc("is_cosmo_admin").execute()
    is_admin = bool(admin_result.data)
except Exception:
    is_admin = False

st.sidebar.write(
    "Logged in: " + st.session_state.auth_user["email"]
)
st.sidebar.success(
    "Company: COSMO AI LAB"
)

st.sidebar.info(
    "Role: " + st.session_state.auth_user.get("role", "No Role")
)
if is_admin:
    st.sidebar.success("Admin Account")

if st.sidebar.button("Logout"):
    supabase.auth.sign_out()
    st.session_state.auth_user = None
    st.rerun()

st.title("🧪 COSMO AI LAB")
st.caption("Cosmetic Research & Development Platform")


all_modules = [
    "Dashboard",
    "Team Management",
    "Formula Library",
    "AI Assistant",
    "Advanced Formula Generator",
    "BMR Generator",
    "BPR Generator",
    "Formula Validation",
    "Formula Quality Score",
    "Admin Approval Panel",
    "Ingredient Database",
    "Ingredient Compatibility Checker",
    "Batch Calculator",
    "Formula Builder",
    "SOP Generator",
    "COA Generator",
    "Company Settings",
]

user_role = st.session_state.auth_user.get("role", "No Role")

if user_role == "Owner":
    allowed_modules = all_modules

else:
    try:
        permission_result = (
            supabase.table("role_permissions")
            .select("module_name")
            .eq("role", user_role)
            .eq("can_view", True)
            .execute()
        )

        permitted_names = [
            item["module_name"]
            for item in permission_result.data or []
        ]

        allowed_modules = [
            module
            for module in all_modules
            if module in permitted_names
            or "All" in permitted_names
        ]

    except Exception as e:
        st.error("Could not load module permissions.")
        st.caption(str(e))
        st.stop()

if not allowed_modules:
    st.warning("No modules assigned to your role.")
    st.stop()

menu = st.sidebar.radio(
    "Select Module",
    allowed_modules
)


if "ingredients" not in st.session_state:
    st.session_state.ingredients = [
        {"Name": "Glycerin", "Function": "Humectant"},
        {"Name": "Carbopol 940", "Function": "Thickener"},
        {"Name": "BTMS-50", "Function": "Conditioning emulsifier"},
        {"Name": "CAPB", "Function": "Surfactant"},
        {"Name": "Panthenol", "Function": "Conditioning agent"},
        {"Name": "EDTA", "Function": "Chelating agent"}
    ]

# DASHBOARD
if menu == "Dashboard":
    st.header("Welcome to COSMO AI LAB")

    c1, c2, c3 = st.columns(3)
    c1.metric("Ingredients", len(st.session_state.ingredients))
    c2.metric("Modules", 6)
    c3.metric("AI Engine", "Gemini")

    st.divider()
    st.write("Your Cosmetic R&D Workspace")
    st.write("• AI Formulation Assistant")
    st.write("• Ingredient Database")
    st.write("• Batch Calculator")
    st.write("• Formula Builder")
    st.write("• SOP Generator")
    st.write("• COA Generator")

elif menu == "Team Management":
    st.header("👥 Team Management")
    st.caption("Manage your COSMO AI LAB company team")

    if st.session_state.auth_user.get("role") != "Owner":
        st.error("Only Company Owner can manage team members.")
        st.stop()

    user_id = st.session_state.auth_user["id"]
    company_id = st.session_state.auth_user.get("company_id")

    if not company_id:
        st.error("Company workspace not found.")
        st.stop()

    st.subheader("➕ Invite New Employee")

    employee_email = st.text_input(
        "Employee Email",
        placeholder="employee@example.com",
        key="employee_invite_email"
    )

    employee_role = st.selectbox(
        "Assign Role",
        ["Admin", "R&D", "Production", "QA/QC"],
        key="employee_invite_role"
    )

    if st.button("📨 Send Employee Invitation"):
        if not employee_email.strip():
            st.warning("Please enter employee email.")

        else:
            try:
                response = supabase.functions.invoke(
                    "swift-service",
                    invoke_options={
                        "body": {
                            "company_id": company_id,
                            "email": employee_email.strip(),
                            "role": employee_role
                        }
                    }
                )

                result_data = json.loads(response.decode("utf-8"))

                if result_data.get("success"):
                    st.success("Employee invitation sent successfully!")
                    st.rerun()
                else:
                    st.error(
                        result_data.get("error", "Invitation failed.")
                    )

            except Exception as e:
                st.error("Employee invitation failed.")
                st.caption(str(e))

    st.subheader("🏢 Company Team")

    try:
        team_result = (
            supabase.table("company_members")
            .select("user_id, role, created_at")
            .eq("company_id", company_id)
            .execute()
        )

        team_members = team_result.data or []

        st.metric("Total Team Members", len(team_members))

        for member in team_members:
            with st.expander(
                f"{member['role']} — {member['user_id']}"
            ):
                st.write("User ID:", member["user_id"])
                st.write("Role:", member["role"])

    except Exception as e:
        st.error("Could not load team members.")
        st.caption(str(e))

elif menu == "Formula Library":
    st.header("📚 Formula Library")
    st.caption("Save, Search and Manage Your Cosmetic Formulations")

    if "auth_user" not in st.session_state:
        st.warning("Please login first.")
        st.stop()

    user_id = st.session_state.auth_user["id"]

    st.subheader("➕ Save New Formula")

    with st.form("save_formula_form"):
        product_name = st.text_input(
            "Product Name",
            placeholder="Example: Premium Hand Cream"
        )

        batch_size = st.number_input(
            "Batch Size (kg)",
            min_value=0.0,
            value=1.0
        )

        target_ph = st.text_input(
            "Target pH",
            placeholder="Example: 5.5-6.0"
        )

        formula_text = st.text_area(
            "Formula Ingredients",
            placeholder="Water, 70\nGlycerin, 5\nEDTA, 0.1"
        )

        generated_formula = st.text_area(
            "Complete Formula / AI Report",
            placeholder="Paste your complete AI-generated formula here..."
        )

        save_button = st.form_submit_button("💾 Save Formula")

    if save_button:
        if product_name.strip() and formula_text.strip():
            try:
                supabase.table("formula_library").insert({
                    "user_id": user_id,
                    "product_name": product_name.strip(),
                    "batch_size": batch_size,
                    "target_ph": target_ph.strip(),
                    "formula_text": formula_text.strip(),
                    "generated_formula": generated_formula.strip()
                }).execute()

                st.success("Formula saved successfully!")

            except Exception as e:
                st.error("Formula could not be saved.")
                st.caption(str(e))
        else:
            st.warning("Enter Product Name and Formula Ingredients.")

    st.divider()
    st.subheader("📖 My Saved Formulas")

    search_formula = st.text_input(
        "Search Formula",
        placeholder="Search by product name..."
    )

    try:
        result = (
            supabase.table("formula_library")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )

        saved_formulas = result.data or []

        if search_formula.strip():
            saved_formulas = [
                item for item in saved_formulas
                if search_formula.lower()
                in item["product_name"].lower()
            ]

        settings_result = (
            supabase.table("company_settings")
            .select("*")
            .eq("user_id", user_id)
            .execute()
        )

        company_settings = (
            settings_result.data[0]
            if settings_result.data
            else {}
        )

        if not saved_formulas:
            st.info("No saved formulas found.")    
        for item in saved_formulas:
            with st.expander(item["product_name"]):
                st.write("Batch Size:", item["batch_size"], "kg")
                st.write("Target pH:", item["target_ph"])
                st.text_area(
                    "Ingredients",
                    value=item["formula_text"],
                    disabled=True,
                    key=f"formula_text_{item['id']}"
                )

                if item.get("generated_formula"):
                    st.text_area(
                        "Complete Formula / AI Report",
                        value=item["generated_formula"],
                        disabled=True,
                        key=f"formula_report_{item['id']}"
                    )
                    st.download_button(
                        label="📄 Download Formulation PDF",
                        data=build_formula_pdf(
                            item,
                            company_settings
                        ),
                        file_name=re.sub(
                            r"[^a-zA-Z0-9_-]",
                            "_",
                            item["product_name"]
                        ) + ".pdf",
                        mime="application/pdf",
                        key=f"download_pdf_{item['id']}"
                    )
                if st.button(
                    "🗑️ Delete Formula",
                    key=f"delete_formula_{item['id']}"
                ):
                    supabase.table("formula_library").delete().eq(
                        "id", item["id"]
                    ).eq("user_id", user_id).execute()

                    st.success("Formula deleted.")
                    st.rerun()

    except Exception as e:
        st.error("Could not load Formula Library.")
        st.caption(str(e))

elif menu == "BMR Generator":
    st.header("📋 Batch Manufacturing Record")
    st.caption("Create and Save Cosmetic Manufacturing Batch Records")

    if "auth_user" not in st.session_state:
        st.warning("Please login first.")
        st.stop()

    user_id = st.session_state.auth_user["id"]

    st.subheader("1. Product & Batch Information")

    with st.form("bmr_form"):
        product_name = st.text_input("Product Name")
        batch_number = st.text_input("Batch Number")

        col1, col2 = st.columns(2)

        with col1:
            batch_size = st.number_input(
                "Batch Size (kg)",
                min_value=0.1,
                value=10.0
            )

        with col2:
            manufacturing_date = st.date_input(
                "Manufacturing Date"
            )

        target_ph = st.text_input(
            "Target pH",
            placeholder="Example: 5.5-6.0"
        )

        serial_number = st.text_input("BMR Document Serial Number")

        document_revision = st.text_input(
            "Document Revision",
            value="00"
        )

        manufacturing_start = st.text_input(
            "Manufacturing Start (ISO format)",
            placeholder="2026-12-16T08:00:00+05:30"
        )

        manufacturing_end = st.text_input(
            "Manufacturing End (ISO format)",
            placeholder="2026-12-16T12:00:00+05:30"
        )

        analytical_report_reference = st.text_input(
            "Raw Material Analytical Report Reference"
        )

        actual_production_kg = st.number_input(
            "Actual Bulk Production (kg)",
            min_value=0.0,
            value=0.0
        )

        packing_particulars = st.text_area(
            "Packing Details",
            placeholder="Pack size, packaging material lot number, packed quantity..."
        )

        finished_pack_release_date = st.text_input(
            "Finished Pack Release Date (YYYY-MM-DD)"
        )

        deviation_details = st.text_area(
            "Deviation / Corrective Action Details"
        )

        st.subheader("2. Formula Selection")

        try:
            formula_result = (
                supabase.table("formula_library")
                .select("id, product_name, formula_text")
                .eq("user_id", user_id)
                .order("created_at", desc=True)
                .execute()
            )

            formulas = formula_result.data or []

        except Exception as e:
            formulas = []
            st.error("Could not load Formula Library.")
            st.caption(str(e))

        formula_options = {
            "Manual Entry": None
        }

        for formula in formulas:
            label = (
                f'{formula["product_name"]} '
                f'(ID: {formula["id"]})'
            )
            formula_options[label] = formula

        selected_formula = st.selectbox(
            "Select Saved Formula",
            list(formula_options.keys())
        )

        selected_data = formula_options[selected_formula]

        if selected_data:
            formula_id = selected_data["id"]
            default_formula = selected_data.get("formula_text", "")
        else:
            formula_id = None
            default_formula = ""

        formula_text = st.text_area(
            "Formula Ingredients",
            value=default_formula,
            height=150,
            help="Enter ingredients and percentages."
        )

        st.subheader("3. Raw Material & Manufacturing Details")

        raw_material_details = st.text_area(
            "Raw Material Details",
            placeholder=(
                "Example:\n"
                "Glycerin | Lot No: G001 | Planned: 5 kg | Actual: 5 kg\n"
                "CAPB | Lot No: C001 | Planned: 10 kg | Actual: 10 kg"
            ),
            height=150
        )

        manufacturing_process = st.text_area(
            "Manufacturing Process",
            placeholder="Enter step-by-step manufacturing process..."
        )

        equipment_details = st.text_area(
            "Equipment Details",
            placeholder="Example: SS Mixing Vessel, Homogenizer..."
        )

        st.subheader("4. Quality Control")

        qc_observations = st.text_area(
            "QC Observations",
            placeholder="Appearance, colour, odour, pH, viscosity..."
        )

        st.subheader("5. Authorization")

        col1, col2, col3 = st.columns(3)

        with col1:
            prepared_by = st.text_input("Prepared By")

        with col2:
            checked_by = st.text_input("Checked By")

        with col3:
            approved_by = st.text_input("Approved By")

        save_bmr = st.form_submit_button(
            "💾 Save BMR Record"
        )

    if save_bmr:
        if not product_name.strip() or not batch_number.strip():
            st.warning("Enter Product Name and Batch Number.")

        elif not formula_text.strip():
            st.warning("Enter Formula Ingredients.")

        else:
            try:
                import json

                material_lines = [
                    line.strip()
                    for line in raw_material_details.splitlines()
                    if line.strip()
                ]

                
                bmr_data = {
                    "user_id": user_id,
                    "product_name": product_name.strip(),
                    "batch_number": batch_number.strip(),
                    "batch_size": batch_size,
                    "manufacturing_date": str(manufacturing_date),
                    "target_ph": target_ph.strip(),
                    "formula_id": formula_id,
                    "raw_material_details": material_lines,
                    "manufacturing_process": manufacturing_process,
                    "equipment_details": equipment_details,
                    "qc_observations": qc_observations,
                    "prepared_by": prepared_by,
                    "checked_by": checked_by,
                    "approved_by": approved_by,
                    "serial_number": serial_number,
                    "document_revision": document_revision,
                    "manufacturing_start": manufacturing_start.strip() or None,
                    "manufacturing_end": manufacturing_end.strip() or None,
                    "analytical_report_reference": analytical_report_reference,
                    "actual_production_kg": actual_production_kg,
                    "packing_particulars": [
                        line.strip()
                        for line in packing_particulars.splitlines()
                        if line.strip()
                    ],
                    "finished_pack_release_date": finished_pack_release_date.strip() or None,
                    "deviation_details": deviation_details
                }

                supabase.table("bmr_records").insert(
                    bmr_data
                ).execute()


                supabase.table("bmr_records").insert(
                    bmr_data
                ).execute()

                st.success("BMR Record saved successfully!")

            except Exception as e:
                st.error("BMR could not be saved.")
                st.code(str(e))

    try:
        settings_result = (
            supabase.table("company_settings")
            .select("*")
            .eq("user_id", user_id)
            .execute()
        )

        company_settings = (
            settings_result.data[0]
            if settings_result.data
            else {}
        )

    except Exception as e:
        company_settings = {}
        st.warning("Company settings could not be loaded.")

    st.divider()
    st.subheader("📚 My Saved BMR Records")

    try:
        bmr_result = (
            supabase.table("bmr_records")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )

        for record in bmr_result.data or []:
            with st.expander(
                f'{record["product_name"]} - {record["batch_number"]}'
            ):
                st.write("Batch Size:", record["batch_size"], "kg")
                st.write("Manufacturing Date:", record["manufacturing_date"])
                st.write("Target pH:", record["target_ph"])
                st.write("Manufacturing Process:", record["manufacturing_process"])
                st.write("Equipment:", record["equipment_details"])
                st.write("QC Observations:", record["qc_observations"])
                st.write("Prepared By:", record["prepared_by"])
                st.write("Checked By:", record["checked_by"])
                st.write("Approved By:", record["approved_by"])

                st.download_button(
                    label="📄 Download BMR PDF",
                    data=build_bmr_pdf(record, company_settings),
                    file_name=f'BMR_{record["batch_number"]}.pdf',
                    mime="application/pdf",
                    key=f'bmr_pdf_{record["id"]}'
                )

                st.text_area(
                    "Raw Material Details",
                    value="\n".join(
                        record.get("raw_material_details") or []
                    ),
                    disabled=True,
                    key=f'bmr_materials_{record["id"]}'
                )

    except Exception as e:
        st.error("Could not load BMR records.")
        st.caption(str(e))


elif menu == "BPR Generator":
    st.header("📦 Batch Packing Record")
    st.caption("Cosmetic Product - Batch Packing & Reconciliation")

    if "auth_user" not in st.session_state:
        st.warning("Please login first.")
        st.stop()

    user_id = st.session_state.auth_user["id"]

    with st.form("bpr_form"):

        st.subheader("01. Product & Batch Details")

        
        serial_number = st.text_input(
            "BPR Document Serial Number",
            placeholder="Example: BPR-2026-001"
        )

        document_revision = st.text_input(
            "Document Revision",
            value="00"
        )

        product_name = st.text_input("Product Name")
        batch_number = st.text_input("Batch Number")
        packing_date = st.date_input("Packing Date")


        st.subheader("02. Packing Specifications")

        pack_size = st.text_input(
            "Pack Size",
            placeholder="Example: 100 ml / 200 g"
        )

        total_units_planned = st.number_input(
            "Total Units Planned",
            min_value=0,
            step=1
        )

        total_units_packed = st.number_input(
            "Total Units Packed",
            min_value=0,
            step=1
        )

        rejected_units = st.number_input(
            "Rejected Units",
            min_value=0,
            step=1
        )

        damaged_units = st.number_input(
            "Damaged Units",
            min_value=0,
            step=1
        )

        st.subheader("03. Packaging Material Traceability")

        
                    
        packaging_materials = st.text_area(
            "Packaging Materials",
            placeholder=(
                "White Bottle\n"
                "Black Pump\n"
                "Label\n"
                "Carton"
            )
        )

        st.subheader("03A. Packaging Material Reconciliation")

        material_reconciliation_text = st.text_area(
            "Material-wise Lot & Quantity Details",
            placeholder=(
                "White Bottle | LOT-101 | 1000 | 970 | 30\n"
                "Black Pump | LOT-102 | 1000 | 970 | 30\n"
                "Label | LOT-103 | 1000 | 970 | 30\n"
                "Carton | LOT-104 | 1000 | 970 | 30"
            ),
            help="Format: Material Name | Lot Number | Issued Qty | Used Qty | Returned Qty"
        )


        st.subheader("04. Packing Process")

        packing_process = st.text_area(
            "Packing Process",
            placeholder="Describe the packing steps..."
        )

        st.subheader("05. Quality Control")

        qc_observations = st.text_area(
            "QC Observations",
            placeholder="Leak test, visual inspection, coding, weight checks..."
        )

        st.subheader("03B. PACKING QUALITY CONTROL CHECKLIST")

        qc_items = [
            "Appearance",
            "Fill Quantity",
            "Leakage Test",
            "Label Verification",
            "Batch Coding",
            "Packaging Condition"
        ]

        packing_qc_checklist = []

        for item in qc_items:
            st.markdown(f"**{item}**")

            qc_status = st.selectbox(
                f"{item} Status",
                ["Not Checked", "Pass", "Fail", "Not Applicable"],
                key=f"bpr_qc_{item}"
            )

            qc_remark = st.text_input(
                f"{item} Remarks",
                key=f"bpr_qc_remark_{item}"
            )

            packing_qc_checklist.append({
                "inspection_point": item,
                "status": qc_status,
                "remarks": qc_remark
            })

        reconciliation_details = st.text_area(
            "Reconciliation Details",
            placeholder="Issued, used, returned and rejected packaging materials..."
        )

        st.subheader("06. Review & Authorization")

        prepared_by = st.text_input("Prepared By")
        checked_by = st.text_input("Checked By")
        approved_by = st.text_input("Approved By")

        approval_status = st.selectbox(
            "Document Approval Status",
            ["Draft", "Under Review", "Approved", "Rejected"]
        )

        approval_remarks = st.text_area(
            "Approval / Review Remarks",
            placeholder="Enter review comments, corrections or approval remarks..."
        )

        save_bpr = st.form_submit_button("💾 Save BPR Record")

    if save_bpr:
        if not product_name.strip() or not batch_number.strip():
            st.warning("Enter Product Name and Batch Number.")

        elif total_units_packed + rejected_units + damaged_units > total_units_planned:
            st.error("Packed + rejected + damaged units cannot exceed planned units.")

        else:
            try:
                material_lines = [
                    line.strip()
                    for line in packaging_materials.splitlines()
                    if line.strip()
                ]

                reconciliation_lines = []

                for line in material_reconciliation_text.splitlines():
                    if line.strip():
                        parts = [x.strip() for x in line.split("|")]

                        if len(parts) != 5:
                            st.error(
                                "Invalid material reconciliation format. "
                                "Use: Material | Lot | Issued | Used | Returned"
                            )
                            st.stop()

                        reconciliation_lines.append({
                            "material_name": parts[0],
                            "lot_number": parts[1],
                            "issued_qty": parts[2],
                            "used_qty": parts[3],
                            "returned_qty": parts[4]
                        })

                accounted_units = (
                    total_units_packed
                    + rejected_units
                    + damaged_units
                )

                balance_units = (
                    total_units_planned - accounted_units
                )

                bpr_data = {
                    "user_id": user_id,
                    "product_name": product_name.strip(),
                    "batch_number": batch_number.strip(),
                    "serial_number": serial_number.strip(),
                    "document_revision": document_revision.strip(),
                    "packing_date": str(packing_date),
                    "pack_size": pack_size.strip(),
                    "packaging_materials": material_lines,
                    "total_units_planned": total_units_planned,
                    "total_units_packed": total_units_packed,
                    "rejected_units": rejected_units,
                    "damaged_units": damaged_units,

                    "accounted_units": accounted_units,
                    "balance_units": balance_units,
                    "material_reconciliation": reconciliation_lines,
                    "reconciliation_details": reconciliation_details,
                    "packing_process": packing_process,
                    "qc_observations": qc_observations,
"packing_qc_checklist": packing_qc_checklist,
                    
                    "prepared_by": prepared_by,
                    "checked_by": checked_by,
                    "approved_by": approved_by,
                    "approval_status": approval_status,
                    "approval_remarks": approval_remarks
                }


                supabase.table("bpr_records").insert(
                    bpr_data
                ).execute()

                st.success("BPR Record saved successfully!")

            except Exception as e:
                st.error("BPR could not be saved.")
                st.caption(str(e))

     
            
    company_settings = {}

    try:
        settings_result = (
            supabase.table("company_settings")
            .select("*")
            .eq("user_id", user_id)
            .execute()
        )

        if settings_result.data:
            company_settings = settings_result.data[0]

    except Exception as e:
        st.warning("Company settings could not be loaded.")
        st.caption(str(e))

    st.divider()
    st.subheader("📚 My Saved BPR Records")

    try:
        bpr_result = (
            supabase.table("bpr_records")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )

        saved_bpr_records = bpr_result.data or []

        if not saved_bpr_records:
            st.info("No saved BPR records found.")

        for record in saved_bpr_records:
            with st.expander(
                f'{record["product_name"]} - {record["batch_number"]}'
            ):
                st.write("Packing Date:", record["packing_date"])
                st.write("Pack Size:", record["pack_size"])
                st.write("Planned Units:", record["total_units_planned"])
                st.write("Packed Units:", record["total_units_packed"])
                st.write("Rejected Units:", record["rejected_units"])
                st.write("Damaged Units:", record["damaged_units"])

                st.write("Packaging Materials:")

                materials = record.get("packaging_materials") or []

                for material in materials:
                    st.write("•", material)

                st.write("Packing Process:", record["packing_process"])
                st.write("QC Observations:", record["qc_observations"])
                st.write("Reconciliation:", record["reconciliation_details"])
                st.write("Prepared By:", record["prepared_by"])
                st.write("Checked By:", record["checked_by"])
                st.write("Approved By:", record["approved_by"])

                st.download_button(
                    label="📄 Download BPR PDF",
                    data=build_bpr_pdf(record, company_settings),
                    file_name=f'BPR_{record["batch_number"]}.pdf',
                    mime="application/pdf",
                    key=f'bpr_pdf_{record["id"]}'
                )

    except Exception as e:
        st.error("Could not load BPR records.")
        st.caption(str(e))



# AI ASSISTANT
elif menu == "AI Assistant":
    st.header("🤖 COSMO AI Assistant")

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    question = st.chat_input(
        "Ask your cosmetic formulation question..."
    )

    if question:
        st.session_state.chat_history.append(
            {"role": "user", "content": question}
        )

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            try:
                api_key = st.secrets["GEMINI_API_KEY"]

                client = genai.Client(api_key=api_key)

                history = ""
                for msg in st.session_state.chat_history[-10:]:
                    history += (
                        msg["role"].upper()
                        + ": "
                        + msg["content"]
                        + "\n"
                    )

                prompt = """
You are COSMO AI LAB, a cosmetic R&D assistant.

Help users understand:
- Cosmetic ingredients and their functions
- Formulation development
- Percentages and batch calculations
- pH and manufacturing procedures
- Quality control and stability

Give clear, practical answers.

Important:
Never invent supplier specifications.
Never claim a formula is clinically or stability tested.
Mention that proposed formulas require laboratory trials,
preservation testing, stability testing, compatibility
testing, safety assessment and regulatory review.

Do not present an untested formula as approved for sale.

Conversation:
""" + history

                response = client.models.generate_content(
                    model="gemini-3.8-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        max_output_tokens=1200
                    )
                )

                answer = response.text

                st.markdown(answer)

                st.session_state.chat_history.append(
                    {"role": "assistant", "content": answer}
                )

            except Exception as e:
                st.error("Gemini connection error:")
                st.code(str(e))

    if st.button("Clear Chat"):
        st.session_state.chat_history = []
        st.rerun()


# ADVANCED FORMULA GENERATOR

elif menu == "Advanced Formula Generator":
    st.header("🧪 Advanced Formula Generator 2.0")
    st.caption("AI-powered Cosmetic R&D and Formulation Development")

    product = st.text_input(
        "Product Name",
        placeholder="Example: Premium Hair Conditioner"
    )

    batch = st.number_input(
        "Batch Size (kg)",
        min_value=0.1,
        value=1.0
    )

    texture = st.selectbox(
        "Desired Texture",
        [
            "Cream", "Gel", "Lotion",
            "Serum", "Clear Liquid", "Opaque Gel"
        ]
    )

    materials = st.text_area(
        "Available Raw Materials",
        placeholder="BTMS-50\nCTAC 30%\nCetearyl Alcohol\nGlycerin"
    )

    target_ph = st.text_input(
        "Target pH",
        placeholder="Example: 4.5 - 5.0"
    )

    requirements = st.text_area(
        "Special Requirements",
        placeholder="Premium feel, easy detangling, silicone-free..."
    )

    if st.button("🚀 Generate Advanced Formula"):

        if not product.strip() or not materials.strip():
            st.warning("Enter product name and raw materials.")

        else:
            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"]
                )

                prompt = f"""
You are COSMO AI LAB, a cosmetic formulation R&D assistant.

Develop a preliminary cosmetic formulation.

PRODUCT: {product}
BATCH SIZE: {batch} kg
TEXTURE: {texture}
AVAILABLE MATERIALS: {materials}
TARGET PH: {target_ph}
REQUIREMENTS: {requirements}

Provide the following sections:

1. FORMULATION OVERVIEW
Explain the formulation concept.

2. PHASE-WISE FORMULA TABLE
Create Phase A, Phase B, Phase C as appropriate.
Include ingredient name, INCI, function, percentage and quantity in kg and grams.

3. FORMULA CALCULATION
All ingredient percentages must total exactly 100%.
Calculate each quantity using the requested batch size.
Include water q.s. to 100% where appropriate.
Show the final total.

4. MANUFACTURING SOP
Explain phase preparation, addition sequence,
mixing, heating and cooling where applicable.
Do not invent equipment specifications.

5. PH ADJUSTMENT
Explain target pH and suitable adjustment considerations.
Do not invent adjustment quantities.

6. COMPATIBILITY RISKS
Identify known and uncertain compatibility concerns.

7. QUALITY CONTROL
Suggest appearance, pH, viscosity, stability,
microbiological and other relevant tests.

8. LAB TRIAL REQUIREMENTS
Clearly identify assumptions and missing supplier specifications.

IMPORTANT:
- Do not invent raw material grades or concentrations.
- Distinguish active matter from supplied solution concentration.
- Do not assume unknown ingredients are compatible.
- Do not invent exact processing parameters without justification.
- Formula must total 100%, or clearly explain why a reliable
  formula cannot yet be calculated.
- Never claim the formula is validated or commercially approved.
"""


                
                with st.spinner("Developing advanced formulation..."):
                    import time

                    response = None

                    for attempt in range(3):
                        try:
                            response = client.models.generate_content(
                                model="gemini-3.5-flash-lite",
                                contents=prompt
                            )
                            break

                        except Exception as e:
                            error_text = str(e)

                            if "503" in error_text or "UNAVAILABLE" in error_text:
                                if attempt < 2:
                                    time.sleep(2 ** (attempt + 1))
                                else:
                                    st.error("Gemini server is busy. Please try again later.")
                                    st.stop()
                            else:
                                raise

                    
                    if response is not None and response.text:
                        st.session_state["generated_formula"] = response.text
                        st.session_state["generated_product"] = product
                        st.session_state["generated_batch"] = batch
                        st.session_state["generated_target_ph"] = target_ph
                        st.session_state["generated_materials"] = materials

                        st.subheader("🧪 Generated Formulation")
                        st.markdown(response.text)

                        st.download_button(
                            "📥 Download Formulation",
                            response.text,
                            file_name="cosmo_advanced_formula.txt"
                        )

                    else:
                        st.warning("AI returned an empty response.")



            except Exception as e:
                st.error("Formula generation failed.")
                st.code(str(e))

    if st.session_state.get("generated_formula"):
        st.divider()

        if st.button("💾 Save Generated Formula to Library"):
            try:
                user_id = st.session_state.auth_user["id"]

                supabase.table("formula_library").insert({
                    "user_id": user_id,
                    "product_name": st.session_state["generated_product"],
                    "batch_size": st.session_state["generated_batch"],
                    "target_ph": st.session_state["generated_target_ph"],
                    "formula_text": st.session_state["generated_materials"],
                    "generated_formula": st.session_state["generated_formula"]
                }).execute()

                st.success("Formula saved successfully!")

            except Exception as e:
                st.error("Formula could not be saved.")
                st.code(str(e))

# FORMULA VALIDATION ENGINE 2.0
elif menu == "Formula Validation":
    import pandas as pd

    st.header("🧪 Formula Validation Engine 2.0")
    st.caption("Automatic Percentage, Duplicate & Batch Calculation Checker")

    batch_size = st.number_input(
        "Batch Size (kg)",
        min_value=0.1,
        value=1.0,
        step=0.5
    )

    target_ph = st.text_input(
        "Target pH (Optional)",
        placeholder="Example: 5.5 - 6.0"
    )

    measured_ph = st.text_input(
        "Measured Formula pH (Optional)",
        placeholder="Example: 5.8"
    )

    formula = st.text_area(
        "Enter Ingredients and Percentages",
        height=220,
        placeholder="Water, QS\nGlycerin, 5\nEDTA, 0.1\nPreservative, 1\nCCTG, 5"
    )

    st.caption(
        "Format: Ingredient, Percentage. "
        "For water Q.S., enter Water, QS on a separate line."
    )

    # AI FORMULATION RISK ANALYZER
    if st.button("🤖 Analyze Formulation Risks"):
        if formula.strip():
            prompt = f"""
You are a cosmetic formulation R&D assistant.

Analyze this cosmetic formula:

{formula}

Batch Size: {batch_size} kg
Target pH: {target_ph}

Provide the following sections:

1. Ingredient Function Analysis
2. Ingredient Compatibility Risks
3. Possible Incompatibility Warnings
4. pH Related Risks
5. Emulsion and Stability Risks
6. Preservative System Review
7. Manufacturing Precautions
8. Recommended Laboratory Tests

Important:
- Do not invent ingredient specifications.
- Mention when supplier TDS or COA is required.
- Do not claim that the formula is stable or safe without testing.
- Clearly distinguish confirmed facts from possible risks.
- Give practical cosmetic R&D guidance.
"""

            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"]
                )

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                if response.text:
                    st.subheader("🧪 AI Formulation Risk Report")
                    st.markdown(response.text)
                else:
                    st.warning("AI returned an empty response.")

            except Exception as e:
                st.error("AI analysis failed.")
                st.caption(str(e))
        else:
            st.warning("Please enter ingredients first.")

    if st.button("🔍 Validate Formula", type="primary"):
        try:
            rows = []
            total = 0.0
            names = []
            qs_found = False

            for line_number, line in enumerate(
                formula.strip().split("\n"), start=1
            ):
                if not line.strip():
                    continue

                if "," not in line:
                    raise ValueError(
                        f"Line {line_number}: Use Ingredient, Percentage"
                    )

                name, percentage_text = line.rsplit(",", 1)
                name = name.strip()
                percentage_text = percentage_text.strip()

                if not name:
                    raise ValueError(
                        f"Line {line_number}: Ingredient name is missing."
                    )

                if percentage_text.upper() in ["QS", "Q.S.", "Q.S"]:
                    if qs_found:
                        raise ValueError(
                            "Only one Q.S. ingredient is allowed."
                        )
                    qs_found = True
                    rows.append({
                        "Ingredient": name,
                        "Percentage (%)": None
                    })
                    names.append(name.lower())
                    continue

                percentage = float(percentage_text)

                if percentage < 0 or percentage > 100:
                    raise ValueError(
                        f"{name}: Percentage must be between 0 and 100."
                    )

                total += percentage
                names.append(name.lower())

                rows.append({
                    "Ingredient": name,
                    "Percentage (%)": percentage
                })

            if not rows:
                st.warning("Please enter ingredients.")
                st.stop()

            # Duplicate ingredient check
            duplicates = sorted({
                name for name in names if names.count(name) > 1
            })

            # Q.S. calculation
            qs_percentage = 100 - total

            if qs_found:
                if qs_percentage < -0.01:
                    st.error(
                        "Q.S. calculation failed: "
                        "Fixed ingredients exceed 100%."
                    )
                    st.stop()

                for row in rows:
                    if row["Percentage (%)"] is None:
                        row["Percentage (%)"] = round(
                            max(0, qs_percentage), 4
                        )
                        row["Q.S. Calculated"] = True

                total = 100.0

            # Quantity calculation
            for row in rows:
                percentage = row["Percentage (%)"]
                quantity = batch_size * percentage / 100

                row["Quantity (kg)"] = round(quantity, 4)
                row["Quantity (g)"] = round(quantity * 1000, 2)

            st.subheader("📊 Formula Report")
            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True
            )

            st.metric("Total Formula", f"{total:.2f}%")
            st.metric("Batch Size", f"{batch_size:.2f} kg")

            if qs_found:
                st.success(
                    f"Q.S. ingredient calculated: {qs_percentage:.4f}%"
                )

            if abs(total - 100) < 0.01:
                st.success("Formula total is 100%.")
            else:
                st.error(
                    f"Formula total is {total:.2f}%. "
                    f"Difference: {100-total:.2f}%"
                )

            # Duplicate warnings
            if duplicates:
                st.error(
                    "Duplicate ingredients detected: "
                    + ", ".join(duplicates)
                )
            else:
                st.success("No duplicate ingredient names detected.")

    
            # ADVANCED pH RANGE VALIDATOR
            if measured_ph.strip():
                try:
                    ph_value = float(measured_ph)

                    if not 0 <= ph_value <= 14:
                        st.error("Measured pH must be between 0 and 14.")

                    elif not target_ph.strip():
                        st.info(
                            f"Measured pH: {ph_value}. "
                            "Enter target pH range for comparison."
                        )

                    else:
                        import re

                        match = re.fullmatch(
                            r"\s*(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*",
                            target_ph.strip(),
                            re.IGNORECASE
                        )

                        if match:
                            lower = float(match.group(1))
                            upper = float(match.group(2))

                            if not 0 <= lower <= upper <= 14:
                                st.error("Invalid target pH range.")

                            elif lower <= ph_value <= upper:
                                st.success(
                                    f"PASS: pH {ph_value} is within "
                                    f"target range {lower}-{upper}."
                                )

                            else:
                                st.error(
                                    f"FAIL: pH {ph_value} is outside "
                                    f"target range {lower}-{upper}."
                                )

                        else:
                            target_value = float(target_ph)

                            if not 0 <= target_value <= 14:
                                st.error("Target pH must be between 0 and 14.")

                            elif abs(ph_value - target_value) <= 0.1:
                                st.success("PASS: pH is close to target.")

                            else:
                                st.warning(
                                    f"Measured pH: {ph_value}; "
                                    f"Target pH: {target_value}. "
                                    "Review pH adjustment."
                                )

                except ValueError:
                    st.error("Invalid pH. Example: 5.5 or 5.5-6.0")


        except Exception as e:
            st.error("Formula validation failed.")
            st.code(str(e))


elif menu == "Formula Quality Score":
    st.header("🏆 Formula Quality Score")
    st.caption("AI-Powered Cosmetic Formula Assessment")

    product_name = st.text_input(
        "Product Name",
        placeholder="Example: Premium Hand Cream"
    )

    formula_text = st.text_area(
        "Enter Complete Formula",
        height=220,
        placeholder="Water, 70\nGlycerin, 5\nEDTA, 0.1\nPreservative, 1"
    )

    target_ph = st.text_input(
        "Target pH",
        placeholder="Example: 5.5-6.0"
    )

    measured_ph = st.text_input(
        "Measured pH",
        placeholder="Example: 5.7"
    )

    if st.button("🏆 Calculate Quality Score"):
        if product_name.strip() and formula_text.strip():
            prompt = f"""
You are a cosmetic formulation R&D assessment assistant.

Evaluate this preliminary formula:

Product: {product_name}
Formula:
{formula_text}

Target pH: {target_ph}
Measured pH: {measured_ph}

Give a preliminary score out of 100 using these weights:

1. Ingredient information and completeness: 20
2. Ingredient compatibility: 25
3. pH suitability: 15
4. Preservative system review: 20
5. Stability and QC planning: 20

Output:
- Total score out of 100
- Score for each category
- Strengths
- Missing information
- Potential formulation risks
- Recommended laboratory tests
- Improvement suggestions

Rules:
- Do not invent ingredient specifications.
- If information is missing, mark it as not assessed.
- Do not award full marks without supporting information.
- Do not claim product safety, efficacy or stability.
- Explain that laboratory testing is required.
"""

            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"]
                )

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                if response.text:
                    st.subheader("📊 Formula Quality Assessment")
                    st.markdown(response.text)
                else:
                    st.warning("AI returned an empty response.")

            except Exception as e:
                st.error("Quality assessment failed.")
                st.caption(str(e))

        else:
            st.warning("Enter product name and formula first.")

elif menu == "Admin Approval Panel":
    st.header("🛡️ Ingredient Approval Panel")

    if not is_admin:
        st.error("Only Admin can access this panel.")
    else:
        st.subheader("Pending Ingredients")

        try:
            result = (
                supabase.table("ingredients")
                .select("*")
                .eq("status", "pending")
                .execute()
            )

            ingredients = result.data

            if not ingredients:
                st.info("No pending ingredients.")

            for item in ingredients:
                with st.container(border=True):
                    st.write("**Ingredient:**", item["name"])
                    st.write("**INCI:**", item["inci_name"])
                    st.write("**Function:**", item["function"])
                    st.write("**Usage:**", item["usage_range"])
                    st.write("**Supplier:**", item["supplier"])
                    st.write("**Notes:**", item["technical_notes"])

                    col1, col2 = st.columns(2)

                    with col1:
                        if st.button("✅ Approve", key=f"approve_{item['id']}"):
                            supabase.table("ingredients").update({
                                "status": "approved",
                                "approved_by": st.session_state.auth_user["id"]
                            }).eq("id", item["id"]).execute()

                            st.success("Ingredient approved!")
                            st.rerun()

                    with col2:
                        if st.button("❌ Reject", key=f"reject_{item['id']}"):
                            supabase.table("ingredients").update({
                                "status": "rejected"
                            }).eq("id", item["id"]).execute()

                            st.success("Ingredient rejected!")
                            st.rerun()

        except Exception as e:
            st.error("Could not load ingredients.")
            st.caption(str(e))



elif menu == "Company Settings":
    st.header("🏢 Company Settings")
    st.caption("Manage your company details for formulation documents")

    user_id = st.session_state.auth_user["id"]

    try:
        result = supabase.table("company_settings") \
            .select("*") \
            .eq("user_id", user_id) \
            .execute()

        settings = result.data[0] if result.data else {}

        with st.form("company_settings_form"):
            company_name = st.text_input(
                "Company Name",
                value=settings.get("company_name") or ""
            )

            company_address = st.text_area(
                "Company Address",
                value=settings.get("company_address") or ""
            )

            prepared_by = st.text_input(
                "Prepared By",
                value=settings.get("prepared_by") or ""
            )

            production_by = st.text_input(
                "Production By",
                value=settings.get("production_by") or ""
            )

            approved_by = st.text_input(
                "Approved By",
                value=settings.get("approved_by") or ""
            )

            submitted = st.form_submit_button("💾 Save Company Settings")

            if submitted:
                supabase.table("company_settings").upsert({
                    "user_id": user_id,
                    "company_name": company_name,
                    "company_address": company_address,
                    "prepared_by": prepared_by,
                    "production_by": production_by,
                    "approved_by": approved_by
                }, on_conflict="user_id").execute()

                st.success("Company settings saved!")

    except Exception as e:
        st.error("Unable to load company settings.")
        st.code(str(e))
elif menu == "Ingredient Database":
    import json

    st.header("🧪 Ingredient Database")
    st.caption("Submit Cosmetic Raw Materials for Admin Approval")

    # AI ANALYZER - BEFORE FORM
    st.subheader("🤖 AI Ingredient Analyzer")

    ai_name = st.text_input("AI Ingredient Name", key="ai_name")
    ai_inci = st.text_input("AI INCI Name", key="ai_inci")

    if st.button("🤖 Generate Technical Details with AI"):
        if ai_name.strip() and ai_inci.strip():

            prompt = f"""
            Analyze this cosmetic raw material.

            Ingredient Name: {ai_name}
            INCI Name: {ai_inci}

            Return ONLY valid JSON:
            {{
                "chemical_description": "",
                "formulation_types": "",
                "compatibility_notes": "",
                "incompatibility_warnings": "",
                "storage_conditions": "",
                "tds_coa_reference": ""
            }}

            Clearly mark uncertain information.
            Do not invent supplier-specific specifications.
            """

            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"]
                )

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                if not response.text:
                    st.error("Gemini returned an empty response.")
                    st.stop()

                data = json.loads(response.text)

                # Set values BEFORE form widgets are created
                st.session_state["chemical_description"] = data.get("chemical_description", "")
                st.session_state["formulation_types"] = data.get("formulation_types", "")
                st.session_state["compatibility_notes"] = data.get("compatibility_notes", "")
                st.session_state["incompatibility_warnings"] = data.get("incompatibility_warnings", "")
                st.session_state["storage_conditions"] = data.get("storage_conditions", "")
                st.session_state["tds_coa_reference"] = data.get("tds_coa_reference", "")

                st.success("AI details generated! Review the form below.")

            except Exception as e:
                st.error("AI analysis failed.")
                st.caption(str(e))

        else:
            st.warning("Enter Ingredient Name and INCI Name first.")

    st.divider()

    # INGREDIENT FORM
    with st.form("ingredient_form"):

        name = st.text_input("Ingredient Name", key="ingredient_name")
        inci = st.text_input("INCI Name", key="ingredient_inci")

        function = st.selectbox("Ingredient Function", [
            "Humectant", "Emulsifier", "Surfactant",
            "Preservative", "Thickener", "Emollient",
            "Active Ingredient", "Conditioning Agent", "Other"
        ])

        usage = st.text_input("Recommended Usage Range (%)")
        ph = st.text_input("pH Compatibility")

        solubility = st.selectbox("Solubility", [
            "Water Soluble", "Oil Soluble",
            "Both", "Dispersible", "Unknown"
        ])

        grade = st.text_input("Grade / Concentration")
        supplier = st.text_input("Supplier Name")
        notes = st.text_area("Technical Notes")

        chemical_description = st.text_area(
            "Chemical Description",
            key="chemical_description"
        )

        formulation_types = st.text_input(
            "Recommended Formulation Types",
            key="formulation_types"
        )

        compatibility_notes = st.text_area(
            "Ingredient Compatibility",
            key="compatibility_notes"
        )

        incompatibility_warnings = st.text_area(
            "Incompatibility Warnings",
            key="incompatibility_warnings"
        )

        storage_conditions = st.text_input(
            "Storage Conditions",
            key="storage_conditions"
        )

        tds_coa_reference = st.text_input(
            "TDS / COA Reference",
            key="tds_coa_reference"
        )

        submitted = st.form_submit_button("Submit for Approval")

    # SAVE INGREDIENT
    if submitted:
        if name.strip() and inci.strip():
            try:
                supabase.table("ingredients").insert({
                    "name": name.strip(),
                    "inci_name": inci.strip(),
                    "function": function,
                    "usage_range": usage,
                    "ph_compatibility": ph,
                    "solubility": solubility,
                    "grade": grade,
                    "supplier": supplier,
                    "technical_notes": notes,
                    "chemical_description": chemical_description,
                    "formulation_types": formulation_types,
                    "compatibility_notes": compatibility_notes,
                    "incompatibility_warnings": incompatibility_warnings,
                    "storage_conditions": storage_conditions,
                    "tds_coa_reference": tds_coa_reference,
                    "status": "pending",
                    "submitted_by": st.session_state.auth_user["id"]
                }).execute()

                st.success("Ingredient submitted for Admin Approval!")

            except Exception as e:
                st.error("Ingredient submission failed.")
                st.caption(str(e))
        else:
            st.warning("Ingredient Name and INCI Name are required.")

    # APPROVED INGREDIENTS
    st.divider()
    st.subheader("Approved Ingredients")

    try:
        result = (
            supabase.table("ingredients")
            .select("*")
            .eq("status", "approved")
            .execute()
        )

        if result.data:
            search_text = st.text_input(
                "🔍 Search Ingredient",
                placeholder="Search by Ingredient or INCI name"
            )

            functions_list = sorted(set(
                item["function"] or "Other"
                for item in result.data
            ))

            selected_function = st.selectbox(
                "Filter by Function",
                ["All"] + functions_list
            )

            filtered_data = [
                item for item in result.data
                if (
                    search_text.lower() in item["name"].lower()
                    or search_text.lower() in (item["inci_name"] or "").lower()
                )
                and (
                    selected_function == "All"
                    or (item["function"] or "Other") == selected_function
                )
            ]

            if filtered_data:
                ingredient_names = [
                    f"{item['name']} — {item['inci_name']}"
                    for item in filtered_data
                ]

                selected_name = st.selectbox(
                    "Select Ingredient",
                    ingredient_names
                )

                selected_index = ingredient_names.index(selected_name)
                item = filtered_data[selected_index]

                st.divider()
                st.subheader("🧪 Ingredient Technical Details")

                st.write("**Ingredient Name:**", item["name"])
                st.write("**INCI Name:**", item["inci_name"])
                st.write("**Function:**", item["function"])
                st.write("**Usage Range:**", item["usage_range"])
                st.write("**pH Compatibility:**", item["ph_compatibility"])
                st.write("**Solubility:**", item["solubility"])
                st.write("**Grade:**", item["grade"])
                st.write("**Supplier:**", item["supplier"])
                st.write("**Technical Notes:**", item.get("technical_notes") or "No notes available")

                st.write("**Chemical Description:**", item.get("chemical_description") or "Not provided")
                st.write("**Recommended Formulation Types:**", item.get("formulation_types") or "Not provided")
                st.write("**Ingredient Compatibility:**", item.get("compatibility_notes") or "Not provided")
                st.write("**Incompatibility Warnings:**", item.get("incompatibility_warnings") or "Not provided")
                st.write("**Storage Conditions:**", item.get("storage_conditions") or "Not provided")
                st.write("**TDS / COA Reference:**", item.get("tds_coa_reference") or "Not provided")

            else:
                st.info("No matching ingredients found.")

        else:
            st.info("No approved ingredients available yet.")

    except Exception as e:
        st.error("Could not load approved ingredients.")
        st.caption(str(e))

elif menu == "Ingredient Compatibility Checker":
    st.header("🧪 Ingredient Compatibility Checker")
    st.caption("AI-powered Cosmetic Ingredient Compatibility Analysis")

    ingredient_1 = st.text_input(
        "First Ingredient",
        placeholder="Example: Niacinamide"
    )

    ingredient_2 = st.text_input(
        "Second Ingredient",
        placeholder="Example: Vitamin C"
    )

    target_ph = st.text_input(
        "Target Formula pH (Optional)",
        placeholder="Example: 5.5"
    )

    if st.button("🔍 Check Compatibility"):
        if ingredient_1.strip() and ingredient_2.strip():

            prompt = f"""
            Analyze compatibility of two cosmetic ingredients.

            Ingredient 1: {ingredient_1}
            Ingredient 2: {ingredient_2}
            Target formula pH: {target_ph or "Not specified"}

            Explain:
            1. Compatibility status
            2. Chemical interaction risks
            3. pH compatibility
            4. Solubility and formulation concerns
            5. Recommended precautions
            6. Supporting technical references or uncertainties

            Do not assume incompatibility without evidence.
            Do not invent supplier-specific data.
            Clearly distinguish established facts from uncertain risks.
            """

            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"]
                )

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                if response.text:
                    st.subheader("Compatibility Analysis")
                    st.write(response.text)
                else:
                    st.warning("AI returned an empty response.")

            except Exception as e:
                st.error("Compatibility analysis failed.")
                st.caption(str(e))

        else:
            st.warning("Enter both ingredient names.")

# BATCH CALCULATOR
elif menu == "Batch Calculator":
    st.header("⚖️ Batch Calculator")

    batch = st.number_input(
        "Batch Size (kg)", min_value=0.1, value=1.0
    )

    ingredient = st.text_input("Ingredient Name")

    percentage = st.number_input(
        "Percentage (%)",
        min_value=0.0,
        max_value=100.0,
        value=1.0
    )

    if st.button("Calculate"):
        quantity = batch * percentage / 100

        st.success(
            ingredient + ": "
            + str(round(quantity, 4)) + " kg"
        )
        st.write("Grams:", round(quantity * 1000, 2))

# FORMULA BUILDER
elif menu == "Formula Builder":
    st.header("🧪 Formula Builder")

    product = st.text_input("Product Name")

    batch = st.number_input(
        "Batch Size (kg)", min_value=0.1, value=1.0
    )

    formula = st.text_area(
        "Enter one ingredient per line: Name, Percentage",
        value="Water, 90\nGlycerin, 5\nPanthenol, 1\nOther, 4"
    )

    if st.button("Calculate Formula"):
        try:
            rows = []
            total = 0

            for line in formula.strip().splitlines():
                name, percent = line.rsplit(",", 1)
                percent = float(percent.strip())

                quantity = batch * percent / 100
                total += percent

                rows.append(
                    {
                        "Ingredient": name.strip(),
                        "Percentage": percent,
                        "Quantity (kg)": round(quantity, 4),
                        "Quantity (g)": round(quantity * 1000, 2)
                    }
                )

            st.table(rows)
            st.write("Total:", round(total, 2), "%")

            if abs(total - 100) < 0.001:
                st.success("Total is 100%")
            else:
                st.warning("Formula total must equal 100%")

        except Exception:
            st.error("Use format: Glycerin, 5")

# SOP GENERATOR
elif menu == "SOP Generator":
    st.header("📋 SOP Generator")

    product = st.text_input("Product Name")
    phases = st.text_area("Phases and Ingredients")
    temperature = st.text_input("Temperature")
    ph = st.text_input("Target pH")
    steps = st.text_area("Manufacturing Steps")

    if st.button("Generate SOP"):
        sop = f"""
COSMO AI LAB - SOP

Product: {product}

Phases and Ingredients:
{phases}

Temperature:
{temperature}

Target pH:
{ph}

Manufacturing Steps:
{steps}

Note: Verify through laboratory trials
and approved manufacturing procedures.
"""

        st.text_area("SOP Preview", sop, height=300)

        st.download_button(
            "Download SOP",
            sop,
            file_name="cosmo_sop.txt"
        )

# COA GENERATOR
elif menu == "COA Generator":
    st.header("📄 COA Generator")

    product = st.text_input("Product Name")
    batch = st.text_input("Batch Number")
    colour = st.text_input("Colour")
    appearance = st.text_input("Appearance")
    ph = st.text_input("pH")
    viscosity = st.text_input("Viscosity")
    remarks = st.text_input("Remarks")

    if st.button("Generate COA"):
        coa = f"""
CERTIFICATE OF ANALYSIS

Product: {product}
Batch Number: {batch}

Colour: {colour}
Appearance: {appearance}
pH: {ph}
Viscosity: {viscosity}
Remarks: {remarks}

For review and approval.
"""

        st.text_area("COA Preview", coa, height=300)

        st.download_button(
            "Download COA",
            coa,
            file_name="cosmo_coa.txt"
        )

st.sidebar.divider()
st.sidebar.caption("COSMO AI LAB")
st.sidebar.caption("Prototype Version 2.0")

    
