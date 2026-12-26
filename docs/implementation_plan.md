# Rencana Implementasi: Analisis Mobilitas & Ketahanan Hujan DKI Jakarta (GeoAI + Peta Interaktif)

## Tujuan Proyek

Membangun notebook eksplorasi analisis spasial *end-to-end* di Google Colab yang menggabungkan **GeoAI / Machine Learning Spasial** dan **Visualisasi Peta Interaktif** untuk menjawab persoalan riil di DKI Jakarta:

1. **Mengidentifikasi *"Transit Desert"*** — zona perkotaan di Jakarta yang memiliki aktivitas warga namun jauh dari akses transportasi publik (TransJakarta, KRL, MRT, LRT).
2. **Mengintegrasikan konteks musim hujan** — mengidentifikasi zona yang selain minim akses transportasi publik, juga memiliki proporsi Ruang Terbuka Hijau (RTH)/area resapan rendah serta berdekatan dengan sungai/kanal/badan air sehingga lebih rentan terdampak genangan dan kemacetan saat hujan deras.
3. **Menghasilkan peta interaktif & rekomendasi prioritas** — menampilkan hasil klastering ML dan **Top 10 Zona Prioritas Intervensi** di peta interaktif langsung di Colab, lengkap dengan penjelasan konsep pada setiap langkahnya.

---

## Arsitektur Pipeline Spasial

```mermaid
flowchart LR
    A["OpenStreetMap API (osmnx)"] --> B["Cache Google Drive (/content/drive/MyDrive/analysisspatial/data_jakarta)"]
    B --> C["Spatial Indexing: Grid Heksagon H3 (Res 8)"]
    C --> D["Feature Engineering (CRS UTM 48S + Spatial Lag)"]
    D --> E["Statistik Spasial (Moran's I)"]
    D --> F["GeoAI Clustering (K-Means) & Vulnerability Score"]
    E --> G["Peta Interaktif Multi-Layer (Folium) & Grafik Profil"]
    F --> G
    G --> H["Export Data Ringan + app.py (Streamlit)"]
    H --> I["Git Push via Colab Secret ke GitHub"]
    I --> J["Deploy & Preview di Streamlit Community Cloud"]
```

---

## Hal yang Perlu Ditinjau Pengguna

> [!IMPORTANT]
> **Cakupan Wilayah & Resolusi Grid:** Secara default, rencana ini menggunakan **5 Kota Administrasi DKI Jakarta (daratan)** — Jakarta Pusat, Utara, Barat, Selatan, dan Timur (tidak termasuk Kepulauan Seribu agar fokus pada jaringan transportasi darat) — dengan **Grid Heksagon H3 Resolusi 8** (luas ~0,74 km² per heksagon, jarak antar pusat ~0,9 km atau setara ±10 menit jalan kaki).

> [!NOTE]
> **Kecepatan Unduh Data OpenStreetMap:** Pengambilan data OSM untuk seluruh daratan DKI Jakarta membutuhkan sekitar 1–2 menit pada eksekusi pertama. Seluruh hasil unduhan akan otomatis disimpan (*cache*) ke Google Drive di `/content/drive/MyDrive/analysisspatial/data_jakarta/` agar eksekusi ulang *cell* analisis berjalan instan.

---

## Pertanyaan Terbuka (Opsional)

> [!TIP]
> Rencana ini sudah siap langsung dieksekusi. Mohon konfirmasi 1 hal penting sebelum kita mulai:
> 1. **Nama key di Colab Secrets:** Apa nama persis *secret* GitHub token yang kamu simpan di panel **Secrets (🔑)** Google Colab (mis. `GITHUB_TOKEN`, `GH_TOKEN`, atau nama lain)? Pastikan juga *toggle* **Notebook access** untuk *secret* tersebut sudah diaktifkan.
> 2. *(Opsional)* Cakupan wilayah tetap **seluruh 5 Kota Administrasi DKI Jakarta** (H3 Res 8) dan visualisasi **Folium + Plotly** sesuai *default*.

