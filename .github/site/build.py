from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote, urlunsplit
from html import escape
from collections import Counter
import base64
import posixpath
import argparse
import hashlib
import json
import subprocess
import re
import shutil
from PIL import Image, ImageOps
from functools import lru_cache
import mistune
from daily_macro import historical_notes
from macro_chart import render_chart, render_preview
from bs4 import BeautifulSoup

parser = argparse.ArgumentParser(description="Convert repository Markdown to the ehDonate static site.")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
source = Path(__file__).resolve().parents[2]
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)
revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
repo_url = 'https://github.com/kk9448/ehDonate'
pages = {
    'E站使用教程/README.md': ('eh-guide.html', 'E站使用教程'),
    'E站注册教程.md': ('register.html', 'E站注册教程'),
    'README.md': ('donation.html', 'EH 捐赠教程'),
    'Eh捐赠用户特别福利/README.md': ('donor-benefits.html', 'E 站捐赠用户特别福利'),
    'BN购买美股教程/README.md': ('us-stocks.html', '币安购买美股教程'),
    'App下载/README.md': ('app-downloads.html', 'EhViewer 和币安 App 下载'),
    'Eh代捐赠/README.md': ('proxy-donation.html', '代捐赠'),
    '币安活动教程.md': ('binance-promotion.html', '币安活动教程'),
    'App下载/安卓手机下载币安App教程.md': ('binance-android.html', '安卓手机下载币安 App'),
    'App下载/苹果手机下载币安App教程.md': ('binance-ios.html', '苹果手机下载币安 App'),
    'BN新手任务教程/README.md': ('binance-new-user.html', '币安开户奖励'),
    'BN新手任务教程/合约交易教程.md': ('futures-tutorial.html', '合约交易教程'),
    'BN新手任务教程/完成100美元的现货交易教程.md': ('spot-trading.html', '完成 100 美元的现货交易教程'),
    'BN新手任务教程/首次充值140RMB(20美元).md': ('first-deposit.html', '首次充值 20 美元教程'),
}
documents = sorted(p.relative_to(source).as_posix() for p in source.rglob("*.md")
                   if not any(part.startswith(".") for part in p.relative_to(source).parts))
pages = {doc: info for doc, info in pages.items() if doc in documents}
# Stable public filenames for documents originally published under hashed URLs.
public_names = {
    'E站使用教程/ban以及509解决方案.md': 'ban-509.html',
    'E站使用教程/eh推荐设置.md': 'settings.html',
    'E站使用教程/eh搜索规则.md': 'search.html',
    'E站使用教程/e站上传教程.md': 'upload.html',
    'E站使用教程/e站注册教程.md': 'signup.html',
    'E站使用教程/e站的3种货币GP, C, Hath.md': 'currencies.html',
    'E站使用教程/hath, credit, GP的互相转换.md': 'currency-conversion.html',
    'media/navigation/README.md': 'navigation-assets.html',
}
legacy_redirects = {}
for doc in documents:
    if doc not in pages:
        path = Path(doc)
        label = path.parent.name if path.name.lower() == "readme.md" else path.stem
        digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()[:16]
        old = f"document-{digest}.html"
        filename = public_names.get(doc, old)
        if filename != old:
            legacy_redirects[old] = filename
        pages[doc] = (filename, label)
if len({name for name, _ in pages.values()}) != len(pages):
    raise ValueError("Duplicate document filename")
if "README.md" not in pages:
    raise ValueError("README.md is required for the homepage.")

aliases = {
    'Eh捐赠用户特别福利.md': 'Eh捐赠用户特别福利/README.md',
    'Eh代捐赠.md': 'Eh代捐赠/README.md',
    'App下载/Ehv最新版本下载.md': 'App下载/README.md',
}
markdown = mistune.create_markdown(escape=False, plugins=['url', 'table', 'strikethrough', 'task_lists'])
style = (Path(__file__).parent / 'theme.css').read_text(encoding='utf-8')
# Keep the master artwork in the repo. The largest icon consumer is Apple Touch.
with Image.open(Path(__file__).with_name("favicon.png")) as icon:
    icon.thumbnail((192, 192), Image.Resampling.LANCZOS)
    icon.save(output / "favicon.png", optimize=True)
