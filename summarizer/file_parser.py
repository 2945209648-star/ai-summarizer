"""
文件解析器：从各种文档格式中提取文本
=====================================
支持格式：.txt / .docx / .pdf / .pptx
知识点：
  1. 多态 —— 根据文件扩展名调用不同的解析器
  2. 二进制文件处理 —— PDF/DOCX 不是纯文本，需要专门库
  3. 异常处理 —— 文件损坏、格式不支持等情况
"""
import os

# 允许的 MIME 类型和扩展名
ALLOWED_EXTENSIONS = {"txt", "pdf", "docx", "pptx"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


def get_extension(filename: str) -> str:
    """获取文件扩展名（小写，不含点）"""
    return os.path.splitext(filename)[1].lower().lstrip(".")


def allowed_file(filename: str) -> bool:
    """检查文件类型是否支持"""
    return get_extension(filename) in ALLOWED_EXTENSIONS


def parse_file(filepath: str, original_filename: str) -> dict:
    """
    解析上传的文件，提取文本内容

    参数:
        filepath:          临时文件路径
        original_filename: 原始文件名（用于判断格式）

    返回:
        {"text": "提取的文本...", "filename": "...", "error": None}
    """
    ext = get_extension(original_filename)

    try:
        if ext == "txt":
            text = _parse_txt(filepath)
        elif ext == "docx":
            text = _parse_docx(filepath)
        elif ext == "pdf":
            text = _parse_pdf(filepath)
        elif ext == "pptx":
            text = _parse_pptx(filepath)
        else:
            return {"text": "", "filename": original_filename,
                    "error": f"不支持的格式: .{ext}"}

        # 检查是否提取到有效内容
        if not text or len(text.strip()) < 10:
            return {"text": "", "filename": original_filename,
                    "error": "文件中未检测到可读文字内容"}

        return {"text": text, "filename": original_filename, "error": None}

    except Exception as e:
        return {"text": "", "filename": original_filename,
                "error": f"文件解析失败: {str(e)}"}


def _parse_txt(filepath: str) -> str:
    """解析纯文本文件，自动检测编码"""
    # 尝试多种常见编码
    encodings = ["utf-8", "gbk", "gb2312", "latin-1"]
    for enc in encodings:
        try:
            with open(filepath, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    # 最后兜底
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _parse_docx(filepath: str) -> str:
    """
    解析 Word .docx 文件
    .docx 本质上是一个 ZIP 压缩包，里面包含 XML
    python-docx 帮我们解析这些 XML，提取段落文字
    """
    from docx import Document

    doc = Document(filepath)
    paragraphs = []

    # 提取所有段落文本
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            paragraphs.append(text)

    # 也提取表格中的文字
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text = cell.text.strip()
                if text:
                    paragraphs.append(text)

    return "\n".join(paragraphs)


def _parse_pdf(filepath: str) -> str:
    """
    解析 PDF 文件
    PyPDF2 从 PDF 的文本层提取文字
    注意：扫描版 PDF（纯图片）无法提取文字
    """
    from PyPDF2 import PdfReader

    reader = PdfReader(filepath)
    pages_text = []

    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text and text.strip():
            pages_text.append(text.strip())

    return "\n\n".join(pages_text)


def _parse_pptx(filepath: str) -> str:
    """
    解析 PowerPoint .pptx 文件
    提取所有幻灯片中的文字（包括文本框、表格）
    """
    from pptx import Presentation

    prs = Presentation(filepath)
    all_text = []

    for slide_num, slide in enumerate(prs.slides, 1):
        slide_text = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    text = paragraph.text.strip()
                    if text:
                        slide_text.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        text = cell.text.strip()
                        if text:
                            slide_text.append(text)
        if slide_text:
            all_text.append(f"--- 第{slide_num}页 ---\n" + "\n".join(slide_text))

    return "\n\n".join(all_text)
