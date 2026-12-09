# Jakarta Spatial Analytics — Mobilitas, Populasi, & Risiko Banjir (GeoAI + Uber H3)

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://jakartaspatialanalytics-jul.streamlit.app/)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/iiijul/jakartaspatialanalytics/blob/main/jakarta_spatial_analytics.ipynb)

- **Live Demo (Streamlit):** https://jakartaspatialanalytics-jul.streamlit.app/
- **Repository GitHub:** https://github.com/iiijul/jakartaspatialanalytics
- **Notebook Google Colab:** [jakarta_spatial_analytics.ipynb](https://colab.research.google.com/github/iiijul/jakartaspatialanalytics/blob/main/jakarta_spatial_analytics.ipynb)
- **Dokumentasi Proyek (PDF):** [Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf](Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf)

---

## Tentang Proyek
Dashboard analitik spasial interaktif untuk memetakan akses transportasi publik, kepadatan penduduk, topografi tanah, dan risiko banjir di 5 Kota Administrasi DKI Jakarta daratan (**652,9 km²**, **875 sel Uber H3 Resolusi 8**).

### Fitur Utama
- **Cek Kondisi Alamat (Halaman Utama):** Ketik alamat/kawasan di Jakarta untuk melihat elevasi tanah (DEM 30m), probabilitas & riwayat banjir, jarak halte & stasiun rel terdekat, proporsi RTH, serta rekomendasi lokasi.
- **Peta Interaktif 6 Lapisan (Default OpenStreetMap):** Probabilitas Banjir ML, Elevasi DEM 30m, Klaster GeoAI, Defisit Halte ML, Kepadatan Populasi Kontur H3, dan Indeks Kerentanan.
- **Simulator Halte Baru (What-If):** Simulasi penambahan halte/rute pengumpan dan RTH pada 15 zona prioritas dengan perhitungan ulang persentil eksak.
- **Dual Supervised Spatial ML (5-Fold Spatial Block CV):** Benchmark 4 model Regresi Defisit Transit dan 4 model Klasifikasi Risiko Banjir berbasis fitur fisik-hidrologis murni.

---

## Sumber Data Terbuka
- **OpenStreetMap & Nominatim** (© OpenStreetMap contributors, ODbL)
- **Kontur Population H3 2023** (CC BY 4.0)
- **Copernicus DEM GLO-30m** (Copernicus Programme / AWS Open Data)
- **PetaBencana.id** (Arsip laporan banjir DKI Jakarta 2023–2026)

## Menjalankan Lokal
```bash
pip install -r requirements.txt
streamlit run app.py
```