published = {v[0] for v in pages.values()}
guide_links = [
    ('signup.html', '注册教程', 'M13 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 20v-1a7 5 0 0 1 14 0v1M19 7v6m-3-3h6'),
    ('upload.html', '上传教程', 'M12 15V3 M6 9l6-6 6 6 M3 16v5h18v-5'),
    ('settings.html', '推荐设置', 'M3 7h4m4 0h10 M3 17h10m4 0h4 M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0'),
    ('donation.html', '捐赠教程', 'M4 3h16v18H4z M8 8h8 M8 12h8 M8 16h5'),
    ('donor-benefits.html', '捐赠用户福利', 'M3 8h18v4H3z M5 12v9h14v-9 M12 8v13 M12 8C2 8 6 -3 12 8C18 -3 22 8 12 8'),
    ('search.html', '搜索规则', 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6'),
    ('app-downloads.html', 'App下载', 'M12 3v12 M6 9l6 6 6-6 M3 16v5h18v-5'),
    ('proxy-donation.html', '代捐赠', 'M12 21 3 12C-2 5 7 -1 12 6C17 -1 26 5 21 12Z'),
]
guide_sections = {
    **{info[0]: 'eh-guide.html' for doc, info in pages.items() if doc.startswith('E站使用教程/')},
    'binance-android.html': 'app-downloads.html',
    'binance-ios.html': 'app-downloads.html',
    'binance-new-user.html': 'binance-promotion.html',
    'futures-tutorial.html': 'binance-promotion.html',
    'spot-trading.html': 'binance-promotion.html',
    'first-deposit.html': 'binance-promotion.html',
}

def document_target(path):
    candidate = aliases.get(path, path)
    if candidate in pages:
        return candidate
    return (candidate.rstrip('/') + '/README.md') if candidate.rstrip('/') + '/README.md' in pages else None

missing = []
assets = set()
# Keep legacy URLs available during the rollout. A changed source must never
# silently serve an obsolete WebP, even when the filename stays the same.
webp_map = json.loads(Path(__file__).with_name('webp.json').read_text(encoding='utf-8'))
for legacy, entry in webp_map.items():
    for name in (legacy, entry['file']):
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or not (source / path).resolve().is_relative_to(source):
            raise ValueError(f'Invalid image path: {name}')
        asset = Path('repo-media') / path
        (output / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / path, output / asset)
        assets.add(asset)

link_count = Counter()

# Use content-addressed variants under the existing managed media directory.
def web_variant(image, width, max_bytes=None):
    scaled = image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)
    buf = BytesIO()
    scaled.save(buf, "WEBP", quality=90, method=4)
    data = buf.getvalue()
    if max_bytes and len(data) >= max_bytes:
        return None
    path = Path("repo-media/optimized") / (hashlib.sha256(data).hexdigest()[:20] + ".webp")
    (output / path).parent.mkdir(parents=True, exist_ok=True)
    (output / path).write_bytes(data)
    assets.add(path)
    return "/" + path.as_posix()


@lru_cache(maxsize=None)
def image_layout(path):
    with Image.open(path) as original:
        width, height = original.size
        variants = []
        if width >= 1200 and path.stat().st_size > 90000 and not getattr(original, "is_animated", False):
            image = ImageOps.exif_transpose(original)
            width, height = image.size
            for size in (480, 840, 1280, 1680):
                if size >= width * 0.9:
                    break
                url = web_variant(image, size, path.stat().st_size)
                if url:
                    variants.append(f"{url} {size}w")
        return width, height, variants


def prepare_image(tag):
    url = unquote(urlsplit(tag["src"]).path)
    if not url.startswith("/repo-media/") or not url.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        return
    width, height, variants = image_layout(output / url[1:])
    # Reserve space even for percentage-width pictures, without overriding author CSS.
    tag["style"] = f"aspect-ratio:{width}/{height};" + tag.get("style", "")
    if variants and not tag.has_attr("srcset"):
        if not tag.has_attr("width"):
            tag["width"] = str(width)
        tag["srcset"] = ", ".join([*variants, f"{tag['src']} {width}w"])
        limit = min(820, int(tag["width"].removesuffix("px"))) if re.fullmatch(r"\d+(px)?", tag["width"]) else 820
        tag["sizes"] = f"auto, (max-width: {limit + 40}px) calc(100vw - 40px), {limit}px"


def localize(url, current, attr):
    parts = urlsplit(url)
    path = unquote(parts.path)
    # Repackage Vultr image links from the checkout, even when the host is offline.
    if parts.netloc.lower() in ('ehentai.club', 'sinner.ehentai.info') and path.startswith('/repo-media/'):
        candidate = path.removeprefix('/repo-media/')
        if Path(candidate).is_absolute() or '..' in Path(candidate).parts:
            raise ValueError(f'Invalid media path: {url}')
    elif parts.netloc.lower() == 'github.com':
        match = re.fullmatch(r'/kk9448/ehDonate(?:/(?:blob|tree|raw)/main(?:/(.*))?)?/?', path, re.I)
        if not match:
            return url, None
        candidate = (match.group(1) or 'README.md').rstrip('/')
    elif parts.netloc.lower() == 'raw.githubusercontent.com' and path.startswith('/kk9448/ehDonate/main/'):
        candidate = path.removeprefix('/kk9448/ehDonate/main/')
    elif parts.scheme or parts.netloc or not path:
        return url, None
    else:
        candidate = posixpath.normpath(posixpath.join(posixpath.dirname(current), path))
        if not document_target(candidate) and path in pages:
            candidate = path
    # GitHub uses compact previews. Build responsive site images from the masters.
    if attr == "src" and candidate.startswith("media/github/") and candidate.endswith(".webp"):
        original = candidate.removeprefix("media/github/").removesuffix(".webp")
        if (source / original).is_file():
            candidate = original
    target = document_target(candidate)
    if target and attr == 'href':
        link_count[current] += 1
        return urlunsplit(('', '', '/' + pages[target][0], parts.query, parts.fragment)), target
    p = source / candidate
    if p.is_file() and p.resolve().is_relative_to(source.resolve()) and p.suffix.lower() in {'.png','.jpeg','.jpg','.gif','.webp','.svg','.pdf'}:
        asset = Path('repo-media') / candidate
        dest = output / asset
        if asset not in assets:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)
            assets.add(asset)
        entry = webp_map.get(candidate) if attr == 'src' else None
        if entry and hashlib.sha256(p.read_bytes()).hexdigest() == entry['original_sha256']:
            webp = source / entry['file']
            if hashlib.sha256(webp.read_bytes()).hexdigest() == entry['webp_sha256']:
                asset = Path('repo-media') / entry['file']
        return urlunsplit(('', '', '/' + quote(asset.as_posix(), safe='/'), parts.query, parts.fragment)), None
    missing.append((current, attr, url, candidate))
    return url, None

