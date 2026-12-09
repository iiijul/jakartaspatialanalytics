import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import folium
import branca.colormap as cm
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(
    page_title="Jakarta Spatial Analytics — Mobilitas & Ketahanan Hujan",
    page_icon="🗺️",
    layout="wide",
)

DATA_DIR = Path(__file__).parent / "data"

CLUSTER_COLORS = {
    "Transit Desert & Rentan Hujan": "#d73027",
    "Permukiman Padat Minim RTH": "#fc8d59",
    "Pusat Transit & Aktivitas Padat": "#4575b4",
    "Zona Terlayani & Relatif Hijau": "#1a9850",
}

@st.cache_data
def load_data():
    with open(DATA_DIR / "jakarta_h3_results.geojson", "r", encoding="utf-8") as f:
        h3_geojson = json.load(f)
    with open(DATA_DIR / "transit_stations.geojson", "r", encoding="utf-8") as f:
        rail_geojson = json.load(f)
    with open(DATA_DIR / "spatial_stats.json", "r", encoding="utf-8") as f:
        stats = json.load(f)
    df_h3 = pd.DataFrame([feat["properties"] for feat in h3_geojson["features"]])
    df_top10 = pd.read_csv(DATA_DIR / "top10_priority.csv")
    df_cluster = pd.read_csv(DATA_DIR / "cluster_summary.csv")
    return h3_geojson, rail_geojson, stats, df_h3, df_top10, df_cluster

h3_geojson, rail_geojson, stats, df_h3, df_top10, df_cluster = load_data()

# Header
st.title("🗺️ Analisis Mobilitas & Ketahanan Hujan DKI Jakarta")
st.caption(
    "Eksplorasi GeoAI Spasial berbasis Grid Heksagon Uber H3 (Resolusi 8), OpenStreetMap, "
    "Global Moran's I, dan K-Means Spatial Clustering untuk memetakan Transit Desert & kerentanan saat musim hujan."
)

# Sidebar Filters
st.sidebar.header("⚙️ Filter & Kontrol Peta")
kota_options = sorted(df_h3["kota"].unique().tolist())
selected_kota = st.sidebar.multiselect("Kota Administrasi", kota_options, default=kota_options)

cluster_options = list(CLUSTER_COLORS.keys())
selected_clusters = st.sidebar.multiselect("Klaster GeoAI", cluster_options, default=cluster_options)

min_vuln, max_vuln = st.sidebar.slider("Rentang Indeks Kerentanan (0–100)", 0.0, 100.0, (0.0, 100.0), step=1.0)

map_mode = st.sidebar.radio(
    "Mode Pewarnaan Peta H3",
    ["Klaster GeoAI", "Heatmap Kerentanan Mobilitas–Hujan"],
)
show_rail = st.sidebar.checkbox("Tampilkan Stasiun Rel (KRL/MRT/LRT)", value=True)
show_top10 = st.sidebar.checkbox("Tampilkan Pin Top 10 Zona Prioritas", value=True)
basemap = st.sidebar.selectbox("Basemap", ["CartoDB positron", "CartoDB dark_matter", "OpenStreetMap"])

# Filter data
filtered_df = df_h3[
    df_h3["kota"].isin(selected_kota)
    & df_h3["cluster_label"].isin(selected_clusters)
    & df_h3["vulnerability_index"].between(min_vuln, max_vuln)
].copy()

filtered_ids = set(filtered_df["h3_id"])
filtered_geojson = {
    "type": "FeatureCollection",
    "features": [f for f in h3_geojson["features"] if f["properties"]["h3_id"] in filtered_ids],
}

# KPI Row
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Heksagon Terfilter", f"{len(filtered_df):,} / {stats['total_hexagons']}")
k2.metric(
    "Rata-rata Jarak Transit",
    f"{filtered_df['dist_to_transit_m'].mean():.0f} m" if len(filtered_df) else "-",
)
k3.metric(
    "Rata-rata RTH",
    f"{filtered_df['green_ratio'].mean():.2f}%" if len(filtered_df) else "-",
)
k4.metric(
    "Rata-rata Skor Kerentanan",
    f"{filtered_df['vulnerability_index'].mean():.1f}" if len(filtered_df) else "-",
)
k5.metric("Moran's I (Transit)", f"{stats['moran_transit_I']:.3f} (p={stats['moran_transit_p']})")

# Tabs
tab_map, tab_chart, tab_top10, tab_method = st.tabs([
    "🗺️ Peta Interaktif", "📊 Grafik & Profil Klaster", "🚨 Top 10 Zona Prioritas", "📘 Metodologi"
])

