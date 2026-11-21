# -*- coding: utf-8 -*-
"""
scan_everything.py —— Memeriksa semua Google One SKU di akun, menghasilkan dokumen daftar dengan penjelasan

① Temukan: grep literal SKU dari direktori data perangkat (root)
② Kombinasikan: kapasitas × suffix + keluarga play/ai
③ Verifikasi: scan_offers.js memeriksa offer dan pricing phase lengkap tiap SKU (termasuk mata uang/jumlah periode/tag)
④ Render: Daftar-SKU.md (menjelaskan tiap trial/harga spesial itu apa, berapa lama, dan berapa setelahnya)

Cara pakai:
  py scan_everything.py 127.0.0.1:16384
  py scan_everything.py --render-only
"""
import argparse
import json
import re
import subprocess
import threading
import time
from pathlib import Path

import one_common

ultra0 = one_common.ultra0

HERE = Path(__file__).parent


def mask_serial(s):
    """Samarkan nomor seri perangkat (untuk menulis JSON / me-render dokumen): 127.0.0.1:16384 → 127.0.0.1:****."""
    s = str(s or "")
    if not s:
        return ""
    if ":" in s:                      # adb over TCP: pertahankan host, sembunyikan port
        return s.rpartition(":")[0] + ":****"
    return (s[:4] + "****") if len(s) > 4 else "****"


def json_path_for(tag):
    return HERE / (f"scan_result_{tag}.json" if tag else "scan_result_all.json")


JSON_PATH = HERE / "scan_result_all.json"
DOC_PATH = HERE / "Daftar-SKU.md"
CHUNK = 18

SIZES = ["30gb", "100gb", "200gb", "2tb", "5tb", "10tb", "20tb", "30tb", "helium"]
SUFFIXES = ["", ".annual", ".v2", ".ai", ".ai.annual", ".ai.subs_variant", ".subs_variant",
            ".1month_eft", ".3months_eft", ".6months_eft", ".12months_eft",
            ".3months_ip_85p.acq", ".3months_ip_75p.acq", ".3months_ip_83p.acq"]
PLAY_EXTRA = ["g1.play", "g1.play.ai", "g1.play.ai.pro", "g1.play.ai.plus", "g1.play.ai.ultra",
              "g1.play.pro", "g1.play.plus", "g1.play.home", "g1.play.health", "g1.play.helium",
              "g1.play.2tb", "g1.play.5tb", "g1.play.20tb", "g1.play.30tb"]
PLAY_MONTHS = [f"g1.play.{s}.{m}" for s in ("2tb", "5tb", "10tb", "20tb", "30tb")
               for m in ("1month", "3month", "6month", "12month")]
AI_EXTRA = ["g1.ai", "g1.ai.pro", "g1.ai.plus", "g1.ai.ultra",
            "g1.ai.pro.annual", "g1.ai.ultra.annual", "g1.ai.pro.subs_variant",
            "g1.ai.ultra.subs_variant", "g1.ai.plus.subs_variant"]
ADDONS = ["g1.youtube_premium_individual_add_on", "g1.youtube_premium_family_add_on",
          "g1.home_premium", "g1.health_premium", "g1.pro", "g1.plus", "g1.premium",
          "g1.ultra", "g1.ultra.20tb", "g1.ultra.30tb"]

PATTERN = r'g1\.[a-z0-9]{1,12}(\.[a-z0-9_-]{2,30}){0,4}'

# Kapasitas → nama tampilan
CAP = {"30gb": "30 GB", "100gb": "100 GB", "200gb": "200 GB", "2tb": "2 TB", "5tb": "5 TB",
       "10tb": "10 TB", "20tb": "20 TB", "30tb": "30 TB", "helium": "Helium"}


# ---------- Utilitas ----------
def period_days(p):
    """Konversi periode ISO-8601 menjadi jumlah hari (P1Y/P6M/P13W1D/P4W3D…)."""
    m = re.fullmatch(r"P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?", str(p or ""))
    if not m:
        return None
    y, mo, w, d = (int(x) if x else 0 for x in m.groups())
    return y * 365 + mo * 30 + w * 7 + d


def period_cn(p):
    """Periode → durasi dalam Bahasa Indonesia (termasuk jumlah hari)."""
    d = period_days(p)
    if d is None:
        return str(p)
    if d >= 360 and d % 365 < 10:
        return f"{round(d / 365)} tahun ({d} hari)"
    if d % 30 == 0:
        return f"{d // 30} bulan ({d} hari)"
    if d % 7 == 0:
        return f"{d // 7} minggu ({d} hari)"
    return f"{d} hari"


