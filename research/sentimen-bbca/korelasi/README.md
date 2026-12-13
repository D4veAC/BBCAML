# Harga dan sentimen BBCA setelah fine-tuning

Pada arsip lokal Mei 2022-Desember 2025, skor berita model CNBC berkorelasi positif lemah dengan harga penutupan pada tanggal yang sama (Pearson r = 0,127). Dengan **return** hari itu, r = 0,153. Dengan return pada sesi perdagangan pertama **setelah tanggal berita**, r = 0,010: tidak ada hubungan linear yang jelas untuk sesi berikutnya. Angka ini deskriptif, bukan akurasi klasifikasi atau hasil strategi trading.

![Harga penutupan per sesi dan rata-rata sentimen judul per pekan](harga-vs-sentimen.png)

![Skor harian dan return BBCA pada hari berita serta sesi berikutnya](sentimen-vs-return.png)

| Arsip | Model CNBC (bawaan) | Adaptasi lokal | Sesi |
|---|---:|---:|---:|
| Harga penutupan, hari berita | +0,127 | +0,114 | 382 |
| Return penutupan ke penutupan, hari berita | +0,153 | +0,157 | 382 |
| Return penutupan ke penutupan, sesi berikutnya | +0,010 | +0,029 | 414 |
| Return pembukaan ke penutupan, sesi berikutnya | -0,026 | -0,021 | 414 |

Korelasi harga nominal dapat ikut menangkap tren sepanjang waktu. Korelasi hari yang sama juga bisa timbul karena judul melaporkan harga yang sudah naik atau turun. Sebagai cek ketahanan, korelasi peringkat Spearman dengan return sesi berikutnya untuk model CNBC hanya +0,003. Interval 95% deskriptif untuk Pearson adalah -0,082 s.d. +0,106. Interval dihitung dengan 2.000 bootstrap blok melingkar, masing-masing sepanjang 5 sesi bursa, mempertahankan pasangan skor/return dan jeda tanpa berita (seed 42).

**Periode uji lokal saja (Oktober-Desember 2025):** 245 judul tidak ikut melatih atau memilih kepala klasifikasi lokal. Sebanyak 240 memiliki sesi berikutnya dalam periode pengamatan. Pada 58 sesi ini, r terhadap return penutupan ke penutupan adalah +0,125 untuk model CNBC (interval 95%: -0,136 s.d. +0,349) dan +0,181 untuk model adaptasi lokal (-0,088 s.d. +0,405). Ketidakpastiannya besar. Hasil seluruh arsip memakai model tetap secara retrospektif, termasuk periode latih dan validasi, bukan simulasi model yang tersedia saat berita terbit.

## Apakah sentimen mendahului harga selama lima sesi?

Pada **410 titik awal** (1.085 judul), korelasi sentimen dengan **return lima sesi** adalah **-0,026** untuk model CNBC dan **+0,018** untuk model adaptasi lokal. Pada periode uji saja (Oktober-Desember 2025; 54 titik awal, 223 judul), angkanya **-0,025** dan **+0,098**. Semua interval di bawah melintasi nol. Sampel ini belum menunjukkan arah return mingguan yang konsisten.

![Sentimen dan return lima sesi BBCA, kedua model dan interval ketidakpastian](sentimen-vs-return-5-sesi.png)

| Periode | Titik awal | Model CNBC: Pearson r [interval 95%] | Adaptasi lokal: Pearson r [interval 95%] |
|---|---:|---:|---:|
| Arsip Mei 2022-Desember 2025 | 410 | -0,026 [-0,117; +0,068] | +0,018 [-0,074; +0,100] |
| Uji Oktober-Desember 2025 | 54 | -0,025 [-0,184; +0,129] | +0,098 [-0,029; +0,273] |

**Cara baca horizon:** `s` adalah sesi perdagangan pertama *setelah* tanggal berita. Return utama = `100 * (close[s+4] / close[s-1] - 1)` pada kalender bursa lengkap; lima sesi adalah `s, ..., s+4`. Harga terakhir harus tersedia sampai batas penelitian: 30 Desember 2025 adalah sesi terakhir di arsip tahun itu. Sebanyak 22 dari 1.107 judul tidak punya lima sesi lengkap dalam batas tersebut. Hari tanpa berita tidak diisi nol. Tiap titik awal berbobot sama; jumlah titik awal bukan jumlah minggu independen karena jendela berdekatan bisa berbagi empat sesi. Interval deskriptif di atas memakai 2.000 bootstrap blok melingkar sepanjang 10 sesi pada kalender pasangan (seed 42).

