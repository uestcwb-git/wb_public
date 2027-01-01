#!/usr/bin/env python3
"""Install only declared dependencies into this skill, not global site-packages."""
import subprocess
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
if sys.version_info<(3,10):raise SystemExit('需要 Python 3.10 或更新版本。')
subprocess.run([sys.executable,'-m','pip','install','--target',str(root/'.deps'),'-r',str(root/'requirements.txt')],check=True)
print('依赖已安装，可以使用同一 Python 运行 scripts/run.py。')
