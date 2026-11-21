# Google One Tools (Emulator MuMu + Frida)

> Terjemahan Bahasa Indonesia dari [hatsunemiku-ai/google-one-tools](https://github.com/hatsunemiku-ai/google-one-tools).

**`g1.30tb` sudah tidak tersedia di sebagian besar region, untuk sementara bisa coba Ultra 5X yang diskon 3 bulan**

Melalui injeksi Frida ke proses Google One di emulator, memanggil Play BillingClient:
**Memindai semua subscription offer yang tersedia untuk akun (gratis/berbayar)**, serta **membuka checkout Play untuk SKU apa pun** (hanya menampilkan, tidak otomatis berlangganan).

---

## Daftar File

| File | Kegunaan |
|---|---|
| `ultra0_core.py` | Core mandiri (adb/frida-server/modul billing/template injeksi, diekstrak dari ultra0.py asli) |
| `extract_core.py` | Generator: mengekstrak ulang ultra0_core.py dari ultra0.py asli (hanya untuk maintenance) |
| `one_common.py` | Persiapan environment bersama (pilih perangkat/root/frida-server/modul billing/keep-alive Play Store), dipakai semua script |
| `launch_checkout.py` + `launch_checkout.js` | **Membuka checkout untuk SKU apa pun** (script utama) |
| `scan_all.py` | Memindai semua offer dari 70 SKU kandidat (gratis+berbayar+token), tanpa risiko |
| `query_sku.py` | Hanya memeriksa beberapa SKU tertentu, tanpa risiko |
| `probe_env.py` | Diagnosa environment (versi frida / Java bridge / status Play Store), jalankan ini dulu kalau ada masalah |
| `scan_everything.py` + `scan_offers.js` | Memeriksa semua SKU di akun, mengeluarkan JSON mentah dengan pricing phase dan me-render daftar |
| `render_multi.py` | Menggabungkan JSON multi-region, menghasilkan `Daftar-SKU.md` |
| `scan_result_*.json` | Data mentah scan per region (sudah disanitasi: serial dimask, token dikosongkan) |
| `Daftar-SKU.md` | Perbandingan harga multi-region + daftar perbandingan harga RMB |

> Seluruh folder ini **mandiri, tanpa dependensi eksternal**: salin `google-ai-tools` ke mesin mana pun (yang sudah terpasang
> Python 3.9+ dan frida 16.x) dan langsung bisa dijalankan, tidak perlu script dari repo aslinya.

## Persyaratan Lingkungan (tidak boleh ada yang kurang)

1. **Frida di komputer harus 16.x** (disarankan 16.7.19):
   ```powershell
   py -m pip install frida==16.7.19
   ```
   > ⚠️ frida 17.x merusak Java bridge di MuMu (Android 12 / x86_64) (`Java is not defined`),
   > semua fungsi gagal secara diam-diam. frida-server di perangkat juga harus versi yang sama (script akan otomatis mengunduh versi yang cocok).
2. **Core mandiri**: semua dependensi pada `ultra0.py` asli sudah diekstrak ke `ultra0_core.py`,
   folder ini bisa disalin utuh ke tempat lain; untuk memperbarui cakupan ekstraksi, ubah `extract_core.py` lalu jalankan ulang `py extract_core.py`.
3. Emulator sudah di-root, sudah login akun Google, sudah terpasang Google One dan Play Store.
4. Gunakan `py` bukan `python` (perintah `python` di mesin ini adalah placeholder Microsoft Store, tidak bisa dijalankan).

## Wajib: VPN + Akun Amerika

- Tool ini **wajib** dipakai dengan VPN aktif di dalam emulator, dan akun Google yang dipakai harus akun **Amerika (region US)**. Tanpa VPN + akun Amerika, offer trial bisa tidak muncul atau checkout bisa gagal.
- Contoh VPN yang cocok: **Windscribe** — versi gratisnya bisa memilih lokasi server; set ke Amerika Serikat (AS).
- Akun Google harus berasal dari salah satu **region eligible** di bawah. Kalau akunmu bukan dari region itu, buat akun Google baru sambil terhubung ke VPN yang diset ke salah satu region eligible tersebut (contoh: Windscribe diset ke AS).

### Region eligible (berdasarkan hasil scan 2026-11-21)

> **Rekomendasi: Amerika Serikat (US)** — region yang direkomendasikan. AI Pro 5 TB gratis 12 bulan tersedia; trial AI Plus 2 TB + storage tersedia; YouTube Premium gratis 1 bulan (hanya US). AI Plus 400 GB gratis 1 tahun *tidak* muncul di US.

Region eligible lainnya (semuanya juga punya AI Pro 5 TB gratis 12 bulan):
- **Inggris (GB)** — AI Pro gratis 12 bulan; AI Plus 400 GB gratis 1 tahun; semua trial storage + 2 TB.
- **Hong Kong (HK)** — AI Pro gratis 12 bulan; AI Plus 400 GB gratis 1 tahun; trial 100/200 GB + 2 TB. Trial 30 GB 1 bulan tidak muncul di HK.
- **Turki (TR)** — AI Pro gratis 12 bulan; AI Plus 400 GB gratis 1 tahun; semua trial.
- **India (IN)** — AI Pro gratis 12 bulan; AI Plus 400 GB gratis 1 tahun; semua trial.

> ⚠️ Daftar ini dari data scan 2026-11-21 dan hanya menunjukkan offer apa yang dikembalikan Play Billing untuk akun/perangkat yang di-scan. Data ini **tidak menjamin** akun baru di region itu pasti eligible — riwayat akun, metode pembayaran, dan trial sebelumnya berpengaruh. Eligibility akunmu wajib diverifikasi dengan menjalankan `scan_all.py`. Detail lengkap per region ada di `Daftar-SKU.md`.

## Cara Cepat Memulai

```powershell
cd C:\path\to\google-ai-tools

# 0. Cek environment (jalankan ini dulu untuk pertama kali)
py probe_env.py

# 1. Scan semua offer di akun saat ini (gratis+berbayar, tidak memesan)
py scan_all.py                       # otomatis pilih emulator pertama
py scan_all.py 127.0.0.1:16384       # tentukan instance kalau multi-instance

# 2. Hanya cek beberapa SKU tertentu
py query_sku.py g1.30tb g1.20tb

# 3. Buka checkout (muncul lalu konfirmasi manual, script tidak menekan Berlangganan)
py launch_checkout.py --sku g1.20tb                    # otomatis pilih perangkat
py launch_checkout.py --sku g1.30tb 127.0.0.1:16384    # tentukan instance
```

## Tabel Perbandingan SKU

| Tier | SKU | Keterangan |
|---|---|---|
| 30 GB / 100GB / 200GB | `g1.30gb` / `g1.100gb` / `g1.200gb` | Storage dasar |
| 2TB / 5TB / 10TB / 20TB / 30TB | `g1.2tb` / `g1.5tb` / `g1.10tb` / `g1.20tb` / `g1.30tb` | Storage dasar |
| Versi tahunan | SKU di atas + `.annual` (mis. `g1.2tb.annual`) | Sebagian tier tidak ada versi tahunan |
| AI Plus (400GB) | `g1.play.helium` | Sering ada trial gratis 12/6/3/1 bulan |
| AI Pro (5TB) | `g1.2tb.ai.subs_variant` | Sering ada trial gratis 12+6+6+6 bulan |
| Ultra 20TB | `g1.play.20tb` | Trial tergantung kelayakan akun |
| Ultra AI Pro (30TB) | `g1.play.ai.pro` / `g1.30tb` | Sebagian besar akun tidak ada trial |
| Diskon 3 bulan pertama 2TB | `g1.2tb.3months_ip_85p.acq` | introprice, bukan gratis |

> Trial gratis umumnya hanya ada di SKU **berawalan `play`** atau **`subs_variant`**;
> SKU dengan akhiran `.eft` adalah SKU khusus trial. Patokannya adalah hasil aktual dari `scan_all.py`.

## Multi-instance Emulator

- `pick_device` secara default memilih perangkat pertama di daftar adb. **Kalau multi-instance, wajib ditentukan**: argumen posisi atau environment variable `SERIAL`:
  ```powershell
  py launch_checkout.py --sku g1.20tb 127.0.0.1:16384
  $env:SERIAL="127.0.0.1:16384"; py scan_all.py
  ```
  (`16384` hanyalah port ADB default MuMu 12; port aktual tiap instance multi-instance mengikuti `adb devices`.)
- Koneksi frida dicocokkan persis berdasarkan serial, tidak akan tertukar antar-instance.

## VPN Coexistence (paket ini sengaja mendukungnya)

- **Tidak memanggil** `ultra0.ensure_network()`: tidak membersihkan proxy perangkat, tidak mematikan Clash/v2rayNG.
- Injeksi berjalan lewat kanal adb (127.0.0.1:xxxxx), tidak saling mengganggu dengan VPN di dalam emulator.
- Sebaiknya VPN memakai **mode per-aplikasi**, kecualikan tiga paket ini agar checkout terhubung langsung:
  `com.android.vending`, `com.google.android.gms`, `com.google.android.apps.subscriptions.red`
  (atau pada mode TUN ubah DNS dari fake-ip ke redir-host, kalau tidak checkout Play bisa gagal terhubung.)

## Troubleshooting (diurutkan berdasarkan frekuensi)

| Gejala | Penyebab | Solusi |
|---|---|---|
| Checkout tidak muncul, Play Store seperti "mati"; logcat menunjukkan `InAppBillingService ... crashed service` / `Monetization gRPC call timeout` / `:recovery_mode failed to attach` | **VPN (mis. Surfshark) membajak jaringan Play**, layanan billing crash lalu restart | ① Surfshark → Pengaturan → Pengaturan VPN → Split tunneling per-aplikasi → kecualikan `Google Play Store`, `Google Play Services`, `Google One`; ② atau putuskan VPN sebelum menjalankan checkout |
| Tidak menerima event `launched` | Play Store tidak berjalan (script akan otomatis menjalankannya, tapi kadang gagal) | Jalankan `py probe_env.py` untuk melihat status vending |
| Play Store berulang kali `failed to attach` / `start timeout` | Play Store hang (sering terjadi setelah checkout dibuka berkali-kali) | **Restart emulator**: `adb -s <serial> reboot`, 10 detik untuk boot tidak rugi |
| Play Store crash saat checkout muncul (ScionFrontendAp SIGABRT) | Bug Play Store versi lama pada image MuMu | Perbarui Play Store di emulator, atau hapus datanya |
| Java bridge `hasJava:false` | frida di komputer atau perangkat adalah 17.x | `py -m pip install frida==16.7.19`, hapus `/data/local/tmp/frida-server` di perangkat lalu jalankan ulang |
| Setelah restart emulator, script melaporkan "tidak ada root" | adb root membuat adbd terputus sesaat | `ensure_root_retry` di paket ini sudah otomatis mencoba ulang; script lama perlu `adb -s <serial> root` manual |
| Hasil query offer kosong | frida rusak (Java bridge mati) atau SKU tidak tersedia di region akun | Jalankan `probe_env.py` dulu; lalu periksa apakah SKU tersedia di region tersebut |

## Perhatian Penting

- `launchBillingFlow` mengembalikan code=0 **berarti bisa menghabiskan kuota trial akun itu**, meskipun kamu akhirnya tidak menekan Berlangganan — jangan berulang kali membuka tier gratis untuk akun yang sama.
- Checkout muncul tanpa menekan Berlangganan tidak akan dikenakan biaya; kalau menekan Berlangganan, biaya akan dipotong sesuai harga yang ditampilkan.
- Trial gratis akan otomatis diperpanjang berbayar setelah berakhir, ingat untuk membatalkan sebelumnya.
