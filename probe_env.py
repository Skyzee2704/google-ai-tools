# -*- coding: utf-8 -*-
"""
probe_env.py —— Diagnosa environment: konektivitas frida + Java bridge + status Play Store

Kegunaan: kalau checkout tidak bisa dibuka / offer tidak ditemukan, pakai ini dulu untuk menemukan bagian mana yang rusak.

Cara pakai:
    py probe_env.py                       # otomatis pilih perangkat
    py probe_env.py 127.0.0.1:16384       # tentukan instance

Cara membaca hasil:
    Versi frida       harus 16.x (17.x merusak Java bridge di MuMu Android 12/x86_64)
    hasJava=false     Java bridge tidak tersedia → periksa kecocokan versi frida
    vmOk=true         injeksi dan Java.perform normal
    Proses vending    harus ada, kalau tidak BillingClient tidak akan pernah callback
"""
import argparse
import json

import one_common
ultra0 = one_common.ultra0  # Core mandiri (lihat ultra0_core.py)
PROBE_JS = r"""
rpc.exports.probe = function () {
  var out = { hasJava: (typeof Java !== 'undefined'), avail: null, version: null,
              vmOk: false, err: null };
  if (typeof Java !== 'undefined') {
    try {
      out.avail = Java.available;
      Java.perform(function () { out.vmOk = true; });
    } catch (e) { out.err = String(e); }
  }
  return out;
};
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("serial", nargs="?", help="Nomor seri perangkat")
    args = ap.parse_args()

    import frida
    print(f"Versi frida di komputer ini = {frida.__version__}"
          + ("   ✅ 16.x normal" if frida.__version__.startswith("16") else "   ❌ Bukan 16.x! Di MuMu perlu pip install frida==16.7.19")
          , flush=True)

    one_common.setup(serial=args.serial)

    vending = ultra0.sh("shell", "pidof com.android.vending")
    print(f"Proses Play Store = {vending or 'tidak ada'}"
          + ("   ❌ Tidak ada, BillingClient tidak akan callback (jalankan ensure_vending / restart emulator)" if not vending else "   ✅")
          , flush=True)

    pid = ultra0.launch_app()
    print("GOOGLE_ONE_PID =", pid, flush=True)
    if not pid:
        raise SystemExit("Google One tidak bisa dibuka")

    dev = frida.get_device(ultra0.SERIAL, timeout=10)
    sess = dev.attach(pid)
    sc = sess.create_script(PROBE_JS)
    sc.load()
    r = sc.exports_sync.probe()
    print("Probe Java bridge:", json.dumps(r, ensure_ascii=False), flush=True)
    if r.get("vmOk"):
        print("✅ Jalur injeksi normal, script buka/scan bisa dijalankan", flush=True)
    else:
        print("❌ Java bridge tidak tersedia —— kemungkinan besar masalah versi frida (ganti 17.x ke 16.x,"
              "dan hapus /data/local/tmp/frida-server di perangkat agar script mengunduh ulang versi yang cocok)", flush=True)


if __name__ == "__main__":
    main()
