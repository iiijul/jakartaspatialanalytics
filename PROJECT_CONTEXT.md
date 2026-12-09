# Project Context — Jakarta Spatial Analytics & GeoAI

Dokumen ini adalah *single source of truth* untuk melanjutkan pengembangan repository **`https://github.com/iiijul/jakartaspatialanalytics`** (baik untuk pendalaman fitur DKI Jakarta maupun ekspansi berikutnya).

---

## 1. Tujuan & Gambaran Umum
Aplikasi analitik spasial **end-to-end** untuk 5 Kota Administrasi DKI Jakarta daratan (**652,9 km²**, **875 sel Uber H3 Resolusi 8**, ~0,74 km²/sel) yang menggabungkan:
- **Pengecekan Kondisi Alamat (`Cek Kondisi Alamat`, halaman utama):** Pengguna memasukkan alamat/kawasan Jakarta → *geocoding* OpenStreetMap Nominatim → profil lengkap risiko banjir, elevasi DEM 30m, akses halte & stasiun rel terdekat, RTH, populasi, dan rekomendasi praktis.
- **Pemetaan Mobilitas & *Transit Desert*:** Deteksi kesenjangan akses transportasi publik berbasis OpenStreetMap & populasi nyata Kontur H3 (2023).
- **Pemetaan Risiko Banjir & Topografi:** Integrasi elevasi/lereng Copernicus DEM 30m & riwayat banjir PetaBencana.id (2023–2026).
- **Dual Supervised Spatial ML & Simulator Intervensi ("What-If"):** Prediksi defisit halte (Regresi) dan probabilitas rawan banjir (Klasifikasi) dengan **5-Fold Spatial Block CV**.

---

## 2. Arsitektur & Sumber Data Publik (100% Gratis, Tanpa API Key)
| Sumber Data | Cakupan | Output Utama | Lokasi Cache Colab/Drive |
|---|---|---|---|
| **OpenStreetMap (`osmnx`)** | 5 Kota Adm. DKI | 4.849 titik transit, 83 stasiun rel, 8.786 POI, 2.694 poligon RTH, 1.539 badan air | `MyDrive/analysisspatial/data_jakarta/*.gpkg` |
| **Kontur Population H3 (2023)** | Exact H3 Res 8 | 10.495.118 jiwa (2,66 juta jiwa / 25,3% di luar 500 m halte) | `data_jakarta/jakarta_kontur_pop.gpkg` |
| **Copernicus DEM GLO-30m (AWS)** | Tile `S07_E106` | `elev_mean_m` (0–72,6 m), `elev_min_m`, `slope_mean_deg` | `data_jakarta/jakarta_dem_30m.tif` |
| **PetaBencana.id Archive (`ID-JK`)** | 2023–2026 | 5.178 laporan mentah → **1.642 hari-heksagon banjir unik** (451/875 sel) | `data_jakarta/jakarta_flood_reports.gpkg` |

---

## 3. Struktur Repository GitHub (`iiijul/jakartaspatialanalytics`)
```text
jakartaspatialanalytics/
├── .streamlit/config.toml        # Tema dasar terang (Plus Jakarta Sans, #2563EB, #F8FAFC)
├── app.py                        # Aplikasi Streamlit (6 tab, pure Python spatial lookup, bebas GDAL/GeoPandas)
├── requirements.txt              # streamlit, folium, streamlit-folium, branca, pandas, plotly
├── README.md                     # Dokumentasi ringkas & panduan deploy
├── PROJECT_CONTEXT.md            # File konteks ini (untuk pengembangan lanjutan)
├── implementation_plan.md        # Rencana implementasi awal
└── data/                         # Dataset precomputed ringan (total < 1 MB)
    ├── jakarta_h3_results.geojson     # 875 heksagon H3 + 26 atribut lengkap
    ├── transit_stations.geojson       # 83 stasiun KRL/MRT/LRT
    ├── flood_hotspots.csv             # Heksagon dengan >=3 hari banjir unik
    ├── top10_priority.csv             # Top 10 Prioritas Terpadu (populasi + defisit ML + elevasi + banjir)
    ├── top15_deficit_simulator.csv    # Top 15 kandidat Simulator Halte Baru (24 kolom)
    ├── cluster_summary.csv            # Profil 4 klaster GeoAI (K-Means)
    ├── model_benchmark.json           # Benchmark 4 model Regresi Defisit Transit
    ├── feature_importance.csv         # Permutation Importance model Transit
    ├── flood_benchmark.json           # Benchmark 4 model Klasifikasi Risiko Banjir
    ├── flood_feature_importance.csv   # Permutation Importance model Banjir
    ├── flood_model_params.json        # Parameter Logistic Regression fisik-hidrologis
    └── spatial_stats.json             # Moran's I, populasi, metrik dampak banjir & ML
```