---

## Rencana Perubahan (Struktur Notebook Colab)

Seluruh implementasi dilakukan langsung pada **live Colab notebook** yang sedang terbuka (saat ini kosong) dengan pola berpasangan: **Markdown Cell (penjelasan konsep & tujuan langkah)** diikuti **Code Cell (implementasi & output)**.

### Tahap 1 — Persiapan Environment & Utilitas
- **[NEW] Text & Code Cell — Instalasi Pustaka:** Memasang `h3` dan `osmnx` (pustaka lain seperti `geopandas`, `shapely`, `folium`, `scikit-learn`, `libpysal`, `esda`, `plotly` sudah terpasang di *runtime*).
- **[NEW] Code Cell — Import & Konfigurasi:** Menyiapkan konstanta CRS (`EPSG:4326` untuk tampilan peta/OSM dan `EPSG:32748` / UTM Zone 48S untuk perhitungan jarak meter & luas m² yang akurat) serta direktori output Google Drive `/content/drive/MyDrive/analysisspatial/`.

---

### Tahap 2 — Akuisisi Data Publik Jakarta (OpenStreetMap)
- **[NEW] Text & Code Cell — Batas Wilayah DKI Jakarta Daratan:** Mengambil poligon batas 5 Kota Administrasi DKI Jakarta via `osmnx.geocode_to_gdf` dan menggabungkannya menjadi satu area studi.
- **[NEW] Text & Code Cell — Unduh Layer Spasial (dengan Caching):**
  - **Transportasi Publik:** Halte bus/TransJakarta (`highway=bus_stop`, `public_transport=platform/station`) dan stasiun rel KRL/MRT/LRT (`railway=station/halt/subway_entrance`).
  - **Aktivitas & Fasilitas Harian (POI):** Sekolah, fasilitas kesehatan, pasar/toko utama, perkantoran (`amenity`, `office`, `shop`).
  - **Konteks Musim Hujan & Resapan:** Poligon Ruang Terbuka Hijau/taman/rumput (`leisure=park/garden`, `landuse=grass/forest/recreation_ground`) dan badan air/sungai/kanal (`natural=water`, `waterway=river/canal/stream`).
  - Menyimpan semua layer ke `/content/drive/MyDrive/analysisspatial/data_jakarta/*.gpkg` dan mencetak ringkasan jumlah fitur tiap layer.

---

### Tahap 3 — Spatial Indexing dengan Uber H3 & Feature Engineering
- **[NEW] Text & Code Cell — Pembuatan Grid Heksagon H3 (Resolusi 8):** Memecah poligon DKI Jakarta menjadi ~850–950 sel heksagon H3 dan mengonversinya menjadi `GeoDataFrame`.
- **[NEW] Text & Code Cell — Ekstraksi Fitur Spasial per Heksagon (dalam `EPSG:32748`):**
  - `transit_count`: jumlah titik transportasi publik di dalam heksagon.
  - `dist_to_transit_m`: jarak terdekat (meter) dari pusat heksagon ke halte/stasiun terdekat.
  - `dist_to_rail_m`: jarak terdekat (meter) ke stasiun rel (KRL/MRT/LRT).
  - `poi_count`: jumlah POI/fasilitas harian sebagai proksi kepadatan aktivitas.
  - `green_ratio`: persentase luas RTH/area resapan terhadap luas heksagon.
  - `dist_to_water_m`: jarak terdekat (meter) ke sungai/kanal/badan air.
  - **Spatial Lag Features** (menggunakan tetangga H3 `h3.grid_disk(cell, 1)`): rata-rata `transit_count` dan `green_ratio` di 6 heksagon sekitar agar model ML mempertimbangkan konteks lingkungan sekitar (*spatial awareness*).

---

