"""Kirim email otomatis via Gmail SMTP. Klik KIRIM.bat untuk jalan.
Custom: edit config.json, template.txt, recipients.csv (Notepad saja).
Password TIDAK disimpan, diketik manual tiap jalan.
Hanya pakai library standar Python, tanpa pip install.
"""
import csv
import json
import smtplib
import time
import getpass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

BASE_DIR = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "config.json"
TEMPLATE_FILE = BASE_DIR / "template.txt"
RECIPIENTS_FILE = BASE_DIR / "recipients.csv"
LOG_FILE = BASE_DIR / "kirim_log.csv"


def load_config():
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("gmail") or "@" not in cfg["gmail"]:
        print(f"ERROR: isi dulu 'gmail' di {CONFIG_FILE.name} (buka pakai Notepad).")
        raise SystemExit(1)
    if "emailkamu" in cfg["gmail"]:
        print(f"ERROR: kamu belum ganti email di {CONFIG_FILE.name}.")
        print("Buka config.json pakai Notepad, ganti emailkamu@gmail.com dengan Gmail kamu.")
        raise SystemExit(1)
    return cfg


def load_template():
    with open(TEMPLATE_FILE, encoding="utf-8") as f:
        return f.read()


def load_recipients():
    if not RECIPIENTS_FILE.exists():
        print(f"ERROR: {RECIPIENTS_FILE.name} tidak ketemu.")
        raise SystemExit(1)
    rows = []
    with open(RECIPIENTS_FILE, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for i, r in enumerate(reader, start=2):
            nama = (r.get("nama") or "").strip()
            email = (r.get("email") or "").strip()
            file = (r.get("file") or "").strip()
            if not nama and not email:
                continue
            if not email or "@" not in email:
                print(f"  [baris {i}] SKIP: email kosong / tidak valid untuk '{nama}'. Isi dulu kolom email.")
                continue
            rows.append({"nama": nama or email, "email": email, "file": file})
    return rows


def resolve_attachment(path_str, default_attachment):
    """Kembalikan Path file lampiran atau None. Prioritas: kolom file > default config."""
    target = path_str or default_attachment or ""
    target = target.strip()
    if not target:
        return None
    p = (BASE_DIR / target).resolve() if not Path(target).is_absolute() else Path(target)
    # toleransi: user tulis backslash / tanpa folder
    if not p.exists():
        alt = BASE_DIR / Path(target).name
        if alt.exists():
            return alt
        return None
    return p if p.is_file() else None


def kirim_satu(smtp, cfg, template, nama, email_tujuan, lampiran: Path | None):
    msg = EmailMessage()
    msg["From"] = f'{cfg.get("nama_pengirim", "")} <{cfg["gmail"]}>'
    msg["To"] = email_tujuan
    msg["Subject"] = cfg.get("subject", "(tanpa subjek)")
    body = template.replace("{nama}", nama).replace("{email}", email_tujuan)
    msg.set_content(body)

    if lampiran is not None:
        with open(lampiran, "rb") as f:
            data = f.read()
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=lampiran.name)

    smtp.send_message(msg)


def main():
    print("=== Kirim Email Otomatis ===\n")
    cfg = load_config()
    template = load_template()
    recipients = load_recipients()

    if not recipients:
        print("Tidak ada penerima valid. Isi kolom email di recipients.csv dulu.")
        raise SystemExit(1)

    print(f"Pengirim : {cfg['gmail']}")
    print(f"Subjek   : {cfg.get('subject', '')}")
    print(f"Template : {TEMPLATE_FILE.name} (plain text)")
    print(f"Penerima : {len(recipients)} orang\n")
    for r in recipients[:5]:
        lamp = r["file"] or cfg.get("default_attachment") or "(tanpa lampiran)"
        print(f"  - {r['nama']} <{r['email']}> | {lamp}")
    if len(recipients) > 5:
        print(f"  ... dan {len(recipients) - 5} lainnya\n")

    # Cek lampiran sebelum minta password (hemat waktu)
    hilang = []
    for r in recipients:
        p = resolve_attachment(r["file"], cfg.get("default_attachment", ""))
        if (r["file"] or cfg.get("default_attachment")) and p is None:
            hilang.append(r)
    if hilang:
        print("PERINGATAN: file lampiran tidak ketemu untuk:")
        for r in hilang:
            print(f"  - {r['nama']}: '{r['file'] or cfg.get('default_attachment')}'")
        print("Orang tersebut akan dikirim TANPA lampiran.\n")

    jawab = input("Lanjut kirim? (y/n): ").strip().lower()
    if jawab != "y":
        print("Dibatalkan.")
        return

    # Password diketik manual tiap jalan, tidak disimpan di file apapun
    app_password = getpass.getpass("Masukkan App Password Gmail (16 huruf, tidak tampil di layar): ").strip().replace(" ", "")
    if not app_password:
        print("ERROR: password kosong.")
        return

    sukses, gagal = 0, []
    delay = int(cfg.get("delay_detik", 3))

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            try:
                smtp.login(cfg["gmail"], app_password)
            except smtplib.SMTPAuthenticationError:
                print("\nERROR: Login Gmail ditolak.")
                print("Pastikan: (1) 2-Step Verification aktif, (2) yang dipakai App Password 16 huruf,")
                print("bukan password biasa. Buat di myaccount.google.com > Security > App passwords.")
                return
            print("\nLogin OK. Mulai mengirim...\n")

            for i, r in enumerate(recipients, start=1):
                p = resolve_attachment(r["file"], cfg.get("default_attachment", ""))
                try:
                    kirim_satu(smtp, cfg, template, r["nama"], r["email"], p)
                    status = "OK" + ("" if p else " (tanpa lampiran)")
                    print(f"[{i}/{len(recipients)}] {status}: {r['email']}")
                    sukses += 1
                    tulis_log(r, status)
                except Exception as e:
                    print(f"[{i}/{len(recipients)}] GAGAL: {r['email']} -> {e}")
                    gagal.append(r["email"])
                    tulis_log(r, f"GAGAL: {e}")
                if i < len(recipients):
                    time.sleep(delay)
    except Exception as e:
        print(f"\nERROR koneksi: {e}")
        return
    finally:
        app_password = None  # hapus dari memori

    print(f"\n=== Selesai: {sukses} sukses, {len(gagal)} gagal ===")
    if gagal:
        print("Yang gagal:")
        for e in gagal:
            print(f"  - {e}")
    print(f"Detail tersimpan di {LOG_FILE.name}")


def tulis_log(r, status):
    baru = not LOG_FILE.exists()
    with open(LOG_FILE, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if baru:
            w.writerow(["waktu", "nama", "email", "file", "status"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), r["nama"], r["email"], r["file"], status])


if __name__ == "__main__":
    main()
