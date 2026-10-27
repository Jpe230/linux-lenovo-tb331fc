#!/usr/bin/env python3
"""Build the GPU/WLAN boot image using the last working image's parameters."""
import argparse
from pathlib import Path
import gzip
import hashlib
import json
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--reference', type=Path, required=True, help='Working Android boot image')
parser.add_argument('--kernel', type=Path, required=True, help='Built arm64 Image.gz')
parser.add_argument('--dtb', type=Path, required=True, help='Built HX83102 board DTB')
parser.add_argument('--firmware-overlay', type=Path, required=True)
parser.add_argument('--kernel-release', required=True, help='Release of modules in the reference ramdisk')
parser.add_argument('--output', type=Path, required=True)
args_in = parser.parse_args()
reference = args_in.reference.resolve()
output = args_in.output.resolve()
overlay = args_in.firmware_overlay.resolve()
output.parent.mkdir(parents=True, exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix='boot-build-', dir=output.parent))
if output.exists():
    raise SystemExit(f'Output already exists: {output}')

def unpack(path, directory):
    data = subprocess.check_output(['unpack_bootimg', '--boot_img', str(path),
        '--out', str(directory), '--format', 'mkbootimg', '-0'])
    return [s.decode() for s in data.rstrip(b'\0').split(b'\0')]

args = unpack(reference, stage / 'reference')
(stage / 'reference-args.json').write_text(json.dumps(args, indent=2) + '\n')
extra = stage / 'firmware.cpio.gz'
with extra.open('wb') as out:
    subprocess.run(['bash', '-o', 'pipefail', '-c',
        'find usr/lib/firmware -print0 | LC_ALL=C sort -z | '
        'cpio --null -o -H newc --owner=0:0 --quiet | gzip -n -9'],
        cwd=overlay, stdout=out, check=True)
# Linux explicitly permits concatenated gzip/newc archives. Keep the working
# initramfs unchanged and append only the firmware needed during early probes.
ramdisk = stage / 'ramdisk'
ramdisk.write_bytes((stage / 'reference/ramdisk').read_bytes() + extra.read_bytes())
payloads = {'--kernel': args_in.kernel.resolve(), '--dtb': args_in.dtb.resolve(),
    '--ramdisk': ramdisk}
for key, path in payloads.items():
    args[args.index(key) + 1] = str(path)
subprocess.run(['mkbootimg', *args, '--output', str(output)], check=True)
actual = unpack(output, stage / 'verify')
expected = dict(zip(args[::2], args[1::2]))
actual = dict(zip(actual[::2], actual[1::2]))
for key, value in expected.items():
    if key in payloads:
        assert Path(actual[key]).read_bytes() == Path(value).read_bytes(), key
    else:
        assert actual[key] == value, key

# Verify every appended firmware payload in the final ramdisk, across both archives.
archive = gzip.decompress(Path(actual['--ramdisk']).read_bytes())
pos = 0
files = {}
trailers = 0
while pos < len(archive):
    while pos < len(archive) and archive[pos] == 0:
        pos += 1
    if pos == len(archive):
        break
    assert archive[pos:pos + 6] == b'070701'
    size = int(archive[pos + 54:pos + 62], 16)
    namesize = int(archive[pos + 94:pos + 102], 16)
    name = archive[pos + 110:pos + 110 + namesize - 1].decode().removeprefix('./')
    start = (pos + 110 + namesize + 3) & ~3
    files[name] = archive[start:start + size]
    pos = (start + size + 3) & ~3
    trailers += name == 'TRAILER!!!'
assert trailers >= 2
for p in (overlay / 'usr/lib/firmware').rglob('*'):
    if p.is_file():
        assert files[str(p.relative_to(overlay))] == p.read_bytes()
release = args_in.kernel_release
assert any(f'lib/modules/{release}/' in name for name in files)
assert files.get('usr/lib/firmware/Himax_firmware.bin')
dts = subprocess.check_output(['dtc', '-q', '-I', 'dtb', '-O', 'dts', actual['--dtb']], text=True)
wifi = re.search(r'wifi@c800000\s*\{(.*?)\n\s*\};', dts, re.S).group(1)
assert 'firmware-name = "lenovo-tb128fu"' in wifi and 'status = "okay"' in wifi
assert 'touchscreen-inverted-x;' in dts and 'touchscreen-inverted-y;' in dts
assert output.stat().st_size < 96 * 1024 * 1024
sha = hashlib.sha256(output.read_bytes()).hexdigest()
Path(str(output) + '.sha256').write_text(sha + '  ' + output.name + '\n')
report = {'image': str(output), 'bytes': output.stat().st_size, 'sha256': sha,
    'kernel_release': release, 'reference': str(reference), 'cpio_archives': trailers,
    'verified': 'header fields, all payloads, initramfs firmware, module release, wifi directory and touch orientation',
    'hardware_tested': False}
(stage / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
Path(str(output) + '.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
