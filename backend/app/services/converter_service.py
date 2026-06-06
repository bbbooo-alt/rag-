import os
import fitz  # PyMuPDF
from docx import Document as DocxDocument
from app.core.config import get_settings
from app.services.cleaner_service import CleanerService

settings = get_settings()

class ConverterService:
    @staticmethod
    def docx_to_markdown(docx_path: str, md_path: str) -> str:
        doc = DocxDocument(docx_path)
        lines = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                lines.append("")
                continue
            style = para.style.name.lower() if para.style else ""
            if "heading" in style or "标题" in style:
                level = 1
                for i in range(1, 10):
                    if f"heading {i}" in style or f"标题 {i}" in style:
                        level = i
                        break
                lines.append(f"{'#' * level} {text}")
            else:
                lines.append(text)
        md_content = "\n".join(lines)
        # 清理处理
        md_content = CleanerService.clean_markdown(md_content)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        return md_content

    @staticmethod
    def pdf_to_markdown(pdf_path: str, md_path: str) -> str:
        doc = fitz.open(pdf_path)
        lines = []
        for page in doc:
            text = page.get_text()
            lines.append(text)
        md_content = "\n\n".join(lines)
        # 清理处理
        md_content = CleanerService.clean_markdown(md_content)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        return md_content

    @staticmethod
    def md_to_markdown(md_path: str, target_path: str) -> str:
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()
        # 清理处理
        content = CleanerService.clean_markdown(content)
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(content)
        return content

    @staticmethod
    def convert(original_path: str, markdown_path: str, file_type: str) -> str:
        ext = os.path.splitext(original_path)[1].lower()
        if ext in (".docx",):
            return ConverterService.docx_to_markdown(original_path, markdown_path)
        elif ext in (".pdf",):
            return ConverterService.pdf_to_markdown(original_path, markdown_path)
        elif ext in (".md", ".markdown"):
            return ConverterService.md_to_markdown(original_path, markdown_path)
        else:
            raise ValueError(f"不支持的转换类型: {ext}")
