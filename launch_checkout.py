# -*- coding: utf-8 -*-
"""
launch_checkout.py —— Membuka checkout Play untuk SKU apa pun (hanya menampilkan, tidak otomatis berlangganan)

Cara pakai:
    py launch_checkout.py                      # otomatis pilih emulator pertama, SKU lihat launch_checkout.js
    py launch_checkout.py 127.0.0.1:16384      # tentukan instance emulator (wajib ditentukan kalau multi-instance!)
    py launch_checkout.py --sku g1.30tb        # ganti SKU sementara (tidak perlu ubah js)
    py launch_checkout.py --sku g1.30tb 127.0.0.1:16384

Alur:
    Persiapan environment (one_common.setup) → restart Google One → injeksi frida →
    Cek offer SKU → buka checkout → tunggu hasil

Penjelasan event:
    setup    code=0  layanan billing berhasil terhubung (tidak ada event ini = Play Store tidak berjalan)
    offer    tier yang ditemukan (micros adalah harga dalam satuan sepersejuta, 0=tier gratis)
    launched code=0  checkout sudah muncul (★bisa menghabiskan kuota trial, jangan dibuka berulang kali★)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import one_common
ultra0 = one_common.ultra0  # Core mandiri (lihat ultra0_core.py)
HERE = Path(__file__).parent


def main():
    ap = argparse.ArgumentParser(description="Membuka checkout Play untuk SKU Google One apa pun")
    ap.add_argument("serial", nargs="?", help="Nomor seri perangkat, mis. 127.0.0.1:16384 (ditentukan kalau multi-instance)")
    ap.add_argument("--sku", default=None, help="SKU target, mis. g1.30tb; kalau kosong, pakai nilai default di launch_checkout.js")
    args = ap.parse_args()

    serial = one_common.setup(serial=args.serial)

    # Otomatis restart untuk memulihkan kalau Play Store hang (opsional, default aktif; --no-reboot untuk menonaktifkan)
    if not one_common.ensure_vending():
        one_common.reboot_and_recover()

    import frida
    # Hanya restart Google One (state Activity yang bersih), jangan pernah menyentuh Play Store
    ultra0.sh("shell", f"am force-stop {one_common.GOOGLE_ONE}")
    time.sleep(2)
    pid = ultra0.launch_app()
    print("GOOGLE_ONE_PID =", pid, flush=True)
    if not pid:
        sys.exit("Google One tidak bisa dibuka (buka Google One sekali secara manual di emulator lalu coba lagi)")

    dev = frida.get_device(ultra0.SERIAL, timeout=10)   # Hubungkan persis berdasarkan serial, agar tidak salah pilih saat multi-instance
    sess = dev.attach(pid)

    js = (HERE / "launch_checkout.js").read_text(encoding="utf-8")
    if args.sku:  # --sku dari command line meng-override nilai default di js
        import re
        js = re.sub(r'var TARGET_PRODUCT = "[^"]+";', f'var TARGET_PRODUCT = "{args.sku}";', js, count=1)

    launched = {"p": None}

    def on_msg(m, _d):
        p = m.get("payload") or {}
        ev = p.get("ev")
        if ev in ("setup", "products", "offer", "launched", "no_offer", "no_activity",
                  "no_activity_ui", "launch_err", "act_err", "purchase_cb", "disc"):
            print("EVENT:", json.dumps(p, ensure_ascii=False), flush=True)
        if ev == "launched":
            launched["p"] = p

    sc = sess.create_script(js)
    sc.on("message", on_msg)
    sc.load()

    for _ in range(15):           # Tunggu maksimal 30 detik
        time.sleep(2)
        if launched["p"] is not None:
            break

    code = (launched["p"] or {}).get("code")
    if code == 0:
        print("\nRESULT: ✅ Checkout berhasil dibuka (launched code=0), silakan konfirmasi manual di emulator", flush=True)
    elif launched["p"] is not None:
        print(f"\nRESULT: ❌ Gagal membuka code={code} msg={(launched['p'] or {}).get('msg')}", flush=True)
    else:
        print("\nRESULT: ❌ Tidak menerima event launched"
              "\n  Periksa: ① Apakah Play Store berjalan ② Apakah hang (failed to attach → restart emulator)"
              "\n        ③ Apakah frida di komputer ini 16.x (17.x merusak Java bridge di MuMu)", flush=True)


if __name__ == "__main__":
    main()
