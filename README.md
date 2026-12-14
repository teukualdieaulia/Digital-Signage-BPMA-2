# Layar Informasi Digital BPMA (Digital Signage v2)

Sistem Digital Signage berbasis web (HTML5, CSS3, Vanilla JavaScript) dengan server lokal Python ringan (`server.py`) untuk menampilkan video utama BPMA, jadwal shalat real-time Kota Banda Aceh, dan running text informasi terkini secara layar penuh (`1920x1080`).

## Fitur Utama

- **Pemutar Video Utama (Tengah):** Memutar `video/new2-TVC-BPMA-4-menit.mp4` secara otomatis dan berulang (`loop`), didukung HTTP byte-range streaming (`206 Partial Content`) dari `server.py` agar buffering dan pengulangan berjalan mulus.
- **Jadwal Shalat Real-Time Banda Aceh:** Menampilkan jadwal shalat harian (*Subuh, Syuruk, Dzuhur, Ashar, Maghrib, Isya*) beserta tanggal Hijriah, penanda otomatis waktu shalat berikutnya (`BERIKUTNYA`), serta hitung mundur waktu shalat. Mengambil data live dari `/api/prayer` (Aladhan API / metode Kemenag) dengan fallback perhitungan astronomi offline dan cache `localStorage`.
- **Running Text (`INFO TERKINI`):** Teks berjalan halus tanpa jeda di bagian bawah layar dengan kalibrasi kecepatan otomatis (`~53 px/detik`).
- **Jam & Tanggal Real-Time:** Penunjuk waktu WIB dan tanggal format Indonesia di header, serta skala otomatis layar penuh `1920x1080` tanpa scrollbar.

## Struktur Direktori

```text
├── img/                    # Aset gambar (logo-BPMA.png, 01 · Template digital signage BPMA.png)
├── video/                  # Video utama (new2-TVC-BPMA-4-menit.mp4)
├── global.css              # Reset CSS, tipografi Inter, dan dasar viewport
├── style.css               # Styling tata letak 1920x1080, jadwal shalat, video, & ticker
├── index.html              # Antarmuka dashboard & skrip real-time
├── server.py               # Server HTTP Python (Range streaming + proxy /api/prayer)
└── README.md               # Dokumentasi proyek
```

## Cara Menjalankan

1. Jalankan server lokal Python dari direktori proyek:
   ```bash
   python server.py
   ```
2. Buka browser ke alamat:
   ```text
   http://localhost:8000
   ```
3. *(Opsional)* Ubah port melalui environment variable:
   ```bash
   PORT=8080 python server.py
   ```
