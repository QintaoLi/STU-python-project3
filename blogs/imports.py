import base64
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as ZlibError

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from PIL import Image


@login_required
@require_POST
@never_cache
def unpack(request):
    """Read in memory only. The browser submits selected photos through GalleryForm."""
    upload = request.FILES.get("archive")
    if not upload or upload.size > 32 * 1024**2:
        return JsonResponse({"error": "请使用 32 MB 以内的 ZIP。"}, status=400)
    try:
        # 直接读取压缩包条目，不按上传者提供的路径写入磁盘。
        with ZipFile(upload) as archive:
            entries = [f for f in archive.infolist() if not f.is_dir()
                       and "__MACOSX" not in f.filename and not PurePosixPath(f.filename).name.startswith(".")]
            if any(f.compress_type not in (ZIP_DEFLATED, ZIP_STORED) for f in entries):
                raise ValueError("请使用标准 ZIP 储存或 Deflate 压缩。")
            # 以唯一的 Markdown 文件作为正文，避免多个文档共用同名图片产生歧义。
            docs = [f for f in entries if f.filename.lower().endswith((".md", ".markdown"))]
            if len(docs) != 1 or docs[0].file_size > 1500000 or len(entries) > 200:
                raise ValueError("压缩包需含一篇 1.5 MB 以内的 Markdown 文档。")
            text = archive.read(docs[0]).decode("utf-8-sig")
            images = []
            seen = set()
            total = 0
            for f in entries:
                name = PurePosixPath(f.filename).name
                if not name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
                    continue
                total += f.file_size
                # 前端按文件名匹配正文引用。拒绝包含重名图片的压缩包，并限制解压后的图片总量。
                if name in seen or len(images) >= 12 or f.file_size > 5*1024**2 or total > 32*1024**2:
                    raise ValueError("图片不能重名，最多 12 张，单张 5 MB，总计 32 MB。")
                seen.add(name)
                with archive.open(f) as stream, Image.open(stream) as img:
                    if img.format not in ("JPEG", "GIF", "PNG", "WEBP") or img.width*img.height > 20000000:
                        raise ValueError("请检查图片格式和分辨率。")
                    mime = Image.MIME[img.format]
                images.append({"name": name, "type": mime,
                               "data": base64.b64encode(archive.read(f)).decode("ascii")})
            return JsonResponse({"text": text, "title": PurePosixPath(docs[0].filename).stem,
                                 "images": images})
    except (BadZipFile, OSError, RuntimeError, ValueError, EOFError, Image.DecompressionBombError, ZlibError) as e:
        message = str(e) if type(e) is ValueError else "无法读取 ZIP，请检查图片、UTF-8 编码及压缩格式。"
        return JsonResponse({"error": message}, status=400)
