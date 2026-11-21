# -*- coding: utf-8 -*-
"""
query_sku.py —— Memeriksa semua offer dari beberapa SKU tertentu (gratis+berbayar, termasuk token)

Cara pakai:
    py query_sku.py g1.30tb g1.20tb                 # otomatis pilih perangkat
    py query_sku.py 127.0.0.1:16384 g1.30tb         # tentukan instance

Hanya memeriksa, tidak membuka checkout, tanpa risiko.
"""
import argparse
import json
import threading
import time

import one_common
ultra0 = one_common.ultra0  # Core mandiri (lihat ultra0_core.py)
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("serial", nargs="?", help="Nomor seri perangkat (opsional, taruh di argumen pertama)")
    ap.add_argument("skus", nargs="+", help="SKU yang mau diperiksa, mis. g1.30tb g1.20tb")
    args = ap.parse_args()

    # Argumen pertama yang tidak mirip SKU (tidak mengandung titik/tidak diawali g1) dianggap serial
    serial = None
    skus = list(args.skus)
    if args.serial and ("." not in args.serial):
        serial = args.serial
    elif args.serial:
        skus.insert(0, args.serial)

    one_common.setup(serial=serial)
    if not one_common.ensure_vending():
        one_common.reboot_and_recover()

    pid = ultra0.launch_app()
    print("GOOGLE_ONE_PID =", pid, flush=True)
    if not pid:
        raise SystemExit("Google One tidak bisa dibuka")

    import frida
    dev = frida.get_device(ultra0.SERIAL, timeout=10)
    sess = dev.attach(pid)

    js = ultra0.build_js("5x", True)
    js = js.replace('var PRODUCTS=["g1.play.20tb"];', "var PRODUCTS=" + json.dumps(skus) + ";", 1)

    offers = []
    done = threading.Event()

    def on_msg(m, _d):
        p = m.get("payload") or {}
        ev = p.get("ev")
        if ev == "offer":
            offers.append(p)
            micros = str(p.get("micros"))
            price = "Gratis $0" if micros == "0" else f"${int(micros) / 1e6:.2f}/periode"
            print(f"  [{p.get('product')}] offer={p.get('id')} period={p.get('period')} → {price}", flush=True)
            if micros == "0":
                print(f"        token={p.get('token')}", flush=True)
        elif ev in ("no_trial", "list_only", "query_err", "boot_err", "boot_fail", "pd"):
            if ev != "pd":
                done.set()

    sc = sess.create_script(js)
    sc.on("message", on_msg)
    sc.load()
    done.wait(timeout=25)
    time.sleep(1)

    print(f"\n=== {', '.join(skus)} ===", flush=True)
    if not offers:
        print("  (Tidak ada offer yang dikembalikan —— SKU tidak tersedia di region akun ini)", flush=True)


if __name__ == "__main__":
    main()