def slug(label):
    return re.sub(r'[^\w\-\u4e00-\u9fff ]', '', label.lower()).replace(' ', '-').strip('-')

theme_init = '''<script>
const themeKey = 'ehDonate.theme';
const root = document.documentElement;
function restoreTheme() {
  try {
    root.dataset.theme = localStorage.getItem(themeKey) === 'dark' ? 'dark' : 'light';
  } catch { root.dataset.theme ||= 'light'; }
}
restoreTheme();
</script>'''

theme_button = '''<button class="theme-toggle" type="button" aria-label="切换到夜间模式">
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<g class="sun"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></g>
<path class="moon" d="M20.985 12.486A9 9 0 1 1 11.514 3.015a7 7 0 0 0 9.471 9.471Z"/>
</svg>
<span>夜间模式</span>
</button>'''

theme_events = '''const themeButton = document.querySelector('.theme-toggle');
function updateThemeButton() {
  const target = root.dataset.theme === 'light' ? '夜间模式' : '白天模式';
  themeButton.querySelector('span').textContent = target;
  themeButton.title = '切换到' + target;
  themeButton.setAttribute('aria-label', themeButton.title);
}
themeButton.addEventListener('click', () => {
  root.dataset.theme = root.dataset.theme === 'light' ? 'dark' : 'light';
  updateThemeButton();
  try { localStorage.setItem(themeKey, root.dataset.theme); } catch { /* Page-only mode. */ }
});
function syncTheme() {
  restoreTheme();
  updateThemeButton();
}
window.addEventListener('storage', event => {
  if (event.key === themeKey || event.key === null) syncTheme();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) syncTheme();
});
updateThemeButton();'''

# Use the homepage as the single source for the header and market destinations.
home = (Path(__file__).parent / 'home.html').read_text().replace('{{revision}}', revision)
for name, filename, size in [('panda', 'panda.png', 960), ('ehviewer', 'ehviewer.png', 192), ('binance', 'binance.jpg', 192), ('perks', 'perks-avatar.png', 192)]:
    with Image.open(source / 'media/navigation' / filename) as image:
        url = web_variant(image, size)
        home = home.replace('{{' + name + '}}', url)
        style = style.replace('{{' + name + '}}', url)
home = home.replace('href="/eh-guide.html">E站教程', 'href="/donate">E站教程')
site_header = re.search(r'<header><nav>.*?</nav></header>', home, re.S)[0]
site_header = site_header.replace('{{theme_button}}', theme_button)
site_tabs = re.search(r'<div class="market-links">.*?</div>', home)[0]
market_names = set(re.findall(r'href="/([^"]+\.html)"', site_tabs))
report_tabs = Path(__file__).with_name('report-tabs.html').read_text()
market_names.add('articles.html')  # Archive still uses the shared header.
market_names.update(re.findall(r'href="/([^"]+\.html)"', report_tabs))
shell_css = """
html:not(.embedded){container-type:inline-size;color-scheme:dark;background:#121a27}
html[data-theme=light]:not(.embedded){color-scheme:light;background:#f2f5fb}
html:not(.embedded) body{margin-top:0;padding-top:0;background:#121a27}
html[data-theme=light]:not(.embedded) body{background:#f2f5fb}
.embedded #site-shell{display:none}
#site-shell{width:100cqw;margin-inline:calc(50% - 50cqw);font:15px/1.65 system-ui,"PingFang SC",sans-serif;--blue:#72cdf7;--line:#334155;--head:#1b2738;--ink:#b4c3d7;--logo:#f8fafc}
[data-theme=light] #site-shell{--blue:#3857ae;--line:#dae1ee;--head:white;--ink:#51617a;--logo:#182336}
#site-shell :where(header,nav,a,button,img,svg,span,.market-links){all:revert;box-sizing:border-box}
#site-shell header{background:var(--head);border-bottom:1px solid var(--line)}
#site-shell nav{display:flex;align-items:center;gap:24px;height:74px;font-weight:600;color:var(--ink);width:min(94%,max(960px,90%),1340px);margin:auto}
#site-shell a{color:inherit;text-decoration:none;cursor:pointer}
#site-shell .brand{display:flex;white-space:nowrap;align-items:center;margin-right:auto;font-size:23px;letter-spacing:-1px;gap:10px;color:var(--logo)}
#site-shell img{width:34px;height:34px;border-radius:10px}
#site-shell nav a:hover{color:var(--blue)}
#site-shell .theme-toggle{display:flex;align-items:center;justify-content:center;gap:6px;flex:none;padding:0 12px;height:38px;border:1px solid var(--line);border-radius:10px;background:transparent;color:inherit;font:inherit;font-size:14px;cursor:pointer}
#site-shell .theme-toggle:hover{color:var(--blue);border-color:currentColor}
#site-shell svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#site-shell .moon,[data-theme=light] #site-shell .sun{display:none}
[data-theme=light] #site-shell .moon{display:block}
@media(max-width:750px){#site-shell .theme-toggle{width:38px;padding:0}#site-shell .theme-toggle span{display:none}}
@media(max-width:650px){#site-shell nav{height:62px;gap:14px;font-size:13px}#site-shell .brand{font-size:19px;gap:6px}#site-shell nav>a:last-of-type{display:none}}
@media(max-width:440px){#site-shell nav{gap:9px}}
@media(max-width:370px){#site-shell nav{gap:8px}#site-shell .brand{font-size:16px}}
"""