---

## 4. Ringkasan Model & Metodologi Spasial
1. **CRS & Spatial Indexing:** Pengukuran jarak (m) & luas (m²) menggunakan **`EPSG:32748` (UTM Zone 48S)**; tampilan & ekspor menggunakan **`EPSG:4326`**. Grid **Uber H3 Res 8**.
2. **Statistik Spasial:** Global Moran's I jarak transit = `0.6871` (*p* = `0.001`), RTH = `0.3723` (*p* = `0.001`).
3. **GeoAI Clustering:** `log1p + StandardScaler` + K-Means (`k=4`) menghasilkan 4 profil: *Transit Desert & Rentan Hujan* (224), *Permukiman Padat Minim RTH* (321), *Pusat Transit & Aktivitas Padat* (205), *Zona Terlayani & Relatif Hijau* (125).
4. **Model ML 1 — Regresi Defisit Transit (`5-Fold Spatial Block CV`):**
   - Target: `transit_count`. Fitur: populasi, POI, jarak rel, RTH, air, dan *spatial lag* (tanpa `lat/lon`).
   - Terbaik: **Random Forest** (`RMSE = 5.007`, `MAE = 3.945`, `R² = 0.2286`). Residual `transit_deficit = predicted_ideal_transit - transit_count` dipakai untuk rekomendasi halte baru.
5. **Model ML 2 — Klasifikasi Risiko Banjir (`5-Fold Spatial Block CV`):**
   - Target: `is_flood_prone` (dari hari banjir unik yang sudah dideduplikasi spasial-temporal & dibersihkan dari *fallback centroid*).
   - Fitur **fisik-hidrologis murni** (`elev_mean_m`, `elev_min_m`, `slope_mean_deg`, `dist_to_water_m`, `green_ratio`, `nbr_green_avg`) tanpa `poi_count`/`population` untuk mencegah *reporting bias*.
   - Terbaik: **Random Forest** (`ROC-AUC = 0.6162`, `F1 = 0.6293`). Mengidentifikasi **290 zona risiko tinggi (≥60%)** mencakup **1.863 titik transit** dan **3,96 juta jiwa**.

---

## 5. Konvensi Desain UI & Keamanan (Wajib Dipertahankan)
- **Style:** Mengadopsi `medicalcost-jul` — font **Plus Jakarta Sans**, *toggle* Light/Dark Mode, *Hero Header* ikon SVG gradien, *KPI Cards*, *Status Cards*, *Insight Card*, *Stack Cards*, dan sinkronisasi tema Plotly.
- **Basemap Default:** **`OpenStreetMap`** (dengan opsi `CartoDB positron` dan `CartoDB dark_matter`).
- **Halaman Pertama:** Tab **`Cek Kondisi Alamat`** (geocoding Nominatim + *point-in-polygon* pure Python).
- **Keamanan & Stabilitas:**
  - Semua teks dinamis (Nominatim / input user) wajib melalui `html.escape()`.
  - `app.py` bebas dependensi berat (`gdal`/`geopandas`/`h3`) agar *build* Streamlit Cloud cepat & stabil.
  - Token GitHub hanya dibaca dari Colab Secret `github_token`, tidak pernah dicetak atau disimpan di `.git/config`.
  - Di Colab notebook, *cell* Tahap 6 hanya memvalidasi `app.py` (tidak menimpa) dan *cell* `git push` berada di paling akhir (aman untuk **Run All**).

---

## 6. Roadmap Pengembangan Jakarta Berikutnya
1. **Jarak Jalan Kaki Aktual (*Network Distance*):** Ganti jarak *Euclidean* 500 m dengan rute jaringan jalan aktual (`osmnx.graph_from_bbox` + Dijkstra/isochrone) untuk akurasi akses halte.
2. **Deduplikasi Halte OSM:** Gabungkan titik halte/platform dalam radius 30 m agar halte dua arah tidak terhitung ganda.
3. **Fitur Hidrologis Lanjutan:** Tambahkan *Topographic Wetness Index (TWI)* dan *Flow Accumulation* dari DEM 30m serta poligon RW Rawan Banjir resmi BPBD DKI / Jakarta Satu.
4. **Prediksi Real-Time di Simulator:** Simpan model Random Forest ringan (`joblib`) agar slider RTH pada Simulator langsung memanggil `predict_proba` model banjir Random Forest (bukan hanya persentil kerentanan).
5. **Integrasi Kelurahan/Kecamatan:** Tambahkan batas kelurahan DKI agar hasil `Cek Kondisi Alamat` dan tabel prioritas menampilkan nama kelurahan & kecamatan resmi.