Kalau memakai **harga nominal** pada penutupan sesi kelima, r di seluruh arsip adalah +0,103 (CNBC) dan +0,101 (adaptasi lokal). Korelasi dengan level harga tidak menjawab apakah harga naik atau turun dari titik awal. Jika pengukuran benar-benar dimulai pada **pembukaan pertama setelah berita**, return sampai penutupan sesi kelima juga berkorelasi dekat nol: -0,047 dan -0,009. Ini analisis retrospektif skor berita, bukan uji strategi trading. Model lokal pernah melihat sebagian arsip selama fine-tuning; baris periode uji mengecualikan judul latih/validasi.

[Seluruh koefisien, Spearman, dan interval](korelasi_5_sesi.csv) ? [Tanggal mulai/akhir, harga, dan skor untuk setiap jendela](pasangan_5_sesi.csv). Untuk menghitung kembali dari CSV harian yang sudah ada, jalankan `python research/sentimen-bbca/korelasi_pekan.py` dari root repo. Model tidak perlu dilatih atau diunduh ulang.

## Cara memasangkan

- Dari 1.397 judul, keluarkan 282 yang di luar cakupan dan 8 duplikat yang sudah ditandai; 1.107 judul masuk analisis. Skor setiap judul adalah `P(positif) - P(negatif)` dari model, bukan label anotator AI. Rata-rata dihitung per kelompok judul; setiap sesi mendapat bobot sama dalam korelasi.
- Harga berasal dari kolom `open` dan `close` pada `data/bbca_ohlcv_snapshot.csv`. Return harga penutupan adalah `100 * (close[t] / close[t-1] - 1)` pada kalender harga lengkap, tanpa menambahkan dividen. Return intrahari adalah `100 * (close[t] / open[t] - 1)`.
- Hari yang sama: hanya berita tepat pada tanggal perdagangan (978 judul, 382 sesi). Sesi berikutnya: petakan **setiap judul** ke tanggal bursa pertama yang lebih besar daripada tanggal arsip. Misalnya, berita Jumat, Sabtu dan Minggu dapat dipasangkan dengan return Senin bila bursa buka. Kelompokkan semua judul yang berbagi sesi sasaran. Terdapat 1.102 judul pada 414 sesi; lima judul terakhir tidak memiliki sesi berikutnya hingga batas 31 Desember 2025. Tanggal terbit tidak memiliki jam yang terverifikasi. Untuk ukuran yang dimulai setelah tanggal berita lihat pula return pembukaan ke penutupan.
- Sesi tanpa berita tetap ada dalam kalender harga. Skor sentimennya kosong, bukan nol, dan sesi tersebut tidak menjadi pasangan korelasi. Batang pada grafik waktu adalah ringkasan mingguan agar terbaca, sedangkan korelasi dihitung pada pasangan harian.

## Apakah datanya seimbang?

| Sumber label | Positif | Netral | Negatif |
|---|---:|---:|---:|
| Label manusia, uji BCA dari CNBC (114) | 6 (5,3%) | 92 (80,7%) | 16 (14,0%) |
| Label AI, semua judul lokal relevan (1.115, termasuk 8 duplikat) | 456 (40,9%) | 488 (43,8%) | 171 (15,3%) |
| Label AI, bagian latih lokal (622) | 292 (46,9%) | 269 (43,2%) | 61 (9,8%) |
| Prediksi model CNBC, 1.107 judul yang masuk grafik | 586 (52,9%) | 352 (31,8%) | 169 (15,3%) |

Uji BCA sangat didominasi kelas netral. Karena kelas positifnya hanya enam judul, satu prediksi saja mengubah recall kelas ini sebesar 16,7 poin persentase. Angka 99,14% pada percobaan awal adalah **proporsi prediksi netral dari model lama** pada 1.397 judul; bukan persentase label acuan atau akurasi. Grafik memakai skor probabilitas hasil fine-tuning, bukan dugaan bahwa semua berita netral. Untuk korelasi ini, berita tidak diperbanyak atau dihapus hanya untuk meratakan proporsi kelas.

[Semua koefisien dan interval](korelasi.csv) · [Pasangan per sesi, seluruh arsip](pasangan_arsip.csv) · [Pasangan per sesi, periode uji](pasangan_uji_lokal.csv). Di CSV per sesi, `hari_*` berasal dari berita pada tanggal itu; `berikut_*` dari berita bertanggal sebelumnya yang baru mendapat kesempatan dipasangkan pada sesi tersebut; `*_n` adalah jumlah judul.

Untuk menghitung ulang dari root repo, gunakan dependensi model di `research/sentimen-bbca/requirements.txt` dan `pandas` serta `matplotlib` (diuji dengan 3.0.5 dan 3.11.1). Jalankan `python research/sentimen-bbca/korelasi_harga.py`. Skrip memeriksa hasil klasifikasi terhadap prediksi tersimpan dan menguji pasangan Jumat/akhir pekan sebelum membuat grafik.