tab_css = re.search(r'<style id="primary-nav">(.*?)</style>', home, re.S)[1]
shell_css += tab_css.replace('nav', '#site-shell nav')

# The tutorial navigation is independent of the homepage service cards.
related_cards = [
    ('guide', '/donation.html', '#526b63', 'E站捐赠教程', '手机与电脑图文指引'),
    ('chat', 'https://t.me/carbon_research', '#117eba', 'Telegram 交流群', '加入群聊，交流答疑'),
    ('perks', '/donor-benefits.html', '#c46723', '捐赠用户福利', '查看专属权益'),
    ('stocks', '/us-stocks.html', '#ac7b06', '币安购买美股', '5 美元，轻松投资美股'),
    ('app', '/app-downloads.html', '#008478', 'EhViewer 下载', '查看版本与安装说明'),
    ('help', '/proxy-donation.html', '#c44f3c', '代捐赠', '了解代捐赠流程'),
]


@lru_cache(maxsize=None)
def related_icon(key):
    # Navigation images use 260×64 cards at 3x, with a 44px icon at (15, 10).
    with Image.open(source / 'media/navigation' / (key + '.png')) as card:
        if card.size != (780, 192):
            raise ValueError(f'Unexpected navigation card dimensions: {key}')
        icon = card.crop((45, 30, 177, 162)).resize((88, 88), Image.Resampling.LANCZOS)
        buf = BytesIO()
        icon.save(buf, 'WEBP', quality=86, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')


def inline_related_cards(body, filename):
    heading = body.find(id='相关页面链接')
    if not heading:
        if filename not in {'register.html', 'donation.html', 'donor-benefits.html', 'us-stocks.html',
                            'binance-promotion.html', 'app-downloads.html', 'proxy-donation.html'}:
            return
        heading = body.new_tag('h3', id='相关页面链接')
        heading.string = '相关页面链接'
        body.h1.insert_after(heading)
    old = heading.find_next_sibling()
    if old and old.name == 'p' and old.select_one('img[src*="media/navigation/guide."]'):
        old.decompose()
    grid = body.new_tag('div', attrs={'class': 'related-grid'})
    for key, url, color, title, subtitle in related_cards:
        link = body.new_tag('a', href=url, style='--accent:' + color, attrs={'class': 'related-card'})
        link.append(body.new_tag('img', src=related_icon(key), width='44', height='44', alt=''))
        text = body.new_tag('span')
        label = body.new_tag('strong')
        label.string = title
        text.extend([label, subtitle])
        link.append(text)
        grid.append(link)
    heading.insert_after(grid)


for current, (filename, label) in pages.items():
    body = BeautifulSoup(markdown((source / current).read_text(encoding="utf-8")), 'html.parser')
    first = body.find('h1')
    if first is None or not first.get_text(strip=True) or current == 'App下载/README.md':
        heading = body.new_tag('h1')
        heading.string = label
        if first is not None and not first.get_text(strip=True):
            first.replace_with(heading)
        else:
            body.insert(0, heading)
    if filename == 'us-stocks.html':
        widget = Path(__file__).with_name('stock-tools.html').read_text()
        body.append(BeautifulSoup(widget.split('<script>')[0], 'html.parser'))
    # Keep the website button selectable and styled by the theme.
    for image in body.select('a.telegram-dm > img[src="telegram-dm.svg"]'):
        image.replace_with(image['alt'])
    used = Counter()
    for heading in body.find_all(['h1', 'h2', 'h3', 'h4']):
        name = heading.get_text(' ', strip=True)
        root = slug(name) or 'section'
        used[root] += 1
        identifier = root if used[root] == 1 else f'{root}-{used[root]}'
        heading['id'] = identifier
    for tag in body.find_all(['a', 'img']):
        attr = 'href' if tag.name == 'a' else 'src'
        if not tag.get(attr):
            continue
        original = tag[attr]
        tag[attr], target = localize(original, current, attr)
        if tag.name == 'a' and target and tag.get_text(strip=True) == unquote(original):
            tag.string = pages[target][1]
        if tag.name == 'img':
            tag['loading'] = 'lazy'
            tag['decoding'] = 'async'
            prepare_image(tag)
            if not tag.get('alt'):
                label_path = unquote(urlsplit(original).path)
                if "media/github/" in label_path:
                    label_path = label_path.removesuffix(".webp")
                tag['alt'] = Path(label_path).stem
    inline_related_cards(body, filename)
    assert not body.find(['script','iframe','object','embed'])
    section = guide_sections.get(filename, filename)
    current_tab = 'page' if filename == 'donation.html' else 'true'
    primary_tabs = site_tabs.replace('href="/donate"', f'href="/donate" aria-current="{current_tab}"')
    links = []
    for outfile, title, icon in guide_links:
        if outfile in published:
            active = ' aria-current="page"' if filename == outfile else (
                ' aria-current="true"' if section == outfile else '')
            links.append(f'<a href="/{outfile}"{active}><svg aria-hidden="true" viewBox="0 0 24 24">'
                         f'<path d="{icon}"/></svg>{escape(title)}</a>')
    original_url = repo_url + '/blob/main/' + quote(current, safe='/')
    html = f'''<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="source-revision" content="{revision}">
<title>{escape(label)}｜ehDonate</title>
<link rel="icon" type="image/png" href="/favicon.png">
<link rel="apple-touch-icon" href="/favicon.png">
{theme_init}
<style>{style}
{shell_css}</style>
</head>
<body>
<div id="site-shell">{site_header.replace(site_tabs, primary_tabs)}
<div class="guide-row"><div class="guide-tabs" role="navigation" aria-label="E站捐赠">{''.join(links)}</div></div>
</div>
<main class="site-content">
<article class="readme" id="readme">{body}</article>
</main>
<footer class="site-footer"><div class="site-footer-inner"><a href="/">返回首页</a><a href="{original_url}" rel="noopener" target="_blank">GitHub 原文</a></div></footer>
<script>
{theme_events}
</script>
</body>
</html>
'''
    if filename in ('donation.html', 'donor-benefits.html'):
        if filename == 'donation.html':
            slug_name, image_name, card = 'donate', 'panda.png', 'summary_large_image'
            title = 'E站捐赠教程｜ehDonate'
            description = '从注册账户、获取捐赠地址到使用 BCH 转账和确认到账，跟着图文步骤获得铜星。'
        else:
            slug_name, image_name, card = 'benefits', 'perks-avatar.png', 'summary'
            title = 'E站捐赠用户特别福利｜ehDonate'
            description = '铜星、银星、金星和猫娘各有哪些福利？查看不同捐赠等级的金额与对应权益。'
        canonical = f'https://ehentai.club/{slug_name}'
        cover = f'https://ehentai.club/repo-media/{slug_name}.png'
        shutil.copyfile(source / 'media/navigation' / image_name, output / f'repo-media/{slug_name}.png')
        html = html.replace(f'<title>{escape(label)}｜ehDonate</title>', f'''<title>{title}</title>
<link rel="canonical" href="{canonical}">
<meta name="description" content="{description}">
<meta property="og:type" content="article">
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="{cover}">
<meta name="twitter:card" content="{card}">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{cover}">''')
    if filename == 'us-stocks.html':
        html = html.replace('</body>', '<script>' + widget.split('<script>')[1] + '</body>')
    html = html.replace('href="/donation.html', 'href="https://ehentai.club/donate')
    html = html.replace('href="/donor-benefits.html', 'href="https://ehentai.club/benefits')
    (output / filename).write_text(html, encoding="utf-8")
    print(f'{filename}: {link_count[current]} local document links')
for old, target in legacy_redirects.items():
    if old in published:
        raise ValueError(f"Duplicate redirect: {old}")
    published.add(old)
    (output / old).write_text(f"""<!doctype html>
<html lang="zh-Hans"><head><meta charset="utf-8">
<meta name="source-revision" content="{revision}">
<link rel="canonical" href="https://ehentai.club/{target}">
<script>location.replace("/{target}" + location.search + location.hash)</script>
<meta http-equiv="refresh" content="0;url=/{target}">
<title>页面已迁移</title></head><body><a href="/{target}">前往新地址</a></body></html>""", encoding="utf-8")

logo_dir = Path(__file__).with_name('logos')
shutil.copytree(logo_dir, output / 'repo-media/logos')
shutil.copytree(Path(__file__).with_name('portraits'), output / 'repo-media/portraits')
logo_html = Path(__file__).with_name('logos.html').read_text().replace(
    '{{logos}}', json.dumps(sorted(p.stem for p in logo_dir.glob('*.png'))))
# Keep the original content widths for calendars and reading pages.
monthly_path = Path(__file__).with_name('monthly-holdings.json')
monthly = json.loads(monthly_path.read_text())
shutil.copyfile(monthly_path, output / 'repo-media/monthly-holdings.json')


def inline_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def summary(card):
    # Render cards before the full searchable rows at the end of the document.
    if not card.get('now') or card['now']['end'] != monthly['end']:
        return {**card, 'now': None, 'prev': None}
    now, prev = card['now'], card['prev']
    rows = now['rows']
    top = {r[2] for r in rows[:5]}
    old = {r[2]: r[4] for r in prev['rows']}
    delta = [r[4] - old[r[2]] for r in rows if old.get(r[2])]
    changes = [sum(not old.get(r[2]) for r in rows), sum(d > 0 for d in delta),
               sum(d < 0 for d in delta), len(set(old) - {r[2] for r in rows})]
    return {**card, 'changes': changes,
            'now': {**now, 'rows': rows[:5], 'count': len(rows), 'total': sum(r[3] for r in rows)},
            'prev': {**prev, 'rows': [r for r in prev['rows'] if r[2] in top],
                     'total': sum(r[3] for r in prev['rows'])}}


def monthly_page(html, name):
    details = monthly['extra']
    if name == 'holdings.html':
        details = {c['fund']: [r[:3] for r in c['now']['rows']] for c in details
                   if c.get('now') and c['now']['end'] == monthly['end']}
    return (html.replace('{{month}}', monthly['month']).replace('{{end}}', monthly['end'])
            .replace('{{primary}}', inline_json(monthly['main']))
            .replace('{{summaries}}', inline_json([summary(c) for c in monthly['extra']]))
            .replace('{{details}}', inline_json(details)))


def with_navigation(name, html):
    if re.fullmatch(r'nasdaq-\d+\.html', name):
        # Chapter navigation follows the narrower reading column.
        return html.replace('</style>', 'body{max-width:720px;width:94%;padding-inline:0}</style>', 1)
    if name not in market_names:
        return html
    primary_tabs = site_tabs
    tabs = ''
    if name != 'articles.html':
        current = 'page' if name == 'earnings.html' else 'true'
        primary_tabs = site_tabs.replace('href="/earnings.html"', f'href="/earnings.html" aria-current="{current}"')
        tabs = report_tabs
        if name != 'flash.html':
            link = f'href="/{name}"'
            tabs = tabs.replace(link, link + ' aria-current="page"')
    if '{{report_tabs}}' in html:
        html = html.replace('{{report_tabs}}', tabs)
        tabs = ''
    if name in ('earnings.html', 'articles.html'):
        marker = '<main>'
    elif name in ('holdings.html', 'institutions.html'):
        html = monthly_page(html, name)
        html, count = re.subn(r'<nav>.*?</nav><div class="market-links">.*?</div>', '', html, count=1)
        assert count == 1
        marker = '<main>'
        html = html.replace(marker, marker + tabs, 1)
        tabs = ''
    elif name == 'flash.html':
        marker = '<header class="top">'
        html = html.replace('<a class="blue" href="/">返回首页 →</a>', '')
    elif name == 'calendar.html':
        marker = '<header>'
    else:
        marker = re.search(r'<nav[^>]*>.*?</nav>', html)[0]
    css = shell_css
    if name == 'nasdaq.html':
        css += 'html body{width:min(94%,max(960px,90%),1340px);max-width:none;padding-inline:0}'
    if name == 'flash.html':
        css += """
[data-theme=dark] body{color:#e5edf6;--line:#334155;--blue:#72cdf7}
[data-theme=dark] :is(section,article,.box,#tabs){background:#1b2738;color:#e5edf6;border-color:#334155}
[data-theme=dark] :is(.soft,small,time){color:#b4c3d7}
[data-theme=dark] #tabs .on{background:#3857ae}
"""
    elif name != 'calendar.html':
        css += """
[data-theme=light] body{color:#202838;--line:#dae1ee;--soft:#51617a;--blue:#3857ae}
[data-theme=light] body :is(article,aside,dialog,.row,.card,button,input,select,th,td:first-child,.hero,.rank.active,#tabs button.active){background:#fff;color:#202838;border-color:#dae1ee}
[data-theme=light] body :is(a,em,.hero strong,.hero b){color:#3857ae}
[data-theme=light] body :is(p,small,footer,.muted){color:#51617a}
[data-theme=light] body #tabs button.active{background:#edf2ff;border-color:#3857ae}
"""
    # Scope theme variables to avoid collisions with each page's own scripts.
    script = theme_init.removeprefix('<script>').removesuffix('</script>')
    shell = (f'<style>{css}</style><div id="site-shell">{site_header.replace(site_tabs, primary_tabs)}</div>'
             f'<script>(()=>{{if(!document.documentElement.classList.contains("embedded")){{\n{script}\n{theme_events}\n}}}})()</script>')
    if 'marketLogo' in html:
        shell += logo_html
    if marker not in html:
        raise ValueError(f'Missing navigation insertion point in {name}')
    return html.replace(marker, shell + tabs + ('' if marker.startswith('<nav') else marker), 1)

holdings = (Path(__file__).parent / "holdings.html").read_text().replace("{{revision}}", revision)
(output / "holdings.html").write_text(with_navigation("holdings.html", holdings), encoding="utf-8")
published.add("holdings.html")
# Include market and learning pages in every release. Live JSON stays on the server.
site_dir = Path(__file__).parent
earnings = json.loads((site_dir / 'earnings.json').read_text())
stories = json.loads((site_dir / 'stories.json').read_text())
template = (site_dir / 'analysis.html').read_text()
reviews = earnings['reviews']
cash_data = json.loads((site_dir / 'cash.json').read_text())
operations = json.loads((site_dir / 'operations.json').read_text())

def breakdown(code):
    data = cash_data[code]
    net, old_net, flow, old_flow, capex, old_capex = data['values']
    rows = [('净利润', net, old_net), ('经营现金流', flow, old_flow),
            ('资本支出', capex, old_capex), ('扣除支出后', flow-capex, old_flow-old_capex)]
    table = ''.join(f'<tr><th>{label}</th><td>{previous/100:,.2f}</td><td>{current/100:,.2f}</td>'
                    f'<td>{(current-previous)/100:+,.2f}</td></tr>' for label,current,previous in rows)
    note = '英伟达还包括无形资产采购。' if code=='NVDA' else ''
    parts = []
    for i, section in enumerate(operations[code]):
        if section[0]=='现金流':
            parts.append(f'''<figure id="cash"><h2>从利润到现金</h2><small>单季 · 亿美元</small>
<table><thead><tr><th>项目</th><th>上年同期</th><th>本季</th><th>增减额</th></tr></thead>
<tbody>{table}</tbody></table><figcaption>最后一行按经营现金流减去购建固定资产的现金支出计算，不扣除融资租赁本金，也不抵减补贴或资产出售收入。{note}与公司自定义的自由现金流可能不同。</figcaption></figure>''')
            section=section[1:]
        parts.append('<h2>'+escape(section[0])+'</h2>')
        parts.extend('<p>'+escape(text)+'</p>' for text in section[1:])
        if code=='MU' and i==1:
            parts.append('''<figure><h2>美光四大业务部门</h2><small>营收 · 亿美元 · 与上一财季比较</small>
<table><thead><tr><th>业务</th><th>上季</th><th>本季</th><th>增量</th></tr></thead><tbody>
<tr><th>云内存</th><td>162.83</td><td>209.09</td><td>+46.26</td></tr>
<tr><th>核心数据中心</th><td>180.02</td><td>208.92</td><td>+28.90</td></tr>
<tr><th>移动与客户端</th><td>131.14</td><td>134.85</td><td>+3.71</td></tr>
<tr><th>汽车与嵌入式</th><td>68.24</td><td>83.23</td><td>+14.99</td></tr>
</tbody></table><figcaption>仅列四大部门，其他收入未列入，合计与公司营收略有差异。</figcaption></figure>''')
    return '\n'.join(parts)


for code, date, sales, last, profit, prior, url in earnings['facts']:
    title, lead, question, first, second, watch, related = stories[code]
    margin, old = profit / sales, prior / last
    delta = (margin - old) * 100
    sources = reviews[code][3:]
    fields = dict(code=code, date=date, name=reviews[code][0], title=title, lead=lead,
                  question=question, first=first, second=second, watch=watch,
                  sales=f'{sales/100:,.2f}', profit=f'{profit/100:,.2f}',
                  growth=f'{sales/last-1:+.1%}', change=f'{profit/prior-1:+.1%}',
                  margin=f'{margin:.1%}', old=f'{old:.1%}', per=f'{margin*100:.1f}',
                  delta=('上升' if delta>0 else '下降')+f' {abs(delta):.1f} ',
                  method='第四财季按全年减去前三季累计值计算。' if code in ('AVGO','AAPL') else '',
                  url=url, next=related.lower(), other=reviews[related][0], related=stories[related][0])
    fields = {k: escape(v) for k,v in fields.items()}
    fields['extra'] = ''.join(f'<a href="{escape(link)}" target="_blank" rel="noopener">公司说明 ↗</a>' for link in sources)
    data = cash_data[code]
    fields.update(detail=breakdown(code), filed=data['filed'], form=data['form'],
                  filing=escape(data['filing']), minutes='5' if code=='MU' else '3')
    story = re.sub(r'{{(\w+)}}', lambda match: fields[match[1]], template)
    filename = f'earnings-{code.lower()}.html'
    (output / filename).write_text(with_navigation('earnings.html', story))
    published.add(filename)

macro_template = Path(__file__).with_name('macro.html').read_text()
for sheet in ('covers', 'rates', 'economy'):
    with Image.open(site_dir / f'market-{sheet}.png') as covers:
        home = home.replace('{{market_' + sheet + '}}', web_variant(covers, 1024))
macro_cards = []
daily_path = Path(__file__).with_name('daily-macro.json')
daily = json.loads(daily_path.read_text()) if daily_path.exists() else []
# Enrich the first two archived notes without changing their original observation dates.
by_slug = {item['slug']: item for item in daily}
for item in historical_notes():
    by_slug[item['slug']] = item
daily = sorted(by_slug.values(), key=lambda item: item['date'], reverse=True)
(output / 'repo-media/daily-macro.json').write_text(json.dumps(daily, ensure_ascii=False))
articles = list(daily)
articles.extend(json.loads(Path(__file__).with_name('macro.json').read_text()))
archive_links = []
for article in articles:
    sections = article.pop('sections')
    rows = article.pop('rows')
    headings, *records = article.pop('table', [['指标', '读数'], *rows])
    points = article.pop('trend_points', [])
    chart = render_chart(points)
    fields = {k: escape(v) for k, v in article.items()}
    fields['chart'] = chart
    fields.setdefault('caption', '主要数据')
    fields['headings'] = ''.join(f'<th scope="col">{escape(label)}</th>' for label in headings)
    fields['records'] = ''.join(
        f'<tr><th scope="row">{escape(label)}</th>' +
        ''.join(f'<td>{escape(value)}</td>' for value in values) + '</tr>'
        for label, *values in records)
    filename = fields['slug'] + '.html'
    if filename in published:
        raise ValueError(f'Duplicate page: {filename}')
    fields['rows'] = ''.join(f'<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>' for k, v in rows)
    fields['sections'] = ''.join(
        f'<h2>{escape(title)}</h2>' + ''.join(f'<p>{escape(text)}</p>' for text in paragraphs)
        for title, *paragraphs in sections)
    fields['theme_init'] = theme_init
    if 'observed' in fields:
        fields['stamp'] = f"数据截至 {fields['observed']}"
    else:
        fields['stamp'] = '数据发布于 2026 年 12 月 23 日'
        fields['attribution'] = '美国经济分析局 · 原始报告'
        fields['source'] = 'https://www.bea.gov/news/2026/' + (
            'gdp-third-estimate-industries-corporate-profits-state-gdp-and-state-personal-income-3rd'
            if fields['topic'] == 'GDP' else 'personal-income-and-outlays-november-2026')
    page_html = re.sub(r'{{(\w+)}}', lambda match: fields[match[1]], macro_template)
    (output / filename).write_text(page_html)
    published.add(filename)
    archive_links.append(f"""
<a class="entry" href="/{filename}"><small>{fields.get('date','2026-12-29')} · {fields['topic']}</small>
<strong>{fields['title']}</strong><span>{fields['summary']}</span></a>""")
    macro_cards.append(f"""
<a class="card feature" href="/{filename}">
{render_preview(article, points, records)}
<div><div class="tags"><span>{fields['topic']}</span><span>{fields['period']}</span></div>
<h3>{fields['title']}</h3><p>{fields['summary']}</p></div></a>""")
home = home.replace('{{macro_cards}}', ''.join(macro_cards[:3]))
archive = Path(__file__).with_name('articles.html').read_text()
archive = archive.replace('{{entries}}', ''.join(archive_links))
(output / 'articles.html').write_text(with_navigation('articles.html', archive))
published.add('articles.html')

for page in sorted((Path(__file__).parent / "market").glob("*.html")):
    if page.name in published or page.name in {"index.html", "course.html"}:
        raise ValueError(f"Duplicate page: {page.name}")
    html = page.read_text().replace("{{revision}}", revision)
    if page.name == 'earnings.html':
        for key, value in earnings.items():
            html = html.replace('{{'+key+'}}', json.dumps(value, ensure_ascii=False))
    (output / page.name).write_text(with_navigation(page.name, html), encoding="utf-8")
    published.add(page.name)
home = home.replace(site_tabs, site_tabs.replace('href="/"', 'href="/" aria-current="page"'))
home = (home.replace('{{theme_init}}', theme_init)
            .replace('{{theme_button}}', theme_button)
            .replace('{{theme_events}}', theme_events))
for link in re.findall(r'href="/([^"]+\.html)"', home):
    if link not in published:
        raise ValueError(f'Missing homepage link: {link}')
(output / 'index.html').write_text(home, encoding='utf-8')
print(f'{len(pages)+2} pages, {len(assets)} images/assets')
for issue in missing:
    print('MISSING', *issue)
if missing:
    raise SystemExit(1)

shutil.copyfile(Path(__file__).with_name('flash-zh.json'), output / 'repo-media/flash-zh.json')
manifest = {
    "revision": revision,
    "files": {p.relative_to(output).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(output.rglob("*")) if p.is_file()},
}
(output / "build.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
