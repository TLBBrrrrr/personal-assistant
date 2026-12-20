"""诗词模块：内置诗词库 + 收藏存储 + 业务服务。"""
from .poems_data import POEMS
from .service import PoetryService
from .store import PoetryStore

__all__ = ["POEMS", "PoetryService", "PoetryStore"]
