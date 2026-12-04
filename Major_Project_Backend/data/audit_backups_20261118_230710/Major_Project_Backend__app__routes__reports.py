import io
import csv
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Alert, Zone, AuditLog, ZoneThreatHistory
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/reports", tags=["Reporting & Compliance Export"])

@router.get("")
def export_reports(
    range_param: str = Query("today", alias="range"),
    format_param: str = Query("csv", alias="format"),
    db: Session = Depends(get_db)
):
    """
    GET /reports?range=&format=
    Generates downloadable compliance and operational reports in CSV or PDF format.
    Ranges: 'today', '24h', 'week', 'month', 'all'.
    Formats: 'csv', 'pdf'.
    """
    now = now_ist().replace(tzinfo=None)
    if range_param in ("today", "24h"):
        start_date = now - timedelta(days=1)
    elif range_param == "week":
        start_date = now - timedelta(days=7)
    elif range_param == "month":
        start_date = now - timedelta(days=30)
    else:
        start_date = datetime(2020, 1, 1)

    alerts = db.query(Alert).filter(Alert.timestamp >= start_date).order_by(Alert.timestamp.desc()).all()

    if format_param.lower() == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Alert ID", "Timestamp (UTC)", "Zone ID", "Camera ID", "Type",
            "Severity", "Confidence (%)", "Reviewed", "Human Confirmed", "Rule Triggered"
        ])
        for a in alerts:
            writer.writerow([
                a.id,
                a.timestamp.strftime("%Y-%m-%d %H:%M:%S") if a.timestamp else "",
                a.zone_id,
                a.camera_id,
                a.type,
                a.severity.upper(),
                f"{a.confidence:.1f}",
                "Yes" if a.reviewed else "No",
                "Yes" if a.human_confirmed else "No",
                a.rule_name or "N/A"
            ])
        output.seek(0)
        filename = f"surveillance_report_{range_param}_{now.strftime('%Y%m%d_%H%M%S')}.csv"
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    elif format_param.lower() == "pdf":
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib import colors

            buf = io.BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
            styles = getSampleStyleSheet()
            elements = []

            elements.append(Paragraph(f"<b>SURVEILLANCE INCIDENT & AUDIT REPORT</b>", styles["Title"]))
            elements.append(Paragraph(f"Report Generated: {now.strftime('%Y-%m-%d %H:%M:%S UTC')} | Window: {range_param.upper()}", styles["Normal"]))
            elements.append(Spacer(1, 15))

            table_data = [["ID", "Time", "Zone", "Camera", "Type", "Severity", "Conf %", "Confirmed"]]
            for a in alerts[:50]:  # Cap first 50 for clean PDF layout
                table_data.append([
                    str(a.id),
                    a.timestamp.strftime("%H:%M:%S") if a.timestamp else "",
                    a.zone_id,
                    a.camera_id,
                    a.type,
                    a.severity.upper(),
                    f"{a.confidence:.0f}%",
                    "YES" if a.human_confirmed else "NO"
                ])

            t = Table(table_data, colWidths=[35, 55, 45, 65, 80, 65, 55, 65])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A202C")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(t)
            doc.build(elements)
            buf.seek(0)

            filename = f"surveillance_report_{range_param}_{now.strftime('%Y%m%d_%H%M%S')}.pdf"
            return StreamingResponse(
                buf,
                media_type="application/pdf",
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to generate PDF: {e}")
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format '{format_param}'. Choose 'csv' or 'pdf'.")
