# Naskah presentasi (sekitar dua menit)

Kalau judul berita berbunyi “Laba BCA Naik 43%”, apakah sentimennya positif atau netral? IndoBERT awal menjawab netral. Bahkan, dari 1.397 judul dalam arsip kami, 1.385 dibaca netral. Dari situ kami ingin tahu apakah model bisa lebih peka setelah membaca contoh berita keuangan berlabel.

Dataset kami memuat judul berita, bukan isi artikel, dari 18 Mei 2022 hingga 31 Desember 2025. Semua tautannya berasal dari Google News RSS sebagai agregator. Media seperti Kontan, Bisnis.com, dan CNBC Indonesia adalah penerbitnya. Skrip juga bisa membaca RSS portal serta halaman pencarian Kontan dan CNBC, tetapi arsip tidak membuktikan kontribusi ketiga jalur tambahan itu.

Pertama, kami melatih dua lapisan terakhir IndoBERT dengan data CNBC Indonesia berlabel manual. Pada 114 judul BCA yang sengaja disisihkan, model benar 105 kali; macro-F1-nya 0,826. Judul laba yang semula dibaca netral sekarang dibaca positif.

Kedua, kami menilai arsip sendiri. Satu penilai AI membaca seluruh judul dan menandai 282 tutorial, promo atau berita lain di luar cakupan. Dari 1.115 yang relevan, 456 positif, 488 netral, dan 171 negatif. Kami melatih ulang hanya bagian pemilih label pada 622 judul lokal, lalu menguji pada 245 judul dari periode terakhir. Macro-F1 terhadap label AI naik dari 0,530 menjadi 0,671. Tapi ketika diuji kembali pada label manusia CNBC, macro-F1 turun dari 0,826 menjadi 0,658.

Jadi, adaptasi memang membuat model lebih sesuai dengan rubrik lokal. Itu belum cukup untuk menyatakan modelnya lebih cocok dengan penilaian manusia. Kami tetap memakai model CNBC sebagai bawaan dan menyiapkan sampel untuk dinilai dua orang. Pada hari berita terbit, sentimen model CNBC berkorelasi lemah dengan perubahan harga BBCA (r = +0,153). Pada sesi berikutnya korelasi itu hampir nol (r = +0,010); untuk perubahan harga sepanjang lima sesi berikutnya, hasilnya juga dekat nol (r = -0,026). Jadi hasil klasifikasi tidak otomatis menjadi sinyal harga.

## Kalau ditanya

- **Apakah ada label manusia lokal?** Ada 10 judul yang cocok persis dengan dataset CNBC berdasarkan media, tanggal dan teks. Itu label manusia dari sumber lama, bukan penilaian baru. Kesepuluh judul ini juga termasuk dalam 114 judul uji. Sisa label lokal dibuat AI.
- **Kenapa tidak cukup menghitung akurasi?** Dari 114 judul uji CNBC, 92 netral. Selalu menjawab netral sudah memberi akurasi 80,7%. Macro-F1 memberi bobot yang sama pada positif, netral dan negatif.
- **Apa yang diuji pada dataset sendiri?** 245 judul relevan Oktober–Desember 2025 yang tidak dipakai untuk latihan ataupun memilih epoch. Skornya mengukur kecocokan dengan label AI. Contoh di luar cakupan dikeluarkan sebelum uji sentimen.
- **Berapa metode pengumpulan?** Empat jalur tersedia di kolektor asal, dua jenis teknik (RSS dan ekstraksi HTML), satu jejak yang tampak pada semua URL dataset kita: Google News RSS. Arsip 2.378 entri milik aplikasi BBCAML adalah snapshot lain.
