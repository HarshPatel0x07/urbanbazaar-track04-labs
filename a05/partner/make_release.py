"""Build the release file once and print its digest.   python make_release.py
Settings such as flags.toml stay outside it, so one build serves every setting.
"""
import hashlib
import zipfile
from pathlib import Path

from ub_partner.job import version

HERE = Path(__file__).resolve().parent
FILES = ["CHANGELOG.md", "pyproject.toml", "backfill.py", "compare.py", "gate.py", "publish.py", "rollback.py",
         "contracts/partner_file.json", "ub_partner/__init__.py", "ub_partner/job.py"]

target = HERE / "dist" / f"ub-partner-{version()}.zip"
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, "w") as z:
    for name in FILES:  # a fixed order and date, so the same files give the same bytes
        info = zipfile.ZipInfo(name, date_time=(2028, 12, 18, 0, 0, 0))
        info.create_system, info.external_attr = 3, 0o644 << 16
        z.writestr(info, (HERE / name).read_bytes().replace(b"\r\n", b"\n"))
print(f"dist/{target.name}  sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")
