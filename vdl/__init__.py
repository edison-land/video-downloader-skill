"""video-downloader-skill: multi-platform video/image downloader via TikHub."""
from .tikhub import TikHub, TikHubError
from .platforms import parse, detect_platform
from .downloader import download

__version__ = "1.0.0"
__all__ = ["TikHub", "TikHubError", "parse", "detect_platform", "download"]