def money(micros, cur=""):
    try:
        m = int(micros) / 1e6
    except Exception:
        return ""
    s = f"{m:,.2f}"
    return f"{s} {cur}" if cur else s


def cap_of(sku, title=""):
    """Kapasitas: utamakan kapasitas dari nama checkout (lebih akurat), kalau tidak ada, simpulkan dari nama SKU."""
    m = re.search(r"\((\d+(?:\.\d+)?\s*(?:GB|TB))\)", title or "")
    if m:
        return m.group(1).replace(" ", "")
    body = sku[3:] if sku.startswith("g1.") else sku
    for k in CAP:
        if body == k or body.startswith(k + "."):
            return CAP[k]
    return ""


def describe(sku, oid, phases):
    """Buat penjelasan yang mudah dipahami untuk satu offer."""
    if not phases:
        return ""
    first = phases[0]
    typ = "trial" if len(phases) > 1 and first.get("free") else ("free" if first.get("free") else "paid")
    if typ == "trial":
        nxt = phases[1] if len(phases) > 1 else {}
        return (f"**Trial gratis**: {period_cn(first.get('period'))} pertama dikenakan 0 rupiah, "
                f"setelah itu otomatis diperpanjang {money(nxt.get('micros'), nxt.get('cur'))}/periode (pembatalan harus sebelum trial berakhir)")
    if typ == "free":
        return "**Sepenuhnya gratis** (tidak ada tahap penagihan lanjutan)"
    # Harga pengarah diskon
    if oid and oid.lower() != "null" and len(phases) > 1:
        cycles = first.get("cycles") or 0
        nxt = phases[1]
        return (f"**Harga spesial periode pertama**: {cycles or '?'} periode pertama masing-masing {money(first.get('micros'), first.get('cur'))}, "
                f"setelah itu kembali ke {money(nxt.get('micros'), nxt.get('cur'))}/periode")
    return "Langganan normal (tanpa diskon/trial)"


# ---------- Temukan / Scan ----------
def discover_from_device():
    found = set()
    for path in ("/data/data/com.google.android.apps.subscriptions.red",
                 "/data/data/com.android.vending/databases"):
        cmd = [ultra0.ADB, "-s", ultra0.SERIAL, "shell",
               f"su -c \"grep -a -r -o -E '{PATTERN}' {path} | sed 's/.*://' | sort -u\""]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=120)
            for line in r.stdout.decode("utf-8", "ignore").splitlines():
                line = line.strip()
                if re.fullmatch(PATTERN, line):
                    found.add(line)
        except Exception as e:
            print(f"  Gagal menemukan {path}: {e}", flush=True)
    return found


def build_candidates(discovered):
    gen = set(discovered)
    for s in SIZES:
        for suf in SUFFIXES:
            gen.add(f"g1.{s}{suf}")
    gen.update(PLAY_EXTRA)
    gen.update(PLAY_MONTHS)
    gen.update(AI_EXTRA)
    gen.update(ADDONS)
    return sorted(gen)