with tab_map:
    m = folium.Map(location=[-6.2088, 106.8456], zoom_start=11, tiles=basemap)
    vuln_cmap = cm.LinearColormap(colors=["#1a9850", "#fee08b", "#fc8d59", "#d73027"], vmin=0, vmax=100)

    if map_mode == "Klaster GeoAI":
        style_fn = lambda feat: {
            "fillColor": CLUSTER_COLORS.get(feat["properties"]["cluster_label"], "#888888"),
            "color": "#333333",
            "weight": 0.4,
            "fillOpacity": 0.62,
        }
    else:
        vuln_cmap.caption = "Indeks Kerentanan Mobilitas & Ketahanan Hujan (0–100)"
        vuln_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": vuln_cmap(feat["properties"]["vulnerability_index"]),
            "color": "#222222",
            "weight": 0.3,
            "fillOpacity": 0.68,
        }

    if filtered_geojson["features"]:
        folium.GeoJson(
            filtered_geojson,
            style_function=style_fn,
            tooltip=folium.GeoJsonTooltip(
                fields=["kota", "cluster_label", "vulnerability_index", "dist_to_transit_m", "dist_to_rail_m", "poi_count", "green_ratio", "dist_to_water_m"],
                aliases=["Kota:", "Klaster:", "Skor Kerentanan:", "Jarak Transit (m):", "Jarak Rel (m):", "POI:", "RTH (%):", "Jarak Air (m):"],
                localize=True,
            ),
        ).add_to(m)

    if show_rail:
        for feat in rail_geojson["features"]:
            lon, lat = feat["geometry"]["coordinates"]
            st_name = feat["properties"].get("name") or "Stasiun Rel"
            folium.CircleMarker(
                location=[lat, lon],
                radius=4,
                color="#08306b",
                fill=True,
                fill_color="#2171b5",
                fill_opacity=0.9,
                tooltip=f"Stasiun: {st_name}",
            ).add_to(m)

    if show_top10:
        for _, row in df_top10[df_top10["kota"].isin(selected_kota)].iterrows():
            popup_html = (
                f"<b>#{int(row['rank'])} Prioritas — {row['kota']}</b><br>"
                f"Skor Kerentanan: <b>{row['vulnerability_index']}</b> / 100<br>"
                f"Jarak Transit: {row['dist_to_transit_m']:.0f} m | Rel: {row['dist_to_rail_m']:.0f} m<br>"
                f"POI: {int(row['poi_count'])} | RTH: {row['green_ratio']:.2f}% | Air: {row['dist_to_water_m']:.0f} m<br>"
                f"<i>Rekomendasi: {row['rekomendasi']}</i>"
            )
            folium.Marker(
                location=[row["lat"], row["lon"]],
                popup=folium.Popup(popup_html, max_width=300),
                tooltip=f"Prioritas #{int(row['rank'])} ({row['kota']} — Skor {row['vulnerability_index']})",
                icon=folium.Icon(color="red", icon="exclamation-sign"),
            ).add_to(m)

    st_folium(m, width=None, height=580, returned_objects=[])

    if map_mode == "Klaster GeoAI":
        cols_leg = st.columns(4)
        for idx, (lbl, clr) in enumerate(CLUSTER_COLORS.items()):
            cols_leg[idx].markdown(
                f"<span style='display:inline-block;width:12px;height:12px;background:{clr};border-radius:2px;margin-right:6px;'></span>**{lbl}**",
                unsafe_allow_html=True,
            )

with tab_chart:
    c1, c2 = st.columns(2)
    with c1:
        fig1 = px.box(
            filtered_df, x="kota", y="vulnerability_index", color="kota",
            title="Distribusi Indeks Kerentanan per Kota Administrasi",
            labels={"kota": "Kota", "vulnerability_index": "Skor Kerentanan (0–100)"},
        )
        fig1.update_layout(showlegend=False)
        st.plotly_chart(fig1, use_container_width=True)
    with c2:
        kc = filtered_df.groupby(["kota", "cluster_label"]).size().reset_index(name="jumlah_sel")
        fig2 = px.bar(
            kc, x="kota", y="jumlah_sel", color="cluster_label",
            color_discrete_map=CLUSTER_COLORS,
            title="Komposisi Klaster GeoAI per Kota Administrasi",
            labels={"kota": "Kota", "jumlah_sel": "Jumlah Heksagon", "cluster_label": "Klaster"},
            barmode="stack",
        )
        st.plotly_chart(fig2, use_container_width=True)
    st.subheader("Ringkasan Profil 4 Klaster GeoAI (Seluruh DKI Jakarta)")
    st.dataframe(df_cluster, use_container_width=True, hide_index=True)

with tab_top10:
    st.subheader("Top 10 Zona Prioritas Intervensi Mobilitas & Ketahanan Hujan")
    st.dataframe(df_top10, use_container_width=True, hide_index=True)
    st.download_button(
        "⬇️ Unduh Top 10 Prioritas (CSV)",
        data=df_top10.to_csv(index=False).encode("utf-8"),
        file_name="jakarta_top10_priority.csv",
        mime="text/csv",
    )

with tab_method:
    st.markdown(
        f"""
        ### Ringkasan Metodologi
        - **Unit Spasial:** Grid Heksagon **Uber H3 Resolusi {stats['h3_resolution']}** ({stats['total_hexagons']} sel, ~0,74 km² per sel) untuk 5 Kota Administrasi DKI Jakarta daratan.
        - **Sumber Data:** OpenStreetMap (halte/TransJakarta, stasiun KRL/MRT/LRT, POI aktivitas harian, poligon RTH, dan sungai/kanal/waduk).
        - **Statistik Spasial:** Global Moran's I jarak transit = **{stats['moran_transit_I']}** (*p* = {stats['moran_transit_p']}), RTH = **{stats['moran_green_I']}** (*p* = {stats['moran_green_p']}).
        - **GeoAI Clustering:** K-Means (`k={stats['kmeans_k']}`) dengan transformasi `log1p + StandardScaler` pada fitur lokal dan *spatial lag* 6 heksagon tetangga.
        - **Indeks Kerentanan Mobilitas–Hujan (0–100):** Kesenjangan Transit (35%) + Aktivitas Warga/POI (20%) + Defisit RTH (25%) + Paparan Badan Air (20%).
        """
    )
