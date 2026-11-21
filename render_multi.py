# -*- coding: utf-8 -*-
"""
render_multi.py —— Menggabungkan hasil scan multi-region: satu SKU per baris, harga tiap region berdampingan

Membaca scan_result_{gb,us,hk,tr,in}.json
Mengeluarkan Daftar-SKU.md
"""
import json
import time
from pathlib import Path

import scan_everything as se

HERE = Path(__file__).parent
DOC = HERE / "Daftar-SKU.md"

REGIONS = [("GB", "scan_result_gb.json"), ("US", "scan_result_us.json"),
           ("HK", "scan_result_hk.json"), ("TR", "scan_result_tr.json"),
           ("IN", "scan_result_in.json")]


def load():
    out = {}
    for tag, fn in REGIONS:
        p = HERE / fn
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        out[tag] = d
    return out


def split(offers):
    """Mengembalikan (trials, intros, base):
       trials/intros: {(sku, oid): row}; base: {sku: row}"""
    trials, intros, base = {}, {}, {}
    for o in offers:
        ph = o.get("phases") or []
        if not ph:
            continue
        oid = "" if o.get("id") in (None, "null", "None") else str(o.get("id"))
        sku = o.get("product")
        title = o.get("title", "")
        row = {"sku": sku, "title": title, "oid": oid, "ph": ph}
        if len(ph) > 1 and ph[0].get("free"):
            trials[(sku, oid)] = row
        elif oid and len(ph) > 1:
            intros[(sku, oid)] = row
        else:
            base.setdefault(sku, row)
    return trials, intros, base


def short_name(title):
    """Google AI Pro (5 TB) (Google One) → Google AI Pro 5TB"""
    t = (title or "").replace("(Google One)", "").strip()
    t = t.replace("(Google One)", "")
    t = t.replace("(", "").replace(")", "")
    return " ".join(t.split())


def cell_price(row, idx=0):
    if not row:
        return "-"
    ph = row["ph"][idx] if len(row["ph"]) > idx else row["ph"][0]
    return se.money(ph.get("micros"), ph.get("cur")) or "-"


def main():
    data = load()
    parsed = {tag: split(d["offers"]) for tag, d in data.items()}
    heads = " | ".join(t for t, _ in REGIONS)
    div = "---|" * len(REGIONS)

    L = ["# Daftar SKU Langganan Google One / AI (Perbandingan Harga Multi-Region)", ""]

    # Ringkasan
    L += ["| Region | Perangkat | Waktu Scan | SKU Tersedia | Trial Gratis |", "|---|---|---|---|---|"]
    for tag, d in data.items():
        tr, it, base = parsed[tag]
        L.append(f"| {tag} | `{se.mask_serial(d.get('serial',''))}` | {d.get('at','')} | "
                 f"{len(set(base) | {k[0] for k in tr} | {k[0] for k in it})} | {len(tr)} |")

    # 1. Trial gratis (gabung SKU yang sama)
    L += ["", "## 1. Trial Gratis", "",
          f"> Sel = harga perpanjangan setelah trial berakhir (per bulan), `-` = region ini tidak menyediakan trial ini.", "",
          f"| SKU | Nama | offerId | Durasi Trial | {heads} |", f"|---|---|---|---|{div}"]
    keys = sorted({k for tag in parsed for k in parsed[tag][0]})
    for key in keys:
        rows = {tag: parsed[tag][0].get(key) for tag in parsed}
        sample = next(r for r in rows.values() if r)
        dur = se.period_cn(sample["ph"][0].get("period"))
        cells = " | ".join(cell_price(rows[tag], 1) for tag, _ in REGIONS)
        L.append(f"| `{key[0]}` | {short_name(sample['title'])} | `{key[1]}` | {dur} | {cells} |")

    # 2. Harga spesial periode pertama (gabung SKU yang sama)
    L += ["", "## 2. Harga Spesial Periode Pertama (introprice)", "",
          f"> Sel = harga spesial/periode (total N periode) → setelah itu harga normal.", "",
          f"| SKU | Nama | offerId | Jumlah Periode | {heads} |", f"|---|---|---|---|{div}"]
    keys = sorted({k for tag in parsed for k in parsed[tag][1]})
    for key in keys:
        rows = {tag: parsed[tag][1].get(key) for tag in parsed}
        sample = next(r for r in rows.values() if r)
        cyc = sample["ph"][0].get("cycles")
        cells = []
        for tag, _ in REGIONS:
            r = rows[tag]
            if not r:
                cells.append("-")
            else:
                first = se.money(r["ph"][0].get("micros"), r["ph"][0].get("cur"))
                nxt = se.money(r["ph"][1].get("micros"), r["ph"][1].get("cur")) if len(r["ph"]) > 1 else "-"
                cells.append(f"{first} → {nxt}")
        L.append(f"| `{key[0]}` | {short_name(sample['title'])} | `{key[1]}` | {cyc} periode | " + " | ".join(cells) + " |")

    # 3. Harga normal (gabung SKU yang sama)
    L += ["", "## 3. Langganan Harga Normal", "",
          f"| SKU | Nama | Periode | {heads} |", f"|---|---|---|{div}"]
    skus = sorted({s for tag in parsed for s in parsed[tag][2]})
    for sku in skus:
        rows = {tag: parsed[tag][2].get(sku) for tag in parsed}
        sample = next(r for r in rows.values() if r)
        period = sample["ph"][0].get("period", "")
        cells = " | ".join(cell_price(rows[tag]) for tag, _ in REGIONS)
        L.append(f"| `{sku}` | {short_name(sample['title'])} | {period} | {cells} |")

    # Istilah / Aturan
    L += ["", "## 4. Penjelasan", "",
          "- **Trial gratis**: batalkan sebelum masa 0 rupiah berakhir agar tidak dikenakan biaya; kalau tidak, tagihan berjalan per bulan sesuai harga di sel.",
          "- **Harga spesial periode pertama**: N periode pertama mendapat harga spesial, setelah itu otomatis kembali ke harga normal.",
          "- Satu tier umumnya hanya punya satu kesempatan trial, `launchBillingFlow` sekali dibuka bisa menghabiskan kuota;"
          "apakah trial gratis benar-benar bisa dipakai, patokannya adalah tampilan checkout.",
          "- Istilah: `eft`=trial gratis, `subs_variant`=varian langganan, `_ip_85p.acq`=tier akuisisi diskon 85%, "
          "`g1.play.*`=keluarga promo Play; tag `genai`=mengandung AI, `helium`=lini paket Helium.",
          "- Periode: `P1M`=1 bulan, `P4W3D`=31 hari, `P3M`=3 bulan, `P13W1D`=92 hari, `P6M`=6 bulan, "
          "`P26W2D`=184 hari, `P1Y`=12 bulan.",
          f"- Waktu dibuat: {time.strftime('%Y-%m-%d %H:%M')}", ""]

    DOC.write_text("\n".join(L), encoding="utf-8")
    print(f"Sudah ditulis ke {DOC} ({len(L)} baris)")


if __name__ == "__main__":
    main()