def scan_skus(skus):
    pid = ultra0.launch_app()
    print("GOOGLE_ONE_PID =", pid, flush=True)
    if not pid:
        raise SystemExit("Google One tidak bisa dibuka")

    import frida
    dev = frida.get_device(ultra0.SERIAL, timeout=10)
    sess = dev.attach(pid)
    template = (HERE / "scan_offers.js").read_text(encoding="utf-8")
    offers = []

    def scan_chunk(part, idx):
        js = template.replace("var PRODUCTS = [];",
                              "var PRODUCTS = " + json.dumps(part) + ";", 1)
        got, done = [], threading.Event()

        def on_msg(m, _d):
            p = m.get("payload") or {}
            ev = p.get("ev")
            if ev == "offer":
                got.append(p)
            elif ev in ("done", "query_err", "setup") and (ev != "setup" or p.get("code")):
                if ev != "setup":
                    done.set()

        sc = sess.create_script(js)
        sc.on("message", on_msg)
        sc.load()
        done.wait(timeout=15)
        time.sleep(0.3)
        try:
            sc.unload()
        except Exception:
            pass
        print(f"   Batch {idx}: {len(part)} → {len(got)}", flush=True)
        return got

    for i in range(0, len(skus), CHUNK):
        offers.extend(scan_chunk(skus[i:i + CHUNK], i // CHUNK + 1))
        time.sleep(0.4)
    return offers


# ---------- Render ----------
def render_doc(offers, candidates_count, serial, scanned_at):
    trials, intros, paid = {}, {}, {}
    for o in offers:
        prod, oid = o.get("product"), o.get("id")
        phases = o.get("phases") or []
        if not phases:
            continue
        oid_s = "" if oid in (None, "null", "None") else str(oid)
        first = phases[0]
        is_trial = len(phases) > 1 and first.get("free")
        is_intro = bool(oid_s) and not first.get("free") and len(phases) > 1
        key = (prod, oid_s)
        row = {
            "sku": prod, "title": o.get("title", ""), "oid": oid_s,
            "cap": cap_of(prod, o.get("title", "")), "tags": o.get("tags", ""), "phases": phases,
        }
        if is_trial:
            trials[key] = row
        elif is_intro:
            intros[key] = row
        else:
            paid.setdefault(prod, []).append(row)

    listed = {p for p, _ in trials} | {p for p, _ in intros} | set(paid)

    L = ["# Daftar SKU Langganan Google One / AI", "",
         f"> Perangkat `{serial}`, waktu scan {scanned_at}; memeriksa {candidates_count} kandidat, "
         f"yang tersedia {len(listed)} SKU. Semua harga dalam mata uang lokal region Play akun (lihat mata uang tiap sel).", ""]

    # ---- 1. Trial gratis ----
    L += ["## 1. Trial Gratis", "",
          "> \"Durasi trial\" = periode aktual masa 0 rupiah; \"Setelah trial berakhir\" = harga perpanjangan otomatis saat jatuh tempo (akan dipotong kalau tidak dibatalkan).",
          "",
          "| SKU | Nama Checkout | Kapasitas | offerId | Tag | Durasi Trial | Setelah Trial Berakhir |",
          "|---|---|---|---|---|---|---|"]
    for (prod, oid), r in sorted(trials.items()):
        ph = r["phases"]
        nxt = ph[1] if len(ph) > 1 else {}
        L.append(f"| `{prod}` | {r['title'] or '-'} | {r['cap'] or '-'} | `{oid}` | "
                 f"{r['tags'] or '-'} | {period_cn(ph[0].get('period'))} | "
                 f"{money(nxt.get('micros'), nxt.get('cur'))}/periode |")

    # ---- 2. Harga spesial (diskon periode pertama) ----
    L += ["", "## 2. Harga Spesial Periode Pertama (introprice)", "",
          "> \"Harga spesial\" = harga per periode untuk N periode pertama; \"Setelah itu kembali\" = biaya bulanan normal setelah periode diskon berakhir.",
          "",
          "| SKU | Nama Checkout | Kapasitas | offerId | Harga Spesial | Jumlah Periode Spesial | Setelah Itu Kembali |",
          "|---|---|---|---|---|---|---|"]
    for (prod, oid), r in sorted(intros.items()):
        ph = r["phases"]
        nxt = ph[1] if len(ph) > 1 else {}
        L.append(f"| `{prod}` | {r['title'] or '-'} | {r['cap'] or '-'} | `{oid}` | "
                 f"{money(ph[0].get('micros'), ph[0].get('cur'))}/periode | {ph[0].get('cycles')} periode | "
                 f"{money(nxt.get('micros'), nxt.get('cur'))}/periode |")

    # ---- 3. Harga normal ----
    L += ["", "## 3. Langganan Harga Normal", "", "| SKU | Nama Checkout | Kapasitas | Periode | Harga |",
          "|---|---|---|---|---|"]
    for prod in sorted(paid):
        for r in paid[prod]:
            ph = r["phases"][0]
            L.append(f"| `{prod}` | {r['title'] or '-'} | {r['cap'] or '-'} | "
                     f"{ph.get('period')} | {money(ph.get('micros'), ph.get('cur'))} |")

    # ---- 4. Penjelasan istilah & masa berlaku ----
    L += ["", "## 4. Penjelasan Istilah", "",
          "| Potongan | Arti |", "|---|---|",
          "| `eft` / `freetrial` | Trial gratis (free trial). `12months-eft`=12 bulan, `eft-3mo`=3 bulan |",
          "| `subs_variant` | SKU varian langganan, trial/promo biasanya ada di jenis SKU ini |",
          "| `.1month_eft` / `.3months_eft` / `.6months_eft` / `.12months_eft` | SKU yang tersedia terpisah berdasarkan durasi trial |",
          "| `_ip_85p.acq` | Tier akuisisi (acquisition) intro price diskon 85%: beberapa periode pertama didiskon, setelah itu kembali ke harga normal |",
          "| `_ip_75p` / `_ip_83p` | Sama seperti di atas, dengan diskon masing-masing 75% / 83% off |",
          "| `g1.play.*` | Keluarga promo Play, sebagian besar trial gratis ada di keluarga SKU ini |",
          "| `youtube_premium_*` / `home_premium` / `health_premium` | Langganan tambahan (bukan tier kapasitas storage) |",
          "",
          "### Tag offer (tags)",
          "",
          "| Tag | Arti |",
          "|---|---|",
          "| `eft` | Offer trial gratis |",
          "| `promotional` | Offer promo (trial/harga spesial periode pertama termasuk) |",
          "| `play` | Grup promo kanal Play |",
          "| `genai` | Paket baru yang mengandung fitur AI seperti Gemini |",
          "| `helium` | Lini paket Helium (AI Plus kapasitas kecil) |",
          "| `intro-pricing` | Harga diskon periode pertama (intro price) |",
          "",
          "## 5. Konversi Periode & Masa Berlaku", "",
          "| Field Periode | Jumlah Hari | Bahasa Indonesia |",
          "|---|---|---|",
          "| `P1M` | 30 | 1 bulan |",
          "| `P4W3D` | 31 | Sekitar 1 bulan (4 minggu 3 hari) |",
          "| `P3M` | 90 | 3 bulan |",
          "| `P13W1D` | 92 | 3 bulan (13 minggu 1 hari) |",
          "| `P6M` | 180 | 6 bulan |",
          "| `P26W2D` | 184 | 6 bulan (26 minggu 2 hari) |",
          "| `P1Y` | 365 | 12 bulan (1 tahun) |",
          "",
          "## 6. Aturan & Perhatian", "",
          "- Masa trial 0 rupiah, **batalkan sebelum trial berakhir agar tidak dikenakan biaya**, kalau tidak otomatis diperpanjang sesuai harga \"Setelah Trial Berakhir\", dipotong per bulan.",
          "- Harga spesial periode pertama ditagih berdasarkan \"Jumlah Periode Spesial\" (mis. 3 periode=3 bulan), setelah berakhir otomatis kembali ke harga normal.",
          "- Syarat kelayakan: akun **tidak punya langganan sejenis yang masih aktif**, sudah mengikat metode pembayaran yang valid; satu tier umumnya **hanya punya satu kesempatan**, "
          "`launchBillingFlow` sekali dibuka bisa menghabiskan kuota.",
          "- Token tier gratis bersifat per-perangkat (akun berbeda bisa mendapat hasil scan yang persis sama), apakah benar-benar bisa dipakai, patokannya adalah tampilan checkout.",
          "- Trial gratis bisa ditumpuk (hasil pengujian): Pro 5TB 12+6+6 bisa ditumpuk sampai 24 bulan; tier 6 bulan ke-4 setelah dibuka berubah menjadi harga normal, tidak bisa ditumpuk lagi.",
          ""]

    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("serial", nargs="?")
    ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--tag", default="", help="Tag region, mis. us/hk/gb, untuk penamaan JSON")
    ap.add_argument("--json-only", action="store_true", help="Hanya scan dan simpan JSON mentah, tidak me-render dokumen")
    args = ap.parse_args()

    if args.render_only:
        d = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        offers = d["offers"] if isinstance(d, dict) else d
        cand = d.get("candidates", 0) if isinstance(d, dict) else 0
        ser = d.get("serial", "") if isinstance(d, dict) else ""
        at = d.get("at", "") if isinstance(d, dict) else ""
        DOC_PATH.write_text(render_doc(offers, cand, ser, at), encoding="utf-8")
        print(f"Sudah menulis ulang {DOC_PATH} ({len(offers)} offer)", flush=True)
        return

    one_common.setup(serial=args.serial)
    if not one_common.ensure_vending():
        one_common.reboot_and_recover()

    print("① Menemukan SKU perangkat …", flush=True)
    discovered = discover_from_device()
    print(f"   {len(discovered)} buah", flush=True)

    print("② Membuat kandidat …", flush=True)
    skus = build_candidates(discovered)
    print(f"   Total {len(skus)}", flush=True)

    print("③ Memverifikasi …", flush=True)
    offers = scan_skus(skus)
    if not offers:
        raise SystemExit("Semua tidak mengembalikan hasil —— error billing, daftar asli tidak ditimpa")

    at = time.strftime("%Y-%m-%d %H:%M")
    jpath = json_path_for(args.tag)
    jpath.write_text(json.dumps(
        {"serial": mask_serial(ultra0.SERIAL), "tag": args.tag, "candidates": len(skus),
         "at": at, "offers": offers},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nJSON mentah sudah ditulis ke {jpath} ({len(offers)} offer)", flush=True)
    if args.json_only:
        return
    DOC_PATH.write_text(render_doc(offers, len(skus), mask_serial(ultra0.SERIAL), at), encoding="utf-8")
    print(f"\nSelesai: {len(offers)} offer, sudah ditulis ke {DOC_PATH}", flush=True)


if __name__ == "__main__":
    main()
