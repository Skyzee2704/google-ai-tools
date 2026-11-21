# -*- coding: utf-8 -*-
"""
scan_all.py —— Memindai semua offer Google One SKU di akun saat ini (gratis+berbayar)

Cara pakai:
    py scan_all.py                          # otomatis pilih perangkat, scan 70 SKU kandidat bawaan
    py scan_all.py 127.0.0.1:16384          # tentukan instance
    py scan_all.py --sku a --sku b          # hanya scan SKU yang ditentukan

Output:
    1) Detail tier gratis (micros==0) + token
    2) Tiap SKU yang mengembalikan hasil: jumlah offer / jumlah gratis / harga berbayar

Penjelasan:
    BillingClient membatasi satu query sampai sekitar 20 SKU, script otomatis membagi menjadi batch 18 SKU.
    Hanya memeriksa, tidak membuka checkout, tanpa risiko.
"""
import argparse
import json
import threading
import time
from pathlib import Path

import one_common
ultra0 = one_common.ultra0  # Core mandiri (lihat ultra0_core.py)
# Pool SKU kandidat (tier storage / tahunan / tier AI / keluarga promo play / pengarah diskon)
CANDIDATES = [
    # Tier storage dasar
    "g1.30gb", "g1.100gb", "g1.200gb", "g1.helium", "g1.2tb", "g1.5tb", "g1.10tb",
    "g1.20tb", "g1.30tb",
    # Varian tahunan
    "g1.100gb.annual", "g1.200gb.annual", "g1.2tb.annual", "g1.5tb.annual",
    # Suffix trial gratis 1 bulan
    "g1.30gb.1month_eft", "g1.100gb.1month_eft", "g1.200gb.1month_eft",
    "g1.2tb.1month_eft", "g1.20tb.1month_eft", "g1.30tb.1month_eft",
    # Suffix trial gratis 12 bulan
    "g1.2tb.12months_eft", "g1.20tb.12months_eft", "g1.30tb.12months_eft",
    # Tier AI
    "g1.ai", "g1.ai.pro", "g1.ai.plus", "g1.ai.ultra",
    "g1.2tb.ai", "g1.2tb.ai.subs_variant", "g1.5tb.ai", "g1.20tb.ai", "g1.30tb.ai",
    "g1.5tb.ai.subs_variant", "g1.20tb.ai.subs_variant", "g1.30tb.ai.subs_variant",
    # Keluarga promo play (semua yang punya trial gratis ada di keluarga ini)
    "g1.play", "g1.play.ai", "g1.play.2tb", "g1.play.5tb", "g1.play.20tb", "g1.play.30tb",
    "g1.play.ai.pro", "g1.play.ai.plus", "g1.play.ai.ultra",
    "g1.play.helium", "g1.play.pro", "g1.play.plus",
    "g1.play.20tb.12month", "g1.play.ai.pro.12month", "g1.play.30tb.12month", "g1.play.5tb.12month",
    # Pengarah diskon (introprice)
    "g1.2tb.3months_ip_85p.acq", "g1.5tb.3months_ip_75p.acq",
    "g1.100gb.3months_ip_83p.acq", "g1.200gb.3months_ip_83p.acq",
    "g1.30gb.3months_ip_83p.acq", "g1.helium.3months_ip_83p.acq",
    # Item tambahan
    "g1.youtube_premium_individual_add_on", "g1.youtube_premium_family_add_on",
    "g1.home_premium", "g1.health_premium", "g1.play.home", "g1.play.health",
    # Varian lain
    "g1.ultra", "g1.ultra.20tb", "g1.ultra.30tb", "g1.pro", "g1.plus", "g1.premium",
]

CHUNK = 18  # Batas atas query per batch (limit Play sekitar 20)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("serial", nargs="?", help="Nomor seri perangkat")
    ap.add_argument("--sku", action="append", help="Hanya scan SKU tertentu (bisa berkali-kali)")
    args = ap.parse_args()

    skus = args.sku or CANDIDATES
    # Hapus duplikat sambil menjaga urutan
    seen, uniq = set(), []
    for c in skus:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    skus = uniq
    print(f"Total {len(skus)} SKU kandidat, scan {CHUNK} per batch", flush=True)

    one_common.setup(serial=args.serial)
    if not one_common.ensure_vending():
        one_common.reboot_and_recover()

    pid = ultra0.launch_app()
    print("GOOGLE_ONE_PID =", pid, flush=True)
    if not pid:
        raise SystemExit("Google One tidak bisa dibuka")

    import frida
    dev = frida.get_device(ultra0.SERIAL, timeout=10)
    sess = dev.attach(pid)

    all_offers = []

    def scan_chunk(part, idx):
        """Scan satu batch: bangun script list PRODUCTS=[...], terima event offer."""
        js = ultra0.build_js("5x", True)  # 5x=template produk tunggal + list_only, tidak mengubah/tidak menekan
        js = js.replace('var PRODUCTS=["g1.play.20tb"];', "var PRODUCTS=" + json.dumps(part) + ";", 1)
        got = []
        done = threading.Event()

        def on_msg(m, _d):
            p = m.get("payload") or {}
            ev = p.get("ev")
            if ev == "offer":
                got.append(p)
            elif ev in ("no_trial", "list_only", "query_err", "boot_err", "boot_fail"):
                done.set()

        sc = sess.create_script(js)
        sc.on("message", on_msg)
        sc.load()
        done.wait(timeout=12)
        time.sleep(0.3)
        try:
            sc.unload()
        except Exception:
            pass
        print(f"  Batch {idx}: cek {len(part)} → offer dikembalikan {len(got)}", flush=True)
        return got

    for i in range(0, len(skus), CHUNK):
        all_offers.extend(scan_chunk(skus[i:i + CHUNK], i // CHUNK + 1))
        time.sleep(0.5)

    # ---- Ringkasan ----
    def fmt(micros):
        try:
            m = int(micros)
            return "Gratis $0" if m == 0 else f"${m / 1e6:.2f}"
        except Exception:
            return str(micros)

    print("\n" + "=" * 70 + "\nTier gratis (micros == 0):\n" + "=" * 70, flush=True)
    dedup = {}
    for o in all_offers:
        if str(o.get("micros")) == "0":
            dedup[(o.get("product"), o.get("id"), o.get("token"))] = o
    if not dedup:
        print("  (Tidak ditemukan tier gratis $0 apa pun)", flush=True)
    for (prod, oid, tok), o in sorted(dedup.items(), key=lambda x: str(x[0][0])):
        print(f"  {prod:28s} offer={str(oid):20s} period={o.get('period')}", flush=True)
        print(f"      token={tok}", flush=True)

    print("\n" + "=" * 70 + "\nSemua produk yang mengembalikan hasil (termasuk tier harga normal):\n" + "=" * 70, flush=True)
    prods = {}
    for o in all_offers:
        prods.setdefault(o.get("product"), []).append(o)
    for p in sorted(prods.keys(), key=str):
        lst = prods[p]
        f = sum(1 for x in lst if str(x.get("micros")) == "0")
        prices = sorted({fmt(x.get("micros")) for x in lst if int(x.get("micros", -1)) > 0})
        print(f"  {p:30s} offer={len(lst)} gratis={f} berbayar={','.join(prices) if prices else '-'}", flush=True)

    out = Path(__file__).parent / "scan_result.json"
    out.write_text(json.dumps(all_offers, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[+] Detail sudah ditulis ke {out}", flush=True)


if __name__ == "__main__":
    main()
