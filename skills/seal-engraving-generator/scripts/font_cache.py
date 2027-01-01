"""Fetch public font assets into a local cache; never send the user's seal text."""
from pathlib import Path
import hashlib
import os
import ssl
import subprocess
import sys
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
CACHE = Path(os.environ.get('SEAL_FONT_CACHE', str(ROOT / '.font-cache'))).expanduser()
MAX_BYTES = 32 * 1024 * 1024


class FontUnavailable(RuntimeError):
    pass


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def verified(path, expected):
    return path.is_file() and digest(path) == expected


def fetch(url, destination):
    """Use HTTPS certificate verification; try the OS curl trust store if needed."""
    errors=[]
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'SealEngravingGenerator/0.1.3'})
        start=time.monotonic();total=0
        with urllib.request.urlopen(request,timeout=20,context=ssl.create_default_context()) as response:
            with destination.open('wb') as f:
                while True:
                    block=response.read(128*1024)
                    if not block:break
                    total+=len(block)
                    if total>MAX_BYTES or time.monotonic()-start>90:raise RuntimeError('下载超过大小或时间限制')
                    f.write(block)
        return
    except Exception as e:
        errors.append(str(e))
    # curl remains certificate-verified; never use -k or an unverified context.
    try:
        r=subprocess.run(['curl','--fail','--location','--proto','=https','--proto-redir','=https',
                          '--connect-timeout','15','--max-time','90','--max-filesize',str(MAX_BYTES),
                          '--silent','--show-error','--output',str(destination),url],
                         capture_output=True,text=True,timeout=95)
        if r.returncode:raise RuntimeError(r.stderr.strip())
        if destination.stat().st_size>MAX_BYTES:raise RuntimeError('字体文件过大')
        return
    except Exception as e:
        errors.append(str(e))
    raise FontUnavailable('; '.join(errors))


def ensure_font(font, offline=False):
    bundled=ASSETS/font['file']
    if verified(bundled,font['sha256']):return bundled
    cached=CACHE/font['file']
    if verified(cached,font['sha256']):return cached
    if offline:raise FontUnavailable('离线模式下，该字体尚未缓存')
    if not font.get('download_url'):raise FontUnavailable('内置字体缺失或校验不符')
    CACHE.mkdir(parents=True,exist_ok=True)
    tmp=CACHE/(font['file']+'.'+uuid.uuid4().hex+'.part')
    print('正在下载字体：'+font['label']+'（仅首次使用，随后缓存）',file=sys.stderr,flush=True)
    try:
        fetch(font['download_url'],tmp)
        if not verified(tmp,font['sha256']):raise FontUnavailable('字体 SHA-256 校验不符；未使用该文件，请更新下载清单')
        os.replace(tmp,cached)
        return cached
    except (OSError,RuntimeError) as exc:
        raise FontUnavailable(str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)
