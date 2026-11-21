# -*- coding: utf-8 -*-
"""Mengekstrak bagian yang dibutuhkan paket ini dari ultra0.py asli, menghasilkan ultra0_core.py yang mandiri."""
import os
from pathlib import Path

# Lokasi script asli: default <direktori pengguna>/Downloads/google-ultra-main/ultra0.py,
# Bisa juga di-override dengan environment variable ULTRA0_SRC (agar path lokal tidak tertulis mati di repo).
SRC = Path(os.environ.get(
    "ULTRA0_SRC",
    Path.home() / "Downloads" / "google-ultra-main" / "ultra0.py",
))
DST = Path(__file__).resolve().parent / "ultra0_core.py"

lines = SRC.read_text(encoding="utf-8").splitlines(keepends=True)


def seg(a, b):
    """Ambil potongan interval tertutup berbasis 1"""
    return "".join(lines[a - 1:b])


HEADER = '''# -*- coding: utf-8 -*-
"""
ultra0_core.py —— runtime inti yang diekstrak dari google-ultra-main/ultra0.py (mandiri, tanpa dependensi eksternal)

Berisi: deteksi adb/pilih perangkat, root, manajemen frida-server (termasuk unduh otomatis), push modul billing,
Startup Google One, template injeksi BillingClient (FRIDA_JS), biner modul billing (MODULE_B64).
Dibuat oleh extract_core.py, jangan diubah manual; untuk mengubah logika, ubah cakupan ekstraksi di extract_core.py.
"""
import base64
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

'''

# Cari blok if __name__ di akhir dan potong (hanya simpan FRIDA_JS + MODULE_B64)
tail_start = next(i for i, l in enumerate(lines, 1) if l.startswith('if __name__'))
FRIDA_AND_MODULE = "".join(lines[759:tail_start - 1]).rstrip() + "\n"

parts = [
    HEADER,
    "# ---------- Konstanta (baris asli 52-74)----------\n",
    seg(53, 74),
    "\n# ---------- Global (baris asli 91-92)----------\n",
    seg(91, 92),
    "\n# ---------- Deteksi adb (baris asli 78-88)----------\n",
    seg(78, 88),
    "\n# ---------- Utilitas dasar: sh / print (baris asli 95-117)----------\n",
    seg(95, 117),
    "\n# ---------- Pemilihan perangkat / root / frida-server / modul billing (baris asli 120-218)----------\n",
    seg(120, 218),
    "\n# ---------- Startup Google One (baris asli 462-467)----------\n",
    seg(462, 467),
    "\n# ---------- Template injeksi BillingClient (baris asli 470-488)----------\n",
    seg(470, 488),
    "\n# ---------- Resource tertanam: FRIDA_JS + MODULE_B64 (baris asli 760 sampai akhir)----------\n",
    FRIDA_AND_MODULE,
]

DST.write_text("".join(parts), encoding="utf-8")
print("written:", DST, DST.stat().st_size, "bytes")
