# Jakarta & Jabodetabek Spatial Analytics (GeoAI · Uber H3 Res 8)

Monorepo analitik spasial **end-to-end** untuk pemetaan kerentanan banjir, topografi hidrologis Copernicus DEM 30m (*D8 Flow Accumulation*, TWI, TPI), kesenjangan akses transportasi publik, dan simulator intervensi halte baru (*what-if*) pada skala **DKI Jakarta** dan **Aglomerasi Jabodetabek (13 Kota/Kabupaten)**.

## Live Deployments (`iiijul.id`)

| Proyek | Cakupan | Grid H3 Res 8 | Model Terbaik (5-Fold Spatial Block CV) | Live URL |
|---|---|---|---|---|
| **Jakarta Spatial Analytics v2.0** | 5 Kota Adm. DKI Jakarta (652,9 km² · 10,50 jt jiwa) | 875 heksagon | Banjir: Logistic Regression (`ROC-AUC 0,6577`) · Transit: Random Forest (`R² 0,2652`, `RMSE 3,748`) | [iiijul.id/jakarta-spatial-analytics](https://iiijul.id/jakarta-spatial-analytics/) |
| **Jabodetabek Spatial Analytics** | 13 Kota/Kabupaten · 3 Provinsi (6.814,1 km² · 36,24 jt jiwa) | 9.166 heksagon | Banjir: HistGradientBoosting (`ROC-AUC 0,8293`) · Transit: HistGradientBoosting (`R² 0,3240`, `RMSE 1,600`) | [iiijul.id/jabodetabek-spatial-analytics](https://iiijul.id/jabodetabek-spatial-analytics/) |
| **Esai Pendamping** | Catatan metodologi & temuan kebijakan Jakarta Barat | — | — | [Baca di iiijul.id](https://iiijul.id/2026/12/26/jakarta-barat-prioritas-mobilitas-dan-banjir/) |

---

## Struktur Repository

```text
jakartaspatialanalytics/
├── pipeline/
│   ├── build_dki_v2.py                 # Pipeline v2.0 DKI Jakarta (DBSCAN 30m, fractional 500m, D8 TWI/TPI)
│   ├── 01_fetch_jabodetabek.py         # Akuisisi & cache 13 batas wilayah, OSM, Kontur H3, DEM 30m, PetaBencana
│   ├── 02_build_jabodetabek.py         # Pipeline H3 Res 8 Jabodetabek (9.166 sel) + ekspor GeoJSON & og-image
│   └── requirements-pipeline.txt       # Dependensi Python GIS & ML
├── wp-plugins/
│   ├── jakarta-spatial-analytics/      # Standalone WordPress plugin (HTML/CSS/JS + Leaflet Canvas + Chart.js + Nominatim proxy)
│   └── jabodetabek-spatial-analytics/  # Standalone WordPress plugin untuk 13 Kota/Kabupaten
├── scripts/
│   └── package_plugins.sh              # Build ZIP siap upload ke WordPress.com / iiijul.id
├── docs/                               # Dokumentasi PDF, PROJECT_CONTEXT.md, implementation_plan.md
└── streamlit-legacy/                   # Arsip versi awal Streamlit + Google Colab notebook
```

---

## Alur Kerja & Pembaruan

### 1. Memperbarui UI / Copy Web Dashboard
1. Edit file di `wp-plugins/<slug>/assets/` (`index.html`, `styles.css`, atau `app.js`).
2. Naikkan nomor versi di `wp-plugins/<slug>/<slug>.php` (`IIIJUL_JSA_VER` / `IIIJUL_JABO_VER`) serta query `?v=...` di `index.html` untuk *cache-busting*.
3. Jalankan skrip pengemasan:
   ```bash
   chmod +x scripts/package_plugins.sh
   ./scripts/package_plugins.sh
   ```
4. Upload ZIP hasil build di `dist/*.zip` ke **iiijul.id** (WordPress Plugins → Upload Plugin → Replace current with uploaded) lalu commit perubahan ke GitHub.

### 2. Memperbarui Data Secara Berkala (OSM, Kontur, DEM, PetaBencana)
1. Siapkan environment Python lokal:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r pipeline/requirements-pipeline.txt
   ```
2. Jalankan pipeline (data mentah besar disimpan di `pipeline/data_jabodetabek/` dan otomatis diabaikan oleh `.gitignore`):
   ```bash
   python pipeline/01_fetch_jabodetabek.py
   python pipeline/02_build_jabodetabek.py
   ```
3. Jalankan `./scripts/package_plugins.sh`, upload ZIP terbaru ke `iiijul.id`, dan `git push` ke GitHub.

---

## Sumber Data Terbuka & Atribusi
- **OpenStreetMap & Nominatim** (&copy; OpenStreetMap contributors, ODbL)
- **Kontur Population H3 (2023)** (CC BY 4.0)
- **Copernicus DEM GLO-30m** (AWS Open Data, tile `S07_E106` & `S07_E107`)
- **PetaBencana.id Archive (2023–2026)** (`ID-JK`, `ID-JB`, `ID-BT`)
- **Uber H3** (Apache 2.0)
