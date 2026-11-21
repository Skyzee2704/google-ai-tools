# -*- coding: utf-8 -*-
"""
one_common.py —— Persiapan environment bersama (semua script meng-import ini)

Tanggung jawab (berurutan):
  1. Cari adb, tentukan perangkat target (mendukung multi-instance: ditentukan lewat argumen atau environment variable SERIAL)
  2. Pastikan root (setelah restart emulator adbd bisa kehilangan root, di sini otomatis mencoba ulang adb root + reconnect)
  3. Pastikan frida-server berjalan di perangkat (kalau tidak ada, otomatis diunduh sesuai versi frida di komputer)
  4. Pastikan modul billing module_521.apk sudah ada
  5. Pastikan proses Play Store berjalan (★kunci★: kalau Play Store tidak ada, BillingClient
     setup/queryProductDetails tidak akan pernah callback —— pelajaran dari versi 11-18)

Hal yang sengaja TIDAK dilakukan (ramah VPN):
  —— Tidak memanggil ultra0.ensure_network(): tidak membersihkan proxy perangkat, tidak mematikan Clash/VPN
  —— Tidak force-stop Play Store (layanan billing disediakan olehnya, kalau dimatikan checkout tidak bisa dibuka)

Dependensi:
  —— ultra0_core.py (core mandiri, dibuat oleh extract_core.py dari ultra0.py asli)
  —— frida==16.x terpasang lewat pip di komputer (17.x merusak Java bridge di MuMu Android 12/x86_64)
"""
import os
import subprocess
import sys
import time

# Core mandiri (diekstrak dari ultra0.py asli, tanpa dependensi eksternal) —— untuk memperbarui cakupan ekstraksi, ubah extract_core.py
import ultra0_core as ultra0  # noqa: E402

VENDING = "com.android.vending"                       # Play Store
GOOGLE_ONE = "com.google.android.apps.subscriptions.red"


def setup(serial: str | None = None):
    """Persiapan environment sekali jalan. Contoh serial: '127.0.0.1:16384'; None=pilih otomatis perangkat pertama."""
    ultra0.ADB = ultra0.find_adb()
    ultra0.pick_device()
    # pick_device selalu memilih perangkat pertama di daftar; kalau multi-instance, override dengan argumen eksplisit atau environment variable SERIAL
    # (Catatan: tidak membaca sys.argv, pemanggil memprosesnya sendiri dengan argparse lalu meneruskannya)
    if serial is None:
        serial = os.environ.get("SERIAL")
    if serial:
        ultra0.SERIAL = serial
    print(f"TARGET_DEVICE = {ultra0.SERIAL}", flush=True)

    ensure_root_retry()
    ultra0.ensure_frida_server()
    ultra0.ensure_module_apk()
    # Catatan: ensure_vending() dipanggil sendiri oleh tiap script (bisa memicu restart pemulihan, keputusannya ada di pemanggil)
    return ultra0.SERIAL


def _adb(*args, timeout=15):
    """Panggilan adb mentah (tidak lewat ultra0.sh, untuk skenario khusus seperti root/koneksi putus)."""
    cmd = [ultra0.ADB, "-s", ultra0.SERIAL] + list(args)
    return subprocess.run(cmd, capture_output=True, timeout=timeout)


def _reconnect():
    """Setelah adb root / restart, adbd akan terputus, sambungkan ulang."""
    try:
        _adb("connect", ultra0.SERIAL, timeout=8)
    except Exception:
        pass


def ensure_root_retry():
    """Pastikan perangkat sudah di-root.

    ultra0.ensure_root() sering gagal setelah 'emulator baru saja di-restart': adb root membuat adbd restart,
    koneksi terputus sesaat, lalu perintah verifikasi berikutnya timeout. Di sini ditambah retry + reconnect.
    """
    for attempt in range(3):
        try:
            uid = ultra0.sh("shell", "id", timeout=10)
            if "uid=0" in uid:
                ultra0.ok(f"root sudah siap (percobaan ke-{attempt + 1})")
                return
        except Exception:
            pass
        # Coba adb root (adbd restart akan terputus sesaat, tunggu sebentar lalu sambungkan ulang)
        try:
            _adb("root", timeout=20)
        except Exception:
            pass
        time.sleep(3)
        _reconnect()
        time.sleep(2)
    # Terakhir jalankan logika lengkap ultra0 (termasuk fallback su dan keluar saat error)
    ultra0.ensure_root()


def ensure_vending():
    """Keep-alive Play Store (★syarat penentu apakah checkout bisa dibuka★).

    Layanan billing BillingClient tinggal di dalam proses Play Store; kalau tidak ada,
    onBillingSetupFinished tidak akan pernah callback, dan script akan macet di
    'Tidak menerima event launched'. —— Logika ini disalin dari ensure_vending() versi 11-18
    """
    if ultra0.sh("shell", f"pidof {VENDING}"):
        ultra0.ok("Proses Play Store berjalan")
        return True
    ultra0.warn("Play Store tidak berjalan, sedang dibuka…")
    try:
        ultra0.sh("shell", f"monkey -p {VENDING} -c android.intent.category.LAUNCHER 1", timeout=30)
    except Exception as e:
        ultra0.warn(f"Gagal membuka dengan monkey: {e}")
    for _ in range(20):
        time.sleep(1)
        if ultra0.sh("shell", f"pidof {VENDING}"):
            ultra0.ok("Play Store sudah dibuka")
            time.sleep(2)  # Beri waktu untuk binding layanan billing
            return True
    ultra0.warn("Play Store tidak bisa dibuka —— kalau berulang kali muncul 'failed to attach / start timeout', "
                "artinya Play Store hang, restart emulator untuk memulihkan: adb -s <serial> reboot")
    return False


def reboot_and_recover():
    """Pemulihan otomatis saat Play Store hang: restart perangkat → tunggu boot → buka Play Store.

    Ciri-ciri hang (logcat):
      Process com.android.vending failed to attach
      Killing ... start timeout
    """
    ultra0.warn("Me-restart emulator untuk memulihkan Play Store…")
    try:
        _adb("reboot", timeout=20)
    except Exception:
        pass
    # Tunggu perangkat kembali
    for _ in range(60):
        time.sleep(5)
        try:
            r = _adb("shell", "getprop sys.boot_completed", timeout=8)
            if r.stdout.decode(errors="ignore").strip() == "1":
                break
        except Exception:
            continue
    time.sleep(20)          # Tunggu layanan sistem aktif
    _reconnect()
    ensure_root_retry()
    ultra0.ensure_frida_server()
    ultra0.ensure_module_apk()
    time.sleep(5)
    return ensure_vending()
