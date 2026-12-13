# Sentimen judul berita BBCA

Eksperimen NLP ini menjawab dua pertanyaan: apakah IndoBERT dapat mengikuti penilaian sentimen pada berita keuangan, dan apa yang berubah ketika model belajar dari label lokal? Unit analisisnya satu judul. Ini bukan model harga dan tidak mengubah perhitungan trading di aplikasi BBCAML.

## Data kita dan cara mengumpulkannya

**1.397 judul BBCA**, 1.397 URL unik, 609 tanggal, **18 Mei 2022 sampai 31 Desember 2025**. Ada 166 penulisan nama sumber, belum disatukan antaralias. Contohnya Kontan, Bisnis.com, dan CNBC Indonesia. Judul berbeda bisa memberitakan peristiwa yang sama. Tanggal merupakan tanggal arsip; tidak semua tanggal atau jam terbit telah diverifikasi ke penerbit.

Semua 1.397 URL arsip berbentuk `news.google.com/rss/...`. Dengan demikian **Google News RSS adalah satu jalur yang teramati**. Skrip kolektor historis proyek asal menyediakan empat jalur: pencarian Google News RSS (26 kueri), RSS langsung dari portal (13 feed), pencarian HTML Kontan, dan pencarian HTML CNBC Indonesia. Secara teknis itu dua cara: membaca RSS dan mengekstrak halaman pencarian. Skrip menyaring kata kunci BCA/keuangan, membuang duplikat judul, dan menyimpan JSON harian. **Tidak ada log pengambilan per judul** untuk menyimpulkan bahwa keempat jalur itu menyumbang ke snapshot. Daftar kueri, feed dan pemeriksaan URL: [koleksi.json](koleksi.json).

Korpus eksperimen ini berbeda dari arsip bulanan aplikasi di `data/news_corpus/BBCA`: pada commit `f23f25c` arsip aplikasi memuat 2.378 entri. Keduanya berbagi 610 URL persis; jumlahnya tidak boleh langsung dijumlahkan sebagai berita unik.

## Siapa yang memberi label?

[berita_label.csv](berita_label.csv) berisi **seluruh judul**, tanggal, media, URL, label AI, label sumber manusia jika ada, dan pembagian data. Semua `label_ai` dibuat oleh **satu penilai AI (Codex)** dengan membaca judul; label tersebut bukan jawaban pakar, bukan hasil menyalin prediksi IndoBERT, dan bukan pelabelan dua manusia. Aturan kerja:

| Label AI | Yang dinilai dari judul terkait BCA |
|---|---|
| positif (456) | Ada pertumbuhan, penguatan harga, pembelian saham, perbaikan kualitas kredit atau prospek positif yang jelas. |
| netral (488) | Informasi tanpa arah jelas, pertanyaan terbuka, atau sinyal berlawanan tanpa arah dominan. Pengumuman jumlah/jadwal dividen saja netral. |
| negatif (171) | Ada pelemahan, penjualan/arus keluar, penurunan laba, kenaikan kredit bermasalah atau risiko material yang jelas. |
| di_luar_cakupan (282) | Tutorial nasabah, promo, keluhan individual tanpa konteks emiten, atau berita yang tidak cukup terkait dengan keuangan/saham BCA. |

Kriteria lokal menilai informasi keuangan tentang BCA; label CNBC menilai judul berita secara keseluruhan. Keduanya dapat berbeda untuk judul yang membahas banyak emiten atau memuat sinyal campuran. Relevansi ditetapkan saat anotasi. Model sentimen hanya memilih tiga kelas dan **tidak otomatis menyaring** artikel di luar cakupan.

Kami juga mencocokkan judul dan tanggal secara persis setelah normalisasi kapitalisasi/tanda baca dan membuang akhiran nama media, hanya untuk penerbit CNBC Indonesia. **10 judul** punya label manual di dataset CNBC; kesepuluhnya sebelumnya termasuk dalam uji BCA 114 judul, jadi bukan 10 contoh baru. Pada 9 yang dianggap relevan, label AI lokal cocok dengan label manusia pada **5/9**. Satu lainnya di luar cakupan menurut rubrik lokal. Kolom label manusia lainnya sengaja kosong. [Lembar penilaian](review-manusia.csv) berisi 90 judul uji lokal yang diambil acak tanpa prediksi model, untuk pemeriksaan oleh dua orang.

## Percobaan dan hasil

