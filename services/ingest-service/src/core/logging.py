"""Cấu hình Loguru tập trung. Mọi module chỉ import từ đây."""
import sys
from loguru import logger
from src.core.config import settings


def setup_logging() -> None:
    """Khởi tạo sink và format. Chỉ gọi một lần khi import."""
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.LOG_LEVEL,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - {message}",
        colorize=True,
    )


setup_logging()
