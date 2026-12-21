import io
import os
import requests
import xlsxwriter
from PIL import Image as PILImage
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image as RLImage,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def get_image_bytes(image_field):
    if not image_field:
        return None
    try:
        image_field.open("rb")
        content = image_field.read()
        image_field.close()
        if content:
            return io.BytesIO(content)
    except Exception:
        pass

    try:
        if hasattr(image_field, "url") and image_field.url:
            resp = requests.get(image_field.url, timeout=5)
            if resp.status_code == 200:
                return io.BytesIO(resp.content)
    except Exception:
        pass

    return None


def get_absolute_image_url(image_field, request=None):
    """Lấy URL đầy đủ của ảnh để gắn hyperlink."""
    if not image_field:
        return None
    raw_url = getattr(image_field, "url", None)
    if not raw_url:
        return None
    if raw_url.startswith("http"):
        return raw_url
    if request:
        return request.build_absolute_uri(raw_url)
    return raw_url


def generate_conflict_excel(queryset, project_obj=None, request=None):
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    worksheet = workbook.add_worksheet("BaoCaoXungDot")

    # CẤU HÌNH IN ẤN VỪA KHỔ GIẤY A4 NẰM NGANG
    worksheet.set_landscape()
    worksheet.set_paper(9)  # 9 = A4
    worksheet.fit_to_pages(1, 0)
    worksheet.set_margins(left=0.3, right=0.3, top=0.4, bottom=0.4)
    worksheet.hide_gridlines(0)  # Hiển thị đường lưới

    # 1. Styles (Formats)
    fmt_company = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 9,
            "bold": True,
            "font_color": "#1E293B",
            "valign": "vcenter",
        }
    )
    fmt_dept = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 8,
            "italic": True,
            "font_color": "#64748B",
            "valign": "vcenter",
        }
    )
    fmt_title = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 13,
            "bold": True,
            "font_color": "#1E40AF",
            "align": "center",
            "valign": "vcenter",
        }
    )
    fmt_header = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 9,
            "bold": True,
            "font_color": "#FFFFFF",
            "bg_color": "#1E40AF",
            "align": "center",
            "valign": "vcenter",
            "text_wrap": True,
            "border": 1,
            "border_color": "#CBD5E1",
        }
    )
    fmt_cell_center = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 8,
            "font_color": "#334155",
            "align": "center",
            "valign": "vcenter",
            "text_wrap": True,
            "border": 1,
            "border_color": "#CBD5E1",
        }
    )
    fmt_cell_left = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 8,
            "font_color": "#334155",
            "align": "left",
            "valign": "vcenter",
            "text_wrap": True,
            "border": 1,
            "border_color": "#CBD5E1",
        }
    )
    fmt_cell_bold_center = workbook.add_format(
        {
            "font_name": "Arial",
            "font_size": 8,
            "bold": True,
            "font_color": "#1E293B",
            "align": "center",
            "valign": "vcenter",
            "text_wrap": True,
            "border": 1,
            "border_color": "#CBD5E1",
        }
    )

    # 2. Header công ty
    worksheet.merge_range(
        0, 0, 0, 3, "CÔNG TY CỔ PHẦN TƯ VẤN VÀ XÂY DỰNG TECHBUILDING", fmt_company
    )
    worksheet.merge_range(1, 0, 1, 3, "", fmt_dept)

    # 3. Tiêu đề
    title_text = (
        f"BÁO CÁO XUNG ĐỘT THIẾT KẾ - DỰ ÁN: {str(project_obj.name).upper()}"
        if project_obj
        else "BÁO CÁO XUNG ĐỘT THIẾT KẾ"
    )
    worksheet.set_row(3, 25)
    worksheet.merge_range(3, 0, 3, 10, title_text, fmt_title)

    # 4. Cột & Header bảng (row index 5 tương đương hàng 6 trong Excel)
    headers = [
        ("STT", 5),
        ("Mã Code", 14),
        ("Tên Xung Đột", 16),
        ("Dự Án / Phân Khu", 14),
        ("Bộ Môn", 9),
        ("Vị Trí (Trục / Tầng)", 13),
        ("Mô Tả Lỗi", 18),
        ("Phương Án Xử Lý", 18),
        ("Ý Kiến Phối Hợp", 16),
        ("Hình Ảnh Minh Họa", 16),
        ("Trạng Thái", 10),
    ]

    header_row = 5
    worksheet.set_row(header_row, 24)
    for col_idx, (text, width) in enumerate(headers):
        worksheet.write(header_row, col_idx, text, fmt_header)
        worksheet.set_column(col_idx, col_idx, width)

    status_map = {
        "NEW": "Mới phát hiện",
        "PENDING": "Đang xử lý",
        "DONE": "Đã hoàn thành",
    }

    current_row = 6  # Hàng 7 trong Excel
    stt = 1

    for item in queryset:
        images = list(item.images.all()) if hasattr(item, "images") else []
        total_images = len(images)
        row_span = max(total_images, 1)
        start_row = current_row
        end_row = current_row + row_span - 1

        proj_name = item.project.name if item.project else "-"
        zone_name = f"\n({item.zone.name})" if getattr(item, "zone", None) else ""
        axis_text = item.axis or "-"
        floor_name = (
            item.floor.name
            if getattr(item, "floor", None)
            else (getattr(item, "floor_name", None) or "-")
        )
        position_text = f"Trục: {axis_text}\nTầng: {floor_name}"
        category_text = (
            getattr(item, "get_category_display", lambda: item.category)()
            if hasattr(item, "get_category_display")
            else str(item.category)
        )
        status_text = status_map.get(item.status, item.status)

        # Đặt chiều cao dòng & kẻ border sẵn cho tất cả các ô trong nhóm
        row_height = 70 if total_images > 0 else 28
        for r in range(start_row, end_row + 1):
            worksheet.set_row(r, row_height)
            for c in range(11):
                fmt = fmt_cell_left if c in [2, 3, 6, 7, 8] else fmt_cell_center
                worksheet.write_blank(r, c, None, fmt)

        # Ghi dữ liệu (nếu row_span > 1 thì merge_range luôn)
        row_values = [
            (0, stt, fmt_cell_bold_center),
            (1, item.code, fmt_cell_bold_center),
            (2, item.name, fmt_cell_left),
            (3, f"{proj_name}{zone_name}", fmt_cell_left),
            (4, category_text, fmt_cell_center),
            (5, position_text, fmt_cell_center),
            (6, item.description or "-", fmt_cell_left),
            (7, item.solution or "-", fmt_cell_left),
            (8, item.comment or "-", fmt_cell_left),
            (10, status_text, fmt_cell_center),
        ]

        for col_idx, val, fmt in row_values:
            if row_span > 1:
                worksheet.merge_range(start_row, col_idx, end_row, col_idx, val, fmt)
            else:
                worksheet.write(start_row, col_idx, val, fmt)

        # Chèn ảnh thumbnail kèm hyperlink click trực tiếp vào ảnh
        if total_images > 0:
            for idx, img_obj in enumerate(images):
                img_row = start_row + idx
                img_field = getattr(img_obj, "image", None)
                img_io = get_image_bytes(img_field)
                img_url = get_absolute_image_url(img_field, request=request)

                if img_io:
                    try:
                        with PILImage.open(img_io) as pil_img:
                            pil_img.thumbnail((110, 85))
                            img_byte_arr = io.BytesIO()
                            pil_img.convert("RGB").save(
                                img_byte_arr, format="JPEG", quality=80
                            )
                            img_byte_arr.seek(0)

                        options = {
                            "image_data": img_byte_arr,
                            "x_offset": 4,
                            "y_offset": 4,
                            "object_position": 1,  # Di chuyển và đổi kích thước cùng ô
                        }
                        if img_url:
                            options["url"] = img_url
                            options["tip"] = "Click để xem ảnh gốc trên trình duyệt"

                        worksheet.insert_image(
                            img_row, 9, f"conflict_{item.id}_{idx}.jpg", options
                        )
                    except Exception:
                        worksheet.write(img_row, 9, "[Lỗi ảnh]", fmt_cell_center)
                else:
                    worksheet.write(img_row, 9, "[K.ảnh]", fmt_cell_center)
        else:
            worksheet.write(start_row, 9, "-", fmt_cell_center)

        current_row += row_span
        stt += 1

    workbook.close()
    output.seek(0)
    return output