### Tahap 4 — Analisis Statistik Spasial & GeoAI (Machine Learning)
- **[NEW] Text & Code Cell — Uji Autokorelasi Spasial (Global Moran's I):** Menggunakan `libpysal` & `esda.Moran` untuk memverifikasi secara statistik apakah akses transportasi dan proporsi RTH di Jakarta membentuk pola klaster yang signifikan (*p-value* < 0.05).
- **[NEW] Text & Code Cell — Spatial Clustering (K-Means + Evaluasi Silhouette):**
  - Standardisasi fitur (`RobustScaler`/`StandardScaler`) dan pemilihan jumlah klaster optimal ($k \in [3..6]$) berdasarkan *Silhouette Score*.
  - Penamaan klaster secara otomatis berdasarkan karakteristik centroid (mis. *Transit Hub Padat*, *Terlayani & Cukup Hijau*, *Transit Desert Padat*, *Zona Rentan Hujan & Minim Akses*, dll.).
- **[NEW] Text & Code Cell — Perhitungan Indeks Kerentanan Mobilitas–Hujan & Top 10 Prioritas:**
  - Menyusun skor komposit terukur (`vulnerability_index` skala 0–100) dari kombinasi keterpencilan transit, kepadatan aktivitas, defisit RTH, dan kedekatan ke badan air.
  - Menampilkan tabel **Top 10 Zona Prioritas** beserta koordinat, kota administrasi, dan rekomendasi intervensi singkat.

---

### Tahap 5 — Visualisasi Profil & Peta Interaktif Multi-Layer
- **[NEW] Text & Code Cell — Visualisasi Profil Klaster (Plotly/Seaborn):** Grafik perbandingan karakteristik tiap klaster (jarak transit, POI, RTH, jarak badan air) agar hasil ML mudah dipahami.
- **[NEW] Text & Code Cell — Peta Interaktif Multi-Layer DKI Jakarta (Folium):**
  - **Layer 1:** Klaster GeoAI H3 (warna kategorikal + *tooltip* lengkap saat *hover*).
  - **Layer 2:** *Heatmap* Indeks Kerentanan Mobilitas–Hujan (gradasi warna dari aman hingga prioritas tinggi).
  - **Layer 3:** Titik Stasiun KRL/MRT/LRT & *Marker* **Top 10 Zona Prioritas** dengan *popup* detail rekomendasi.
  - Dilengkapi kontrol `LayerControl` dan legenda interaktif, serta diekspor juga ke `/content/drive/MyDrive/analysisspatial/peta_mobilitas_hujan_jakarta.html` (beserta CSV Top 10 Zona Prioritas & GeoPackage hasil H3) agar mudah dilihat dan dibagikan.

---

### Tahap 6 — Packaging Dashboard Streamlit & Deployment via GitHub (`iiijul/jakartaspatialanalytics`)
Agar aplikasi di Streamlit Community Cloud berjalan **cepat, stabil, dan bebas *timeout* Overpass API**, notebook Colab mengekspor dataset hasil olahan yang ringan ke folder `data/` lalu mem-push aplikasi Streamlit ke repository `https://github.com/iiijul/jakartaspatialanalytics`.

- **[NEW] Struktur Repository GitHub (`jakartaspatialanalytics/`):**
  ```text
  jakartaspatialanalytics/
  ├── app.py                        # Dashboard interaktif Streamlit
  ├── requirements.txt              # Dependensi ringan (streamlit, folium, streamlit-folium, geopandas, plotly, pandas)
  ├── README.md                     # Dokumentasi proyek, metodologi, & panduan preview
  ├── implementation_plan.md        # Salinan rencana implementasi
  └── data/
      ├── jakarta_h3_results.geojson  # Grid H3 + fitur + label klaster + skor kerentanan (ringan < 2 MB)
      ├── transit_stations.geojson    # Titik stasiun KRL/MRT/LRT
      ├── top10_priority.csv          # Tabel Top 10 Zona Prioritas Intervensi
      ├── cluster_summary.csv         # Ringkasan profil tiap klaster GeoAI
      └── spatial_stats.json          # Hasil uji Moran's I, Silhouette Score, & metadata
  ```
- **[NEW] Fitur Dashboard Streamlit (`app.py`):**
  - **Sidebar Filter:** Filter berdasarkan **Kota Administrasi** DKI Jakarta, **Klaster GeoAI**, mode peta (*Klaster GeoAI* vs *Heatmap Kerentanan Mobilitas–Hujan*), dan *slider* ambang indeks kerentanan.
  - **KPI Cards:** Total sel H3 terfilter, rata-rata jarak ke transit, rata-rata proporsi RTH, dan statistik spasial (*Moran's I*).
  - **Peta Interaktif (`streamlit-folium`):** Peta H3 interaktif dengan *tooltip* metrik lengkap + *toggle* layer stasiun rel & *marker* Top 10 Zona Prioritas.
  - **Tab Analitik & Data:** Grafik interaktif Plotly (profil klaster & perbandingan per kota administrasi) + tabel Top 10 Zona Prioritas dengan tombol *Download CSV*.
- **[NEW] Text & Code Cell — Push Aman ke GitHub via Colab Secrets:**
  - Membaca GitHub Personal Access Token melalui `google.colab.userdata.get("<NAMA_SECRET>")` tanpa mencetak *token* ke output dan tanpa menyimpan *token* secara permanen di `.git/config`.
  - Melakukan *clone* repository `https://github.com/iiijul/jakartaspatialanalytics`, menyalin seluruh file di atas, membuat *commit*, dan `git push origin main`.
  - Menyimpan salinan *mirror* juga di `/content/drive/MyDrive/analysisspatial/repo_export/`.
- **Langkah Preview di Streamlit Community Cloud (oleh Pengguna):**
  1. Buka `https://share.streamlit.io` dan login dengan akun GitHub `iiijul`.
  2. Klik **Create app** → pilih repository **`iiijul/jakartaspatialanalytics`**, branch **`main`**, main file **`app.py`**.
  3. Klik **Deploy!** — dashboard langsung aktif dan dapat dibuka via URL publik Streamlit.

---

## Rencana Verifikasi

### Verifikasi Otomatis (Eksekusi Sel di Colab)
1. Menjalankan setiap *code cell* satu per satu melalui `run_code_cell` dan memastikan seluruh *cell* berstatus hijau tanpa *error*.
2. Validasi kuantitatif di dalam *cell*:
   - Jumlah heksagon H3 > 500 sel dan seluruhnya berada di dalam batas DKI Jakarta daratan.
   - Tidak ada nilai `NaN` atau `inf` pada matriks fitur ML sebelum *clustering*.
   - Nilai *Moran's I* dan *Silhouette Score* tercetak jelas dan valid secara numerik.
   - File peta HTML `/content/drive/MyDrive/analysisspatial/peta_mobilitas_hujan_jakarta.html` berhasil terbuat dengan ukuran > 0 byte.
   - Verifikasi sintaks `app.py` (`python3 -m py_compile app.py`), validasi seluruh file di folder `data/` tidak kosong, serta konfirmasi `git push` ke `iiijul/jakartaspatialanalytics` berhasil (exit code 0).

### Verifikasi Manual (Oleh Pengguna di Browser Colab & Streamlit)
1. Memeriksa tampilan peta interaktif Folium langsung di *output cell* Colab: menguji *zoom/pan*, *hover tooltip* pada heksagon H3, serta tombol pergantian layer (`LayerControl`).
2. Meninjau apakah lokasi **Top 10 Zona Prioritas** pada peta masuk akal secara konteks nyata Jakarta.
3. Membuka repository `https://github.com/iiijul/jakartaspatialanalytics` dan melakukan *deploy* di Streamlit Community Cloud (`share.streamlit.io`) untuk memverifikasi *preview* dashboard interaktif.