1. **Model CNBC (bawaan).** Model dasar [mdhugol/indonesia-bert-sentiment-classification](https://huggingface.co/mdhugol/indonesia-bert-sentiment-classification), revisi `80ccb4c2817cf976534ac491020a9572e5dae54f`. Dua blok encoder terakhir, pooler, dan classifier dilatih pada [dataset CNBC Indonesia berlabel manual](https://github.com/triagungj/CNBCI-Sentiment-Analysis) ([DOI data](https://doi.org/10.34740/kaggle/dsv/12604035), [paper](https://doi.org/10.11591/ijeecs.v42.i3.pp774-785)). Dari 9.819 judul sumber, set eksperimen terdiri dari 5.074 latih, 1.746 validasi, 2.795 uji umum, dan 114 uji khusus yang menyebut BCA/BBCA/Bank Central Asia. Macro-F1 uji umum: 0,2576 sebelum dan 0,8022 sesudah fine-tuning.
2. **Adaptasi lokal (opsional).** Encoder dan pooler keuangan dibekukan. Hanya 2.307 parameter pada kepala klasifikasi yang dilatih memakai label AI lokal. **622 latih** (sebelum Juli 2025), **231 validasi** (Juli-September 2025), **245 uji** (Oktober-Desember 2025). Dari 1.115 judul relevan, 9 cocok dengan referensi eksternal dan 8 merupakan duplikat menurut normalisasi template sehingga tidak dipakai pada tiga split. Kelompok dengan teks setara setelah normalisasi angka, kapitalisasi dan tanda baca hanya diwakili satu judul, dengan prioritas periode yang lebih akhir. Kejadian yang sama dengan redaksi berbeda masih bisa lolos. Bobot dipilih pada epoch 18 berdasarkan macro-F1 validasi, dari kandidat epoch 0 sampai 20, tanpa melihat skor uji. AdamW, LR 0,001, batch 32, seed 42; cross entropy berbobot kebalikan akar frekuensi kelas.

| Ujian | IndoBERT awal | Model CNBC | Adaptasi lokal |
|---|---:|---:|---:|
| Macro-F1 vs **label AI lokal**, 245 judul | 0,2260 | 0,5295 | **0,6708** |
| Akurasi vs label AI lokal, 245 judul | 44,9% | 53,1% | **68,2%** |
| Macro-F1 vs **label manusia CNBC**, 114 judul | 0,3985 | **0,8264** | 0,6582 |
| Akurasi vs label manusia CNBC, 114 judul | 81,6% | **92,1%** | 86,8% |

Referensi manusia itu berasal dari satu media dan hanya memuat enam judul positif. Pada 10 judul arsip yang punya padanan manusia, model CNBC cocok **8/10**, adaptasi lokal **5/10**; sampel kecil ini tumpang tindih dengan uji 114. Model lokal lebih mengikuti rubrik AI, tetapi hasil pada acuan manusia memburuk. **Model CNBC tetap menjadi bawaan**. Kita belum mengetahui akurasi terhadap penilaian manusia untuk keseluruhan arsip BBCA. Tidak ada uji keuntungan atau prediksi harga dalam eksperimen ini.

## Hubungan dengan harga saham

[Grafik harga vs sentimen dan data per sesi](korelasi/README.md). Pada 414 sesi, korelasi sentimen model CNBC dengan return penutupan ke penutupan sesi berikutnya sebesar +0,010. Analisis ini terpisah dari evaluasi label di atas.

## Pakai dan verifikasi

Dari direktori ini, instal `python -m pip install -r requirements.txt` pada environment Python terpisah (pengujian memakai Python 3.13). Pada penggunaan pertama, model dasar dan tokenizer diambil dari Hugging Face. Folder `bobot/` hanya berisi blok yang berubah dan kepala lokal, dalam format safetensors. Lapis dasar tetap dari revisi publik yang dikunci.

```sh
python prediksi.py "Laba BCA naik 43 persen pada kuartal pertama"
python prediksi.py --lokal "Laba BCA naik 43 persen pada kuartal pertama"
python verifikasi.py
python uji_lokal.py keluaran-lokal-baru
```

`verifikasi.py` menghitung ulang angka dari CSV dengan pustaka standar tanpa mengunduh model. `uji_lokal.py` memuat bobot yang dipublikasikan, mengekstrak fitur kembali dan melatih kepala lokal dari awal; gunakan direktori output baru. Untuk mereproduksi fine-tuning pertama dari dataset CNBC yang hash-nya diverifikasi: `python latih_cnbc.py cache-cnbc keluaran-cnbc-baru`.

File hasil: [metrik lokal dan per kelas](hasil_lokal.json), [prediksi per judul dan split](prediksi_lokal.csv), [hasil CNBC](hasil_cnbc.json), [set uji BCA berlabel manual](uji_bca_cnbc.csv). Untuk presentasi: [slide](Presentasi-NLP-BBCA.pptx) dan [naskah lisan](Naskah.md).
