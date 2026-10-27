#!/usr/bin/env python3
"""Prepare TB128FU firmware without changing signed firmware payloads."""
import argparse
from pathlib import Path
import hashlib
import json
import re
import shutil
import struct
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--stock', type=Path, required=True,
                    help='Extracted NON-HLOS image/ directory (MDT and bNN files)')
parser.add_argument('--vendor', type=Path, required=True,
                    help='Factory vendor firmware directory containing a630_sqe.fw and a610_zap.*')
parser.add_argument('--ath10k-firmware', type=Path, required=True,
                    help='Linux-firmware WCN3990 hw1.0 firmware-5.bin, optionally .zst compressed')
parser.add_argument('--output', type=Path, required=True, help='New rootfs overlay directory')
args = parser.parse_args()
STOCK = args.stock.resolve()
VENDOR = args.vendor.resolve()
OVERLAY = args.output.resolve()
if OVERLAY.exists():
    parser.error('Output already exists; use a new directory')
FW = OVERLAY / 'usr/lib/firmware'
BOARD = FW / 'qcom/sm6225/LENOVO/TB128FU'
ATH = FW / 'ath10k/WCN3990/hw1.0/lenovo-tb128fu'
BOARD.mkdir(parents=True, exist_ok=True)
ATH.mkdir(parents=True, exist_ok=True)
report = {}

for name in ('modem', 'adsp', 'cdsp'):
    mdt = (STOCK / (name + '.mdt')).read_bytes()
    assert mdt[:6] == b'\x7fELF\x01\x01'
    phoff = struct.unpack_from('<I', mdt, 28)[0]
    phsize, count = struct.unpack_from('<HH', mdt, 42)
    assert phsize == 32 and phoff + count * phsize <= len(mdt)
    headers = [struct.unpack_from('<8I', mdt, phoff + i * phsize) for i in range(count)]
    header_blob = (STOCK / (name + '.b00')).read_bytes()
    hash_blob = (STOCK / (name + '.b01')).read_bytes()
    assert mdt == header_blob + hash_blob
    end = max(h[1] + h[4] for h in headers if h[4])
    assert end < 64 * 1024 * 1024
    packed = bytearray(end)
    spans = []
    checked = 0
    for i, (kind, offset, vaddr, paddr, filesz, memsz, flags, align) in enumerate(headers):
        if not filesz:
            continue
        data = (STOCK / f'{name}.b{i:02d}').read_bytes()
        assert len(data) == filesz, (name, i, filesz, len(data))
        assert all(offset + filesz <= lo or offset >= hi for lo, hi in spans)
        spans.append((offset, offset + filesz))
        if kind == 1:
            assert hashlib.sha384(data).digest() in hash_blob, (name, i, 'hash mismatch')
            checked += 1
        packed[offset:offset + filesz] = data
    assert packed[:len(header_blob)] == header_blob
    out = BOARD / (name + '.mbn')
    out.write_bytes(packed)
    # Re-read each program-header range to verify the final, monolithic image.
    for i, h in enumerate(headers):
        if h[4]:
            assert out.read_bytes()[h[1]:h[1] + h[4]] == (STOCK / f'{name}.b{i:02d}').read_bytes()
    report[name] = {'bytes': len(packed), 'verified_load_segment_hashes': checked,
                    'sha256': hashlib.sha256(packed).hexdigest()}

for p in STOCK.glob('*.jsn'):
    shutil.copyfile(p, BOARD / p.name)
shutil.copyfile(STOCK / 'wlanmdsp.mbn', BOARD / 'wlanmdsp.mbn')
# TFTP requests may also use the original board-data filenames.
for p in STOCK.glob('bdwlan*'):
    shutil.copyfile(p, BOARD / p.name)
for p in VENDOR.glob('a610_zap.*'):
    shutil.copyfile(p, BOARD / p.name)
shutil.copyfile(VENDOR / 'a630_sqe.fw', FW / 'qcom/a630_sqe.fw')
# This small ath10k file describes the non-BMI/WMI interface, not the Q6 image.
firmware5 = args.ath10k_firmware
fw5_data = (subprocess.check_output(['zstd', '-dc', str(firmware5)])
            if firmware5.suffix == '.zst' else firmware5.read_bytes())
(ATH / 'firmware-5.bin').write_bytes(fw5_data)
shutil.copyfile(VENDOR / 'Himax_firmware.bin', FW / 'Himax_firmware.bin')

# Keep the factory board-ID table in a device-specific ath10k directory.
# bdwlan.bin is ID ff; .bXX is an 8-bit board ID; .XXX is an extended ID.
# ath10k falls back to a name without chip-id, avoiding guessed chip IDs.
def ie(kind, data):
    return struct.pack('<II', kind, len(data)) + data + bytes((-len(data)) % 4)

magic = b'QCA-ATH10K-BOARD\0'
board2 = bytearray(magic + bytes((-len(magic)) % 4))
boards = {}
for p in sorted(STOCK.glob('bdwlan.*')):
    suffix = p.suffix[1:]
    if suffix == 'bin':
        board_id = 0xff
    elif re.fullmatch(r'b[0-9a-f]{2}', suffix):
        board_id = int(suffix[1:], 16)
    elif re.fullmatch(r'[0-9a-f]{3}', suffix):
        board_id = int(suffix, 16)
    else:
        continue
    assert board_id not in boards
    key = f'bus=snoc,qmi-board-id={board_id:x}'
    data = p.read_bytes()
    assert len(data) == 26328
    board2.extend(ie(0, ie(0, key.encode()) + ie(1, data)))
    boards[board_id] = (key, p.name, data)
(ATH / 'board-2.bin').write_bytes(board2)
# Independently walk the TLVs and verify the selected payloads byte for byte.
pos = (len(magic) + 3) & ~3
seen = {}
while pos < len(board2):
    kind, length = struct.unpack_from('<II', board2, pos)
    assert kind == 0
    inner = bytes(board2[pos + 8:pos + 8 + length]); pos += 8 + ((length + 3) & ~3)
    name_id, name_len = struct.unpack_from('<II', inner)
    assert name_id == 0
    key = inner[8:8 + name_len].decode()
    data_pos = 8 + ((name_len + 3) & ~3)
    data_id, data_len = struct.unpack_from('<II', inner, data_pos)
    assert data_id == 1 and data_len == 26328
    seen[key] = inner[data_pos + 8:data_pos + 8 + data_len]
assert len(seen) == len(boards)
for key, filename, data in boards.values():
    assert seen[key] == data
report['board_map'] = {key: filename for key, filename, data in boards.values()}
(OVERLAY / 'firmware-verification.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({k: v for k, v in report.items() if k != 'board_map'}, indent=2))
print(f'Verified {len(boards)} factory board-data entries')