class NumberedCanvas(canvas.Canvas):
    """Đánh số trang dạng: Trang X / Y ở góc dưới A4"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_number(self, page_count):
        self.setFont("Helvetica", 7)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawRightString(A4[1] - 20, 15, f"Trang {self._pageNumber} / {page_count}")


def generate_conflict_pdf(queryset, project_obj=None):
    output = io.BytesIO()

    doc = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        leftMargin=20,
        rightMargin=20,
        topMargin=20,
        bottomMargin=25,
    )

    font_name = "Helvetica"
    font_bold = "Helvetica-Bold"

    windows_arial = "C:\\Windows\\Fonts\\arial.ttf"
    windows_arial_bd = "C:\\Windows\\Fonts\\arialbd.ttf"
    if os.path.exists(windows_arial):
        pdfmetrics.registerFont(TTFont("ArialVN", windows_arial))
        font_name = "ArialVN"
        if os.path.exists(windows_arial_bd):
            pdfmetrics.registerFont(TTFont("ArialVN-Bold", windows_arial_bd))
            font_bold = "ArialVN-Bold"
        else:
            font_bold = "ArialVN"

    styles = getSampleStyleSheet()
    style_company = ParagraphStyle(
        "Company",
        fontName=font_bold,
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1E293B"),
    )
    style_dept = ParagraphStyle(
        "Dept",
        fontName=font_name,
        fontSize=7,
        leading=9,
        textColor=colors.HexColor("#64748B"),
    )
    style_title = ParagraphStyle(
        "Title",
        fontName=font_bold,
        fontSize=13,
        leading=16,
        alignment=1,
        textColor=colors.HexColor("#1E40AF"),
    )

    style_th = ParagraphStyle(
        "TH",
        fontName=font_bold,
        fontSize=7.5,
        leading=9,
        alignment=1,
        textColor=colors.white,
    )
    style_td = ParagraphStyle(
        "TD",
        fontName=font_name,
        fontSize=7,
        leading=8.5,
        textColor=colors.HexColor("#334155"),
    )
    style_td_bold = ParagraphStyle(
        "TDBold",
        fontName=font_bold,
        fontSize=7,
        leading=8.5,
        textColor=colors.HexColor("#1E293B"),
    )
    style_td_center = ParagraphStyle(
        "TDCenter",
        fontName=font_name,
        fontSize=7,
        leading=8.5,
        alignment=1,
        textColor=colors.HexColor("#334155"),
    )

    elements = []

    elements.append(
        Paragraph("CÔNG TY CỔ PHẦN TƯ VẤN VÀ XÂY DỰNG TECHBUILDING", style_company)
    )
    elements.append(Paragraph("", style_dept))
    elements.append(Spacer(1, 10))

    title_text = (
        f"BÁO CÁO XUNG ĐỘT THIẾT KẾ - DỰ ÁN: {str(project_obj.name).upper()}"
        if project_obj
        else "BÁO CÁO XUNG ĐỘT THIẾT KẾ"
    )
    elements.append(Paragraph(title_text, style_title))
    elements.append(Spacer(1, 12))

    col_widths = [22, 68, 80, 75, 45, 65, 105, 105, 95, 85, 56]

    table_data = [
        [
            Paragraph("STT", style_th),
            Paragraph("Mã Code", style_th),
            Paragraph("Tên Xung Đột", style_th),
            Paragraph("Dự Án / Phân Khu", style_th),
            Paragraph("Bộ Môn", style_th),
            Paragraph("Vị Trí (Trục/Tầng)", style_th),
            Paragraph("Mô Tả Lỗi", style_th),
            Paragraph("Phương Án Xử Lý", style_th),
            Paragraph("Ý Kiến Phối Hợp", style_th),
            Paragraph("Hình Ảnh", style_th),
            Paragraph("Trạng Thái", style_th),
        ]
    ]

    table_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E40AF")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]

    status_map = {"NEW": "Mới", "PENDING": "Đang xử lý", "DONE": "Hoàn thành"}
    row_idx = 1
    stt = 1

    for item in queryset:
        images = list(item.images.all()) if hasattr(item, "images") else []
        total_images = len(images)
        row_span = max(total_images, 1)
        start_row = row_idx
        end_row = row_idx + row_span - 1

        proj_name = item.project.name if item.project else "-"
        zone_name = (
            f"<br/><i>({item.zone.name})</i>" if getattr(item, "zone", None) else ""
        )
        proj_text = f"{proj_name}{zone_name}"

        axis_text = item.axis or "-"
        floor_name = (
            item.floor.name
            if getattr(item, "floor", None)
            else (getattr(item, "floor_name", None) or "-")
        )
        pos_text = f"Trục: {axis_text}<br/>Tầng: {floor_name}"

        cat_text = (
            getattr(item, "get_category_display", lambda: item.category)()
            if hasattr(item, "get_category_display")
            else str(item.category)
        )
        st_text = status_map.get(item.status, item.status)

        for i in range(row_span):
            img_cell = Paragraph("-", style_td_center)
            if total_images > i:
                img_io = get_image_bytes(getattr(images[i], "image", None))
                if img_io:
                    try:
                        img_cell = RLImage(img_io, width=75, height=52)
                    except Exception:
                        img_cell = Paragraph("[Lỗi ảnh]", style_td_center)
                else:
                    img_cell = Paragraph("[K.ảnh]", style_td_center)

            if i == 0:
                table_data.append(
                    [
                        Paragraph(str(stt), style_td_bold),
                        Paragraph(item.code, style_td_bold),
                        Paragraph(item.name, style_td),
                        Paragraph(proj_text, style_td),
                        Paragraph(cat_text, style_td_center),
                        Paragraph(pos_text, style_td),
                        Paragraph(item.description or "-", style_td),
                        Paragraph(item.solution or "-", style_td),
                        Paragraph(item.comment or "-", style_td),
                        img_cell,
                        Paragraph(st_text, style_td_center),
                    ]
                )
            else:
                table_data.append(
                    [
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        Paragraph("", style_td),
                        img_cell,
                        Paragraph("", style_td),
                    ]
                )

        if row_span > 1:
            for c in [0, 1, 2, 3, 4, 5, 6, 7, 8, 10]:
                table_styles.append(("SPAN", (c, start_row), (c, end_row)))

        row_idx += row_span
        stt += 1

    conflict_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    conflict_table.setStyle(TableStyle(table_styles))
    elements.append(conflict_table)

    doc.build(elements, canvasmaker=NumberedCanvas)
    output.seek(0)
    return output
