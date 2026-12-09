# Jakarta Spatial Analytics — Mobilitas & Ketahanan Hujan (GeoAI + H3)

Dashboard analitik spasial interaktif untuk memetakan **Transit Desert** (kesenjangan akses transportasi publik) sekaligus **kerentanan musim hujan** (defisit Ruang Terbuka Hijau & kedekatan badan air) di 5 Kota Administrasi DKI Jakarta daratan.

## Fitur Utama
- **Spatial Indexing Uber H3 (Resolusi 8):** 875 sel heksagon seragam (~0,74 km²/sel).
- **Data Publik OpenStreetMap:** Halte bus/TransJakarta, stasiun rel KRL/MRT/LRT, POI fasilitas harian, poligon RTH, serta sungai/kanal/waduk.
- **Statistik Spasial & GeoAI:** Uji autokorelasi spasial (*Global Moran's I*), *Spatial Clustering* (K-Means + *spatial lag*), dan Indeks Kerentanan Mobilitas–Hujan (0–100).
- **Dashboard Interaktif Streamlit:** Filter per kota & klaster, peta multi-mode `streamlit-folium`, grafik Plotly, dan tabel Top 10 Zona Prioritas.

## Menjalankan Lokal / Deploy ke Streamlit Community Cloud
```bash
pip install -r requirements.txt
streamlit run app.py
```
Atau langsung deploy dari GitHub melalui [share.streamlit.io](https://share.streamlit.io) dengan menunjuk file utama `app.py`.
