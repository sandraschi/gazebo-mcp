# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

_ct_datas, _ct_bins, _ct_hidden = collect_all('cachetools')
a = Analysis(
    ['run_server.py'], pathex=['src'],
    datas=[('src/gazebo_mcp', 'gazebo_mcp'), ('web_sota/backend', 'web_sota/backend')] + _ct_datas + copy_metadata('opentelemetry-api') + copy_metadata('fastmcp') + copy_metadata('mcp'),
    binaries=_ct_bins,
    hiddenimports=['uvicorn.logging','uvicorn.loops','uvicorn.loops.asyncio','uvicorn.protocols','uvicorn.protocols.http','uvicorn.protocols.http.httptools_impl','uvicorn.protocols.http.h11_impl','uvicorn.lifespan','uvicorn.lifespan.on','_strptime','_datetime','joserfc','joserfc.jwk','joserfc.jwt','h11','platformdirs'] + collect_submodules('key_value') + _ct_hidden,
    excludes=['tkinter','setuptools','pip','wheel','test','tests','unittest','_distutils_hack'],
    noarchive=True,
)
_keep_dist = ['fastmcp-', 'mcp-', 'gazebo-', 'prefab_ui-', 'opentelemetry', 'email_validator-']
_saved = [e for e in a.datas if isinstance(e, tuple) and any(k in str(e[0]) for k in _keep_dist) and '.dist-info' in str(e[0])]
for _list in [a.datas, a.binaries, a.zipfiles, a.scripts]:
    _list[:] = [e for e in _list if not (isinstance(e, tuple) and '.dist-info' in str(e[0]))]
a.datas.extend(_saved)
SKIP = ['torch','playwright','bitsandbytes','llvmlite','pyarrow','pymupdf','grpc','numba','Cython','google','azure','boto3','botocore','matplotlib','PIL','pandas','scipy','sklearn','onnxruntime']
a.binaries = [b for b in a.binaries if not any(s in b[0].lower() for s in SKIP)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.zipfiles, a.datas, name='gazebo-mcp-backend', debug=False, strip=False, upx=False, upx_exclude=[], runtime_tmpdir=None, console=False)
