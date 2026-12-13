# BBCAML: sentimen judul berita BBCA

Pengunjung mengetik judul atau memilih berita, lalu menekan **Cek sentimen**. Situs menampilkan label positif, netral, atau negatif beserta tiga skor IndoBERT. Halaman berita dan ringkasan opsional tetap bekerja terpisah dari model. Aplikasi publik ini tidak meminta harga saham atau menjalankan XGBoost.

**Alur:** browser `POST /api/sentimen` di Vercel, backend Express meneruskan satu judul ke `POST /predict` di server Python milikmu. Server memuat IndoBERT dan bobot fine-tuning berlabel manusia sekali saat mulai. Jika inferensi gagal, web menampilkan error; tidak ada substitusi dengan kata kunci atau jawaban LLM. Lihat [data, evaluasi, dan slide kelas](research/sentimen-bbca/README.md).

## Server IndoBERT

Gunakan Python di lingkungan virtual. Dari root repository:

```sh
python -m pip install -r research/sentimen-bbca/requirements-serve.txt
python -m uvicorn layanan:app --app-dir research/sentimen-bbca --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 8
```

Sebelum menjalankan perintah kedua, set `SENTIMENT_API_TOKEN` di environment proses (token acak ASCII minimal 32 karakter, tanpa spasi). Gunakan misalnya `python -c "import secrets; print(secrets.token_urlsafe(32))"` untuk membuatnya sekali. Simpan dengan secret manager atau environment file milik service, bukan di Git. Bootstrap pertama memerlukan cache model Hugging Face yang persisten atau koneksi untuk mengunduh revisi model yang dikunci. `GET /health` mengembalikan `{"status":"ready"}` setelah model siap.

Di server produksi, jalankan Uvicorn sebagai service yang restart otomatis, di belakang proxy HTTPS. Forward `/predict` ke `127.0.0.1:8000/predict`, batasi body (misalnya 16 KB) dan terapkan rate limit pada reverse proxy. Endpoint hanya menerima Bearer token yang cocok. Jalankan satu worker agar tidak memuat beberapa salinan model ke RAM. Model tetap melayani prediksi judul baru selama mesin hidup.

## Vercel dan frontend

Di Environment Variables Vercel **untuk backend**, tetapkan `SENTIMENT_API_URL` ke URL HTTPS lengkap server model (berakhir `/predict`) dan `SENTIMENT_API_TOKEN` ke token yang sama. Jangan memakai awalan `VITE_` untuk token. Set `GROQ_API_KEY` hanya bila ringkasan berita generatif diperlukan. Redeploy setelah mengubah environment. Pembatasan trafik juga bisa diterapkan pada endpoint publik `POST /api/sentimen`.

```http
POST /api/sentimen
Content-Type: application/json

{"title":"Laba BCA tumbuh pada kuartal pertama"}
```

Respons berisi `label` dan `scores` dengan tiga nilai probabilitas. Untuk berita gunakan `GET /api/news?date=YYYY-MM-DD`; daftar judul tetap tersedia saat layanan model atau ringkasan sedang offline.

## Ringkasan dengan konteks harga (RAG)

`GET /api/news?date=YYYY-MM-DD` mengambil berita BBCA dan harga penutupan `BBCA.JK` dari Yahoo Finance Chart. Parameter tanggal memakai Asia/Jakarta dan tidak boleh melewati hari ini. Batasnya **sebelum 15:50 WIB** pada tanggal pilihan; untuk hari ini sebelum 15:50, gunakan waktu permintaan. Berita tepat di batas atau sesudahnya belum tersedia. Jika jam terbit tidak tercatat, gunakan berita paling awal pada tanggal WIB berikutnya. Saringan yang sama berlaku untuk arsip dan RSS langsung.

Bukti harga `[H1]` hanya berisi penutupan harian dari **tanggal sesi sebelum tanggal cutoff**, penutupan sebelumnya jika ada, dan perubahan persentasenya. Timestamp bar harian Yahoo adalah awal sesi, sehingga harga penutupan hari berjalan dan metadata harga live tidak masuk ringkasan. Saat akhir pekan/libur, gunakan sesi terakhir yang dikembalikan penyedia. Respons menyertakan `cutoff_at` (waktu absolut), `market` dengan tanggal sesi, ID berita `[B1]` dst., dan `fetched_at` yang terpisah. Jika data Yahoo tidak tersedia, `market` bernilai `null`; tidak ada harga rekaan. Ini filter waktu publikasi/sesi, bukan jaminan bahwa arsip penyedia tidak pernah direvisi.

Ringkasan Groq menerima maksimal delapan judul yang lolos saringan dan bukti harga terstruktur, tanpa alat pencarian web. Skor IndoBERT di `POST /api/sentimen` tetap berdasarkan **teks judul saja** agar sesuai dengan model yang diuji. Kegagalan ringkasan generatif tidak menghilangkan harga atau daftar sumber yang sudah terambil.

## Lokal

1. Instal dependensi JavaScript: `npm ci` dan `npm ci --prefix server` (Node 22.9+ untuk `--env-file-if-exists`).
2. Salin `.env.example` ke `.env`; isi token yang sama dengan server model. Untuk model di mesin ini, pakai `SENTIMENT_API_URL=http://127.0.0.1:8000/predict`.
3. Jalankan service Python di atas. Di terminal lain jalankan `npm start` (API, port 3001) dan `npm run dev` (Vite, port 3000).
4. Buka halaman Vite. Cek `npm run lint`, `npm test`, dan `npm run build` sebelum rilis.

Kode eksperimen harga di `backend/`, model, dan laporan historis dipertahankan sebagai arsip riset; semuanya terpisah dari fitur dan route NLP yang digunakan web.
