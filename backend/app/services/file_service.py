import os
import shutil
import uuid
from pathlib import Path
from fastapi import UploadFile, HTTPException
from app.core.config import get_settings

settings = get_settings()

class FileService:
    @staticmethod
    def ensure_dirs():
        Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(settings.MARKDOWN_DIR).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def validate_file(filename: str, file_size: int):
        ext = Path(filename).suffix.lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"不支持的文件类型: {ext}，仅支持 {settings.ALLOWED_EXTENSIONS}")
        if file_size > settings.MAX_FILE_SIZE:
            raise HTTPException(400, f"文件大小超过限制: {settings.MAX_FILE_SIZE / 1024 / 1024}MB")
        return ext

    @staticmethod
    async def save_upload_file(upload_file: UploadFile) -> tuple[str, str, str, str, int, str]:
        """
        保存上传文件
        
        Returns:
            tuple: (original_name, stored_name, original_path, markdown_path, file_size, ext)
        """
        FileService.ensure_dirs()
        content = await upload_file.read()
        file_size = len(content)
        ext = FileService.validate_file(upload_file.filename or "unknown", file_size)
        
        stored_name = f"{uuid.uuid4().hex}{ext}"
        original_path = os.path.join(settings.UPLOAD_DIR, stored_name)
        
        with open(original_path, "wb") as f:
            f.write(content)
        
        markdown_name = f"{uuid.uuid4().hex}.md"
        markdown_path = os.path.join(settings.MARKDOWN_DIR, markdown_name)
        
        return upload_file.filename or "unknown", stored_name, original_path, markdown_path, file_size, ext

    @staticmethod
    def delete_files(original_path: str, markdown_path: str):
        for path in [original_path, markdown_path]:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass

    @staticmethod
    def rename_stored_file(old_path: str, new_stored_name: str) -> str:
        if not os.path.exists(old_path):
            return old_path
        ext = Path(old_path).suffix
        new_path = os.path.join(os.path.dirname(old_path), f"{new_stored_name}{ext}")
        os.rename(old_path, new_path)
        return new_path
