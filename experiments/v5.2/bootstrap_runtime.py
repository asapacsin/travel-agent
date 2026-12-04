"""Install the exact official Graphon source into this project's local environment."""
from io import BytesIO
from pathlib import Path
import hashlib
import json
import site
import ssl
import sys
import urllib.request
import zipfile
import truststore

COMMIT = '4fa22141774dff80e90e4dfa98ea3e6fbf0421bb'
ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT/'.runtime'/COMMIT


def main():
    if sys.version_info[:2] not in ((3,12),(3,13)):
        raise RuntimeError('Use Python 3.12 or 3.13')
    if sys.prefix == sys.base_prefix:
        raise RuntimeError('Run using the project .venv interpreter')
    metadata = RUNTIME/'source.json'
    if not metadata.exists():
        context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        url=f'https://codeload.github.com/langgenius/graphon/zip/{COMMIT}'
        with urllib.request.urlopen(url,context=context,timeout=60) as response:
            data=response.read(5_000_001)
        if len(data)>5_000_000:
            raise RuntimeError('Unexpectedly large runtime source archive')
        prefix=f'graphon-{COMMIT}/'
        with zipfile.ZipFile(BytesIO(data)) as archive:
            for member in archive.infolist():
                if member.is_dir() or not member.filename.startswith(prefix):
                    continue
                relative=member.filename[len(prefix):]
                if not (relative.startswith('src/graphon/') or relative in ('LICENSE','LICENSE.txt')):
                    continue
                target=(RUNTIME/relative).resolve()
                if not target.is_relative_to(RUNTIME.resolve()):
                    raise RuntimeError('Invalid source archive path')
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.read(member))
        metadata.write_text(json.dumps(dict(commit=COMMIT,url=url,archive_sha256=hashlib.sha256(data).hexdigest()),indent=2),encoding='utf-8')
    source=RUNTIME/'src'
    if not (source/'graphon/engine/__init__.py').exists():
        raise RuntimeError('Incomplete Graphon runtime extraction')
    locations=[Path(p) for p in site.getsitepackages() if Path(p).is_relative_to(Path(sys.prefix))]
    if not locations:
        raise RuntimeError('No project-local site-packages directory')
    (locations[-1]/'graphon_pinned_runtime.pth').write_text(str(source)+'\n',encoding='utf-8')
    print(f'Configured official Graphon source at commit {COMMIT}')


if __name__=='__main__':
    main()
