import re
from hashlib import sha256
from html import escape

from django.core.cache import cache

import mistune
from django.utils.safestring import mark_safe
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound


class ArticleRenderer(mistune.HTMLRenderer):
    def __init__(self, post, pending=(), removed=()):
        super().__init__(escape=True)
        self.photos = {}
        if post.illustration:
            self.photos["attachment"] = post.illustration.url
        if post.pk:
            # 预览中尚未落盘的图片用空值标记，由浏览器补入本地预览地址。
            self.photos.update((photo.key, photo.file.url) for photo in post.photos.all())
        for key in removed:
            self.photos.pop(key, None)
        self.photos.update((key, None) for key in pending)
        self.placed = set()

    def image(self, text, url, title=None):
        if url in self.photos:
            self.placed.add(url)
            if self.photos[url] is None:
                return f'<img data-pending="{escape(url)}" alt="{escape(text)}">'
            url = self.photos[url]
        elif url.startswith("photo-") or url == "attachment":
            return ""
        elif not url.startswith(("https://", "http://")):
            return text
        return super().image(text, url, title)

    def inline_math(self, text):
        return f'<span class="math">{escape(text)}</span>'

    def block_math(self, text):
        return f'<div class="math">{escape(text)}</div>\n'

    def block_code(self, code, info=None):
        language = info.strip().split()[0] if info and info.strip() else "text"
        try:
            lexer = get_lexer_by_name(language, stripnl=False, ensurenl=False)
            content = highlight(code, lexer, HtmlFormatter(nowrap=True))
        except ClassNotFound:
            content = escape(code)
        diagram = '<button type="button" class="draw">查看图表</button>' if language == "mermaid" else ""
        return (f'<div class="snippet"><div>{escape(language)}{diagram}' 
                '<button type="button" class="copy">复制代码</button></div>'
                f'<pre><code>{content}</code></pre></div>\n')


# Preserve Markdown code and recognize multiline TeX exported by Feishu.
_TOKENS = re.compile(
    r"(?ms)^ {0,3}(?P<fence>\x60{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}(?P=fence)[ \t]*$|\Z)"
    r"|(?P<ticks>\x60+)[^\n]*?(?P=ticks)"
    r"|(?<!\\)(?P<sep>\${1,2})(?!\$)(?P<tex>(?:\\\$|[^$])+?)(?P=sep)(?!\$)"
)


# 先匹配代码块和行内代码，避免把代码示例中的美元符号解析成公式。
def normalize_math(text):
    def convert(match):
        tex = match["tex"]
        if not tex:
            return match[0]
        if match["sep"] == "$" and "\n" not in tex and r"\begin{align" not in tex:
            return match[0]
        if match["sep"] == "$" and r"\begin{" not in tex and not tex.startswith(r"\left"):
            return match[0]
        tex = re.sub(r"\\(begin|end)\{align\*?\}", r"\\\1{aligned}", tex)
        tex = re.sub(r"\\notag\b", "", tex)
        return "\n\n$$\n" + re.sub(r"\n\s*\n", "\n", tex.strip()) + "\n$$\n\n"
    return _TOKENS.sub(convert, text)


def render_post(post, pending=(), removed=(), *, cache_public=False):
    renderer = ArticleRenderer(post, pending, removed)
    key = None
    # 仅缓存公开且不含临时附件的内容，防止预览状态影响其他读者。
    if cache_public and post.public and not pending and not removed:
        content = repr((post.pk, post.text, renderer.photos)).encode()
        key = "body:v32:" + sha256(content).hexdigest()
        cached = cache.get(key)
        if cached is not None:
            return mark_safe(cached)
    markdown = mistune.create_markdown(renderer=renderer, hard_wrap=True,
                                       plugins=["table", "strikethrough", "math", "footnotes"])
    body = markdown(normalize_math(post.text))
    for photo in renderer.photos:
        # 仅在文末补充未被正文引用的图片，避免同一张图片在末尾重复出现。
        if photo not in renderer.placed:
            body += renderer.image("文章配图", photo)
    if key:
        cache.set(key, body, timeout=900)
    return mark_safe(body)
