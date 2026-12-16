"""PDF (ReportLab) and Excel (OpenPyXL) export service for CLASSMATE AI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from config import REPORTS_DIR
from database.models import SessionRecord
from services.report_service import ReportService, SessionReportData
from utils.error_handler import ReportExportError
from utils.logger import get_logger

logger = get_logger("export_service")


class ExportService:
    """Exports verified session summaries to PDF and Excel formats."""

    def __init__(self, report_service: Optional[ReportService] = None) -> None:
        self._report_service = report_service or ReportService()

    def export_pdf(
        self,
        session: SessionRecord,
        output_dir: Path = REPORTS_DIR,
        custom_path: Optional[Path] = None,
    ) -> Path:
        """Generate a clean structured PDF report using ReportLab."""
        data = self._report_service.build_report_data(session)
        output_path = self._report_service.resolve_output_path(
            session, "pdf", output_dir=output_dir, custom_path=custom_path
        )

        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
            from reportlab.lib.units import cm
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        except Exception as exc:
            raise ReportExportError(f"ReportLab dependency error: {exc}") from exc

        try:
            doc = SimpleDocTemplate(
                str(output_path),
                pagesize=A4,
                rightMargin=1.8 * cm,
                leftMargin=1.8 * cm,
                topMargin=1.8 * cm,
                bottomMargin=1.8 * cm,
                title=f"{data.session_id} Activity Analytics Report",
            )
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                "TitleCustom",
                parent=styles["Title"],
                fontSize=17,
                textColor=colors.HexColor("#0F172A"),
                spaceAfter=6,
            )
            section_style = ParagraphStyle(
                "SectionHeader",
                parent=styles["Heading2"],
                fontSize=12,
                textColor=colors.HexColor("#1E3A8A"),
                spaceBefore=12,
                spaceAfter=6,
            )
            body_style = ParagraphStyle(
                "BodyCustom",
                parent=styles["Normal"],
                fontSize=9.5,
                leading=14,
                textColor=colors.HexColor("#1F2937"),
            )

            story = [
                Paragraph(data.application_name, title_style),
                Paragraph(f"<b>Data Classification:</b> {data.data_origin_label}", body_style),
                Paragraph(f"<b>Report Generated:</b> {data.generated_at}", body_style),
                Spacer(1, 10),
                Paragraph("1. Session Metadata", section_style),
                self._styled_table(
                    [
                        ["Field", "Value"],
                        ["Session ID", data.session_id],
                        ["Session Date", data.session_date],
                        ["Start Time", data.start_time],
                        ["End Time", data.end_time],
                        ["Active Duration", f"{data.duration_formatted} ({data.duration_seconds:.1f}s)"],
                        ["Video / Input Source", data.source_mode],
                        ["Calibration Status", data.calibration_status],
                    ],
                    colors,
                ),
                Paragraph("2. Movement & Posture Summary", section_style),
                Paragraph(data.movement_summary, body_style),
                Spacer(1, 6),
                self._styled_table(
                    [
                        ["Metric", "Recorded Value"],
                        ["Sitting-Related Observations", str(data.sitting_observation)],
                        ["Standing-Related Observations", str(data.standing_observation)],
                        ["Head Movement Count", str(data.head_movement_count)],
                        ["Body Movement Count", str(data.body_movement_count)],
                        ["Posture Change Count", str(data.posture_change_count)],
                    ],
                    colors,
                ),
                Paragraph("3. Eye Activity Summary", section_style),
                self._styled_table(
                    [
                        ["Metric", "Recorded Value"],
                        ["Prolonged Eye-Closure Threshold Events", str(data.eye_event_count)],
                        ["Total Detected Prolonged-Closure Duration", f"{data.eye_closure_duration:.1f} seconds"],
                    ],
                    colors,
                ),
                Paragraph("4. Classroom Sound Intensity Statistics", section_style),
                self._styled_table(
                    [
                        ["Noise Category", "Duration (s)", "Share (%)"],
                        ["LOW", f"{data.low_noise_duration:.1f}", f"{data.noise_percentages['LOW']:.1f}%"],
                        ["MODERATE", f"{data.moderate_noise_duration:.1f}", f"{data.noise_percentages['MODERATE']:.1f}%"],
                        ["HIGH", f"{data.high_noise_duration:.1f}", f"{data.noise_percentages['HIGH']:.1f}%"],
                    ],
                    colors,
                ),
                Paragraph("5. Data Limitations & Privacy Notice", section_style),
                Paragraph(data.data_limitations, body_style),
                Spacer(1, 6),
                Paragraph(
                    "Privacy guarantee: Raw video, raw audio, speech transcripts, and individual student "
                    "identities are never recorded or stored by AulaSense AI.",
                    body_style,
                ),
            ]
            doc.build(story)
            logger.info("PDF report exported to %s", output_path)
            return output_path
        except Exception as exc:
            raise ReportExportError(f"Failed generating PDF report: {exc}") from exc

    def export_excel(
        self,
        session: SessionRecord,
        output_dir: Path = REPORTS_DIR,
        custom_path: Optional[Path] = None,
    ) -> Path:
        """Generate a multi-section Excel workbook using OpenPyXL."""
        data: SessionReportData = self._report_service.build_report_data(session)
        output_path = self._report_service.resolve_output_path(
            session, "xlsx", output_dir=output_dir, custom_path=custom_path
        )

        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
        except Exception as exc:
            raise ReportExportError(f"OpenPyXL dependency error: {exc}") from exc

        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Session Summary"

            header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True, size=12)
            section_font = Font(color="1E3A8A", bold=True, size=11)
            bold_font = Font(bold=True)

            ws.merge_cells("A1:C1")
            ws["A1"] = data.application_name
            ws["A1"].font = header_font
            ws["A1"].fill = header_fill
            ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
            ws.row_dimensions[1].height = 28

            rows = [
                ("Session Metadata", "", ""),
                ("Session ID", data.session_id, ""),
                ("Data Origin", data.data_origin_label, ""),
                ("Date", data.session_date, ""),
                ("Start Time", data.start_time, ""),
                ("End Time", data.end_time, ""),
                ("Session Duration", data.duration_formatted, f"{data.duration_seconds:.1f}s"),
                ("Input Source", data.source_mode, ""),
                ("Calibration Status", data.calibration_status, ""),
                ("Report Generated", data.generated_at, ""),
                ("", "", ""),
                ("Movement & Posture Analytics", "", ""),
                ("Movement Summary", data.movement_summary, ""),
                ("Sitting Observations", data.sitting_observation, "frames"),
                ("Standing Observations", data.standing_observation, "frames"),
                ("Head Movement Count", data.head_movement_count, "events"),
                ("Body Movement Count", data.body_movement_count, "events"),
                ("Posture Change Count", data.posture_change_count, "events"),
                ("", "", ""),
                ("Eye Activity Analytics", "", ""),
                ("Prolonged Closure Event Count", data.eye_event_count, "events"),
                ("Total Prolonged Closure Duration", data.eye_closure_duration, "seconds"),
                ("", "", ""),
                ("Noise Intensity Statistics", "Duration (s)", "Share (%)"),
                ("LOW Noise", data.low_noise_duration, data.noise_percentages["LOW"]),
                ("MODERATE Noise", data.moderate_noise_duration, data.noise_percentages["MODERATE"]),
                ("HIGH Noise", data.high_noise_duration, data.noise_percentages["HIGH"]),
                ("", "", ""),
                ("Data Limitations", data.data_limitations, ""),
            ]

            for r_idx, row_vals in enumerate(rows, start=3):
                for c_idx, val in enumerate(row_vals, start=1):
                    cell = ws.cell(row=r_idx, column=c_idx, value=val)
                    if row_vals[0] in {
                        "Session Metadata",
                        "Movement & Posture Analytics",
                        "Eye Activity Analytics",
                        "Noise Intensity Statistics",
                        "Data Limitations",
                    }:
                        cell.font = section_font
                    elif c_idx == 1 and val:
                        cell.font = bold_font

            ws.column_dimensions["A"].width = 34
            ws.column_dimensions["B"].width = 48
            ws.column_dimensions["C"].width = 18

            wb.save(str(output_path))
            logger.info("Excel report exported to %s", output_path)
            return output_path
        except Exception as exc:
            raise ReportExportError(f"Failed generating Excel report: {exc}") from exc

    @staticmethod
    def _styled_table(rows: list[list[str]], colors_mod):
        from reportlab.platypus import Table, TableStyle

        table = Table(rows, hAlign="LEFT", colWidths=[220, 180] if len(rows[0]) == 2 else [140, 130, 130])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors_mod.HexColor("#1E3A8A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors_mod.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors_mod.HexColor("#CBD5E1")),
                    ("BACKGROUND", (0, 1), (-1, -1), colors_mod.HexColor("#F8FAFC")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return table
