import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import folium
import branca.colormap as cm
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(
    page_title="Jakarta Spatial Analytics — Mobilitas, Populasi & GeoAI",
    page_icon=":material/map:",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_DIR = Path(__file__).parent / "data"
REPO_URL = "https://github.com/iiijul/jakartaspatialanalytics"
FONT_STACK = "'Plus Jakarta Sans', 'Helvetica Neue', Helvetica, Arial, sans-serif"

CLUSTER_COLORS = {
    "Transit Desert & Rentan Hujan": "#DC2626",
    "Permukiman Padat Minim RTH": "#D97706",
    "Pusat Transit & Aktivitas Padat": "#2563EB",
    "Zona Terlayani & Relatif Hijau": "#059669",
}


# --- THEME PALETTE & CSS (adapted from medicalcost-jul) ---
def get_theme(dark_mode: bool) -> dict:
    if dark_mode:
        return {
            "bg": "#0B1120",
            "surface": "#111827",
            "surface_alt": "#1E293B",
            "sidebar_bg": "#0F172A",
            "border": "#263244",
            "text": "#F8FAFC",
            "muted": "#94A3B8",
            "accent": "#38BDF8",
            "accent_bg": "#0C4A6E",
            "accent_soft": "rgba(56, 189, 248, 0.16)",
            "low": "#34D399",
            "low_bg": "rgba(52, 211, 153, 0.16)",
            "warn": "#FBBF24",
            "warn_bg": "rgba(251, 191, 36, 0.16)",
            "high": "#F87171",
            "high_bg": "rgba(248, 113, 113, 0.16)",
            "grid": "rgba(148, 163, 184, 0.14)",
            "plotly_template": "plotly_dark",
        }
    return {
        "bg": "#F8FAFC",
        "surface": "#FFFFFF",
        "surface_alt": "#F1F5F9",
        "sidebar_bg": "#FFFFFF",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "accent": "#2563EB",
        "accent_bg": "#EFF6FF",
        "accent_soft": "rgba(37, 99, 235, 0.12)",
        "low": "#059669",
        "low_bg": "rgba(5, 150, 105, 0.12)",
        "warn": "#D97706",
        "warn_bg": "rgba(217, 119, 6, 0.12)",
        "high": "#DC2626",
        "high_bg": "rgba(220, 38, 38, 0.10)",
        "grid": "rgba(15, 23, 42, 0.08)",
        "plotly_template": "plotly_white",
    }


def inject_css(t: dict):
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        :root {{
            --primary-color: {t['accent']};
            --background-color: {t['bg']};
            --secondary-background-color: {t['surface']};
            --text-color: {t['text']};
        }}

        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stSidebar"],
        button, input, select, textarea {{
            font-family: {FONT_STACK} !important;
        }}
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            background-color: {t['bg']} !important;
            color: {t['text']} !important;
        }}
        [data-testid="stHeader"] {{
            background-color: {t['bg']} !important;
            color: {t['text']} !important;
        }}
        [data-testid="stHeader"] svg, [data-testid="stExpander"] summary svg {{
            fill: {t['text']} !important;
            color: {t['text']} !important;
        }}
        [data-testid="stSidebar"], [data-testid="stSidebar"] > div {{
            background-color: {t['sidebar_bg']} !important;
            border-right: 1px solid {t['border']} !important;
        }}
        h1, h2, h3, h4, h5, h6 {{
            font-family: {FONT_STACK} !important;
            color: {t['text']} !important;
            letter-spacing: -0.02em;
        }}
        p, li, label, strong, b, em,
        [data-testid="stMarkdownContainer"],
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li,
        [data-testid="stWidgetLabel"] p,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] .stMarkdown span {{
            color: {t['text']} !important;
        }}
        [data-testid="stCaptionContainer"] p, .stCaption {{
            color: {t['muted']} !important;
        }}
        a {{
            color: {t['accent']} !important;
        }}

        .hero-wrap {{
            display: flex;
            align-items: center;
            gap: 16px;
            margin-bottom: 14px;
        }}
        .hero-icon {{
            width: 50px;
            height: 50px;
            border-radius: 14px;
            background: linear-gradient(135deg, {t['accent']}, {t['low']});
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            box-shadow: 0 6px 16px {t['accent_soft']};
        }}
        .hero-title {{
            font-size: 1.9rem;
            font-weight: 800;
            line-height: 1.15;
            color: {t['text']} !important;
            margin: 0;
            letter-spacing: -0.03em;
        }}
        .hero-sub {{
            font-size: 0.92rem;
            color: {t['muted']} !important;
            margin: 4px 0 0 0;
        }}

        [data-testid="stMetric"] {{
            background-color: {t['surface']} !important;
            border: 1px solid {t['border']} !important;
            border-radius: 14px !important;
            padding: 16px 20px !important;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
            transition: transform 0.15s ease, border-color 0.15s ease;
        }}
        [data-testid="stMetric"]:hover {{
            border-color: {t['accent']} !important;
            transform: translateY(-1px);
        }}
        [data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] div {{
            color: {t['muted']} !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
        }}
        [data-testid="stMetricValue"], [data-testid="stMetricValue"] > div {{
            color: {t['text']} !important;
            font-weight: 700 !important;
            font-size: 1.48rem !important;
        }}

        .stTabs [data-baseweb="tab-list"] {{
            gap: 8px;
            border-bottom: 1px solid {t['border']};
            padding-bottom: 4px;
            background-color: transparent !important;
        }}
        .stTabs [data-baseweb="tab"] {{
            background-color: transparent !important;
            border-radius: 10px 10px 0 0 !important;
            padding: 10px 16px !important;
        }}
        .stTabs [data-baseweb="tab"] p, .stTabs [data-baseweb="tab"] span {{
            color: {t['muted']} !important;
            font-weight: 600 !important;
        }}
        .stTabs [aria-selected="true"] {{
            border-bottom: 2.5px solid {t['accent']} !important;
        }}
        .stTabs [aria-selected="true"] p, .stTabs [aria-selected="true"] span {{
            color: {t['accent']} !important;
        }}

        [data-baseweb="select"] > div, [data-baseweb="input"] > div {{
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border-color: {t['border']} !important;
            border-radius: 10px !important;
        }}
        [data-baseweb="popover"], [data-baseweb="menu"], ul[role="listbox"] {{
            background-color: {t['surface']} !important;
            border: 1px solid {t['border']} !important;
        }}
        li[role="option"], li[role="option"] * {{
            color: {t['text']} !important;
            background-color: {t['surface']} !important;
        }}
        li[role="option"]:hover, li[role="option"][aria-selected="true"] {{
            background-color: {t['surface_alt']} !important;
        }}
        [data-baseweb="tag"] {{
            background-color: {t['accent_bg']} !important;
            border: 1px solid {t['accent']} !important;
        }}
        [data-baseweb="tag"] span {{
            color: {t['text']} !important;
        }}
        .stButton > button, .stDownloadButton > button, .stLinkButton > a {{
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border: 1px solid {t['border']} !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover, .stLinkButton > a:hover {{
            border-color: {t['accent']} !important;
            background-color: {t['accent_bg']} !important;
        }}

        .insight-card {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-left: 4px solid {t['accent']};
            border-radius: 12px;
            padding: 16px 20px;
            margin: 12px 0 18px 0;
            color: {t['text']};
        }}
        .insight-card li {{
            margin-bottom: 6px;
            line-height: 1.6;
            color: {t['text']} !important;
        }}
        .status-card {{
            border-radius: 14px;
            padding: 16px 20px;
            min-height: 106px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
        }}
        .status-card.low {{ background-color: {t['low_bg']}; border: 1px solid {t['low']}; }}
        .status-card.warn {{ background-color: {t['warn_bg']}; border: 1px solid {t['warn']}; }}
        .status-card.high {{ background-color: {t['high_bg']}; border: 1px solid {t['high']}; }}
        .status-label {{ font-size: 0.84rem; font-weight: 600; color: {t['muted']} !important; margin-bottom: 4px; }}
        .status-value-low {{ font-size: 1.45rem; font-weight: 800; color: {t['low']} !important; }}
        .status-value-warn {{ font-size: 1.45rem; font-weight: 800; color: {t['warn']} !important; }}
        .status-value-high {{ font-size: 1.45rem; font-weight: 800; color: {t['high']} !important; }}
        .status-hint {{ font-size: 0.78rem; color: {t['muted']} !important; margin-top: 4px; }}

        .stack-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 12px;
            margin: 12px 0 18px 0;
        }}
        .stack-card {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 12px;
            padding: 14px 16px;
        }}
        .stack-cat {{
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {t['accent']} !important;
            margin-bottom: 4px;
        }}
        .stack-name {{
            font-size: 0.98rem;
            font-weight: 700;
            color: {t['text']} !important;
            margin-bottom: 3px;
        }}
        .stack-desc {{
            font-size: 0.82rem;
            color: {t['muted']} !important;
            line-height: 1.45;
        }}
        .legend-pill {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 10px;
            padding: 8px 12px;
            font-size: 0.83rem;
            font-weight: 600;
            color: {t['text']};
            width: 100%;
        }}
        .legend-dot {{
            width: 12px;
            height: 12px;
            border-radius: 3px;
            flex-shrink: 0;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_plotly(fig, t: dict, height: int = 410):
    fig.update_layout(
        template=t["plotly_template"],
        font=dict(family=FONT_STACK, color=t["text"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=dict(l=20, r=20, t=54, b=20),
    )
    fig.update_xaxes(gridcolor=t["grid"], zeroline=False)
    fig.update_yaxes(gridcolor=t["grid"], zeroline=False)
    return fig


@st.cache_data
def load_data():
    with open(DATA_DIR / "jakarta_h3_results.geojson", "r", encoding="utf-8") as f:
        h3_geojson = json.load(f)
    with open(DATA_DIR / "transit_stations.geojson", "r", encoding="utf-8") as f:
        rail_geojson = json.load(f)
    with open(DATA_DIR / "spatial_stats.json", "r", encoding="utf-8") as f:
        stats = json.load(f)
    with open(DATA_DIR / "model_benchmark.json", "r", encoding="utf-8") as f:
        benchmark = json.load(f)
    df_h3 = pd.DataFrame([feat["properties"] for feat in h3_geojson["features"]])
    df_top10 = pd.read_csv(DATA_DIR / "top10_priority.csv")
    df_cluster = pd.read_csv(DATA_DIR / "cluster_summary.csv")
    df_fi = pd.read_csv(DATA_DIR / "feature_importance.csv")
    df_sim = pd.read_csv(DATA_DIR / "top15_deficit_simulator.csv")
    return h3_geojson, rail_geojson, stats, benchmark, df_h3, df_top10, df_cluster, df_fi, df_sim


(
    h3_geojson, rail_geojson, stats, benchmark,
    df_h3, df_top10, df_cluster, df_fi, df_sim
) = load_data()

# --- SIDEBAR ---
with st.sidebar:
    st.markdown("### Tampilan & Filter")
    dark_mode = st.toggle("Mode Gelap (Dark Mode)", value=False)
    theme = get_theme(dark_mode)
    inject_css(theme)

    st.divider()
    kota_options = sorted(df_h3["kota"].unique().tolist())
    selected_kota = st.multiselect("Kota Administrasi", kota_options, default=kota_options)

    cluster_options = list(CLUSTER_COLORS.keys())
    selected_clusters = st.multiselect("Klaster GeoAI", cluster_options, default=cluster_options)

    min_vuln, max_vuln = st.slider(
        "Rentang Indeks Kerentanan (0–100)", 0.0, 100.0, (0.0, 100.0), step=1.0
    )

    st.divider()
    st.markdown("### Kontrol Peta")
    map_mode = st.radio(
        "Mode Pewarnaan H3",
        [
            "Klaster GeoAI",
            "Defisit Transit (Prediksi ML)",
            "Kepadatan Populasi (Kontur H3)",
            "Heatmap Kerentanan Mobilitas–Hujan",
        ],
    )
    basemap = st.selectbox(
        "Basemap",
        ["OpenStreetMap", "CartoDB positron", "CartoDB dark_matter"],
        index=0,
    )
    show_rail = st.checkbox("Tampilkan Stasiun Rel (KRL/MRT/LRT)", value=True)
    show_top10 = st.checkbox("Tampilkan Pin Top 10 Zona Prioritas", value=True)

    st.divider()
    st.link_button("Buka Repository GitHub", REPO_URL, use_container_width=True)

# --- HERO HEADER ---
st.markdown(
    """
    <div class="hero-wrap">
        <div class="hero-icon">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"></polygon>
                <line x1="8" y1="2" x2="8" y2="18"></line>
                <line x1="16" y1="6" x2="16" y2="22"></line>
            </svg>
        </div>
        <div>
            <h1 class="hero-title">Jakarta Spatial Analytics &amp; GeoAI</h1>
            <p class="hero-sub">Pemetaan Transit Desert, Populasi Kontur H3 (2023), Prediksi Defisit Halte (Spatial ML), &amp; Simulator Intervensi DKI Jakarta</p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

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

# --- KPI ROW ---
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Penduduk Terfilter", f"{int(filtered_df['population'].sum()):,}")
k2.metric(
    "Warga >500m dari Halte",
    f"{int(filtered_df['underserved_pop'].sum()):,}",
)
k3.metric(
    "Rata-rata Jarak Transit",
    f"{filtered_df['dist_to_transit_m'].mean():.0f} m" if len(filtered_df) else "-",
)
k4.metric(
    "Rata-rata Proporsi RTH",
    f"{filtered_df['green_ratio'].mean():.2f}%" if len(filtered_df) else "-",
)
k5.metric("Best ML Model (Spatial CV)", f"{stats.get('best_ml_model', 'Random Forest')}")

# --- TABS ---
tab_map, tab_sim, tab_ml, tab_chart, tab_method = st.tabs([
    "Peta Interaktif",
    "Simulator Halte Baru (What-If)",
    "Model ML & Benchmark",
    "Grafik & Top 10 Prioritas",
    "Metodologi & Stack",
])

with tab_map:
    m = folium.Map(location=[-6.2088, 106.8456], zoom_start=11, tiles=basemap)

    if map_mode == "Klaster GeoAI":
        style_fn = lambda feat: {
            "fillColor": CLUSTER_COLORS.get(feat["properties"]["cluster_label"], "#64748B"),
            "color": "#1E293B",
            "weight": 0.45,
            "fillOpacity": 0.56,
        }
    elif map_mode == "Defisit Transit (Prediksi ML)":
        def_cmap = cm.LinearColormap(colors=["#059669", "#F8FAFC", "#FBBF24", "#DC2626"], vmin=-6, vmax=10)
        def_cmap.caption = "Defisit Transit = Prediksi Ideal ML - Fakta Lapangan (Merah = Sangat Kurang Halte)"
        def_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": def_cmap(max(-6, min(10, feat["properties"]["transit_deficit"]))),
            "color": "#1E293B",
            "weight": 0.35,
            "fillOpacity": 0.64,
        }
    elif map_mode == "Kepadatan Populasi (Kontur H3)":
        pop_max = max(35000, int(df_h3["population"].quantile(0.98)))
        pop_cmap = cm.LinearColormap(colors=["#EFF6FF", "#60A5FA", "#2563EB", "#1E3A8A"], vmin=0, vmax=pop_max)
        pop_cmap.caption = "Jumlah Penduduk per Heksagon H3 Res 8 (~0,74 km²)"
        pop_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": pop_cmap(min(pop_max, feat["properties"]["population"])),
            "color": "#1E293B",
            "weight": 0.35,
            "fillOpacity": 0.64,
        }
    else:
        vuln_cmap = cm.LinearColormap(colors=["#059669", "#FBBF24", "#EA580C", "#DC2626"], vmin=0, vmax=100)
        vuln_cmap.caption = "Indeks Kerentanan Mobilitas & Ketahanan Hujan (0–100)"
        vuln_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": vuln_cmap(feat["properties"]["vulnerability_index"]),
            "color": "#1E293B",
            "weight": 0.35,
            "fillOpacity": 0.62,
        }

    if filtered_geojson["features"]:
        folium.GeoJson(
            filtered_geojson,
            style_function=style_fn,
            tooltip=folium.GeoJsonTooltip(
                fields=[
                    "kota", "cluster_label", "population", "transit_count",
                    "predicted_ideal_transit", "transit_deficit",
                    "dist_to_transit_m", "green_ratio", "vulnerability_index",
                ],
                aliases=[
                    "Kota:", "Klaster:", "Penduduk (jiwa):", "Halte Saat Ini:",
                    "Prediksi Ideal ML:", "Defisit Halte:",
                    "Jarak Transit (m):", "RTH (%):", "Skor Kerentanan:",
                ],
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
                color="#1D4ED8",
                fill=True,
                fill_color="#3B82F6",
                fill_opacity=0.92,
                tooltip=f"Stasiun: {st_name}",
            ).add_to(m)

    if show_top10:
        for _, row in df_top10[df_top10["kota"].isin(selected_kota)].iterrows():
            popup_html = (
                f"<b>#{int(row['rank'])} Prioritas — {row['kota']}</b><br>"
                f"Skor Kerentanan: <b>{row['vulnerability_index']}</b> / 100<br>"
                f"Jarak Transit: {row['dist_to_transit_m']:.0f} m | Rel: {row['dist_to_rail_m']:.0f} m<br>"
                f"POI: {int(row['poi_count'])} | RTH: {row['green_ratio']:.2f}%<br>"
                f"<i>Rekomendasi: {row['rekomendasi']}</i>"
            )
            folium.Marker(
                location=[row["lat"], row["lon"]],
                popup=folium.Popup(popup_html, max_width=310),
                tooltip=f"Prioritas #{int(row['rank'])} ({row['kota']} — Skor {row['vulnerability_index']})",
                icon=folium.Icon(color="red", icon="exclamation-sign"),
            ).add_to(m)

    st_folium(m, width=None, height=560, returned_objects=[])

    if map_mode == "Klaster GeoAI":
        cols_leg = st.columns(4)
        for idx, (lbl, clr) in enumerate(CLUSTER_COLORS.items()):
            cols_leg[idx].markdown(
                f"<div class='legend-pill'><span class='legend-dot' style='background:{clr};'></span>{lbl}</div>",
                unsafe_allow_html=True,
            )

with tab_sim:
    st.subheader("Simulator Intervensi Penempatan Halte Baru & RTH (What-If)")
    st.caption(
        "Pilih salah satu dari Top 15 heksagon dengan defisit transit & penduduk terdampak tertinggi, "
        "lalu simulasikan penambahan halte/rute feeder TransJakarta dan Ruang Terbuka Hijau."
    )

    sim_labels = [
        f"#{int(r['sim_rank'])} | {r['kota']} ({r['h3_id']}) — {int(r['population']):,} jiwa | Defisit +{r['transit_deficit']:.1f} halte"
        for _, r in df_sim.iterrows()
    ]
    sel_idx = st.selectbox("Pilih Zona Kandidat Intervensi", range(len(sim_labels)), format_func=lambda i: sim_labels[i])
    row_s = df_sim.iloc[sel_idx]

    c_ctrl, c_res = st.columns([1.0, 1.35])
    with c_ctrl:
        add_stops = st.slider("Tambahkan Halte / Titik Feeder Baru", 1, 6, 2)
        add_green = st.slider("Tambahkan Proporsi RTH / Sumur Resapan (+%)", 0.0, 15.0, 3.0, step=0.5)

        cur_stops = int(row_s["transit_count"])
        new_stops = cur_stops + add_stops
        pop_cell = int(row_s["population"])
        cur_load = pop_cell / (cur_stops + 1)
        new_load = pop_cell / (new_stops + 1)

        # Estimasi warga baru terlayani dalam radius jalan kaki 500m
        coverage_gain = min(1.0, 0.55 + 0.15 * add_stops)
        newly_served = int(row_s["underserved_pop"] * coverage_gain) if row_s["underserved_pop"] > 0 else int(pop_cell * 0.25)

        # Estimasi penurunan skor kerentanan
        transit_relief = min(28.0, add_stops * 7.5)
        green_relief = min(18.0, add_green * 1.4)
        new_vuln = max(12.0, round(float(row_s["vulnerability_index"]) - transit_relief - green_relief, 1))
        delta_vuln = round(new_vuln - float(row_s["vulnerability_index"]), 1)

        tier = "low" if new_vuln < 45 else ("warn" if new_vuln < 65 else "high")
        tier_label = "Terlayani Baik" if tier == "low" else ("Risiko Sedang" if tier == "warn" else "Masih Prioritas Tinggi")

        st.markdown(
            f"""
            <div class="status-card {tier}">
                <div class="status-label">Status Zona Pasca-Intervensi</div>
                <div class="status-value-{tier}">{tier_label} ({new_vuln} / 100)</div>
                <div class="status-hint">Turun {abs(delta_vuln):.1f} poin dari skor awal {row_s['vulnerability_index']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        m1, m2 = st.columns(2)
        m1.metric("Estimasi Warga Terlayani Baru", f"+{newly_served:,} jiwa")
        m2.metric("Beban Penduduk / Halte", f"{new_load:,.0f}", delta=f"{new_load - cur_load:,.0f}", delta_color="inverse")

    with c_res:
        mini_m = folium.Map(location=[row_s["lat"], row_s["lon"]], zoom_start=14, tiles="OpenStreetMap")
        target_feat = [f for f in h3_geojson["features"] if f["properties"]["h3_id"] == row_s["h3_id"]]
        if target_feat:
            folium.GeoJson(
                {"type": "FeatureCollection", "features": target_feat},
                style_function=lambda x: {"fillColor": "#DC2626", "color": "#991B1B", "weight": 2.5, "fillOpacity": 0.35},
            ).add_to(mini_m)
        folium.Circle(
            location=[row_s["lat"], row_s["lon"]],
            radius=500,
            color="#059669",
            fill=True,
            fill_color="#10B981",
            fill_opacity=0.18,
            tooltip="Radius Jalan Kaki Ideal 500 m dari Halte Baru",
        ).add_to(mini_m)
        folium.Marker(
            location=[row_s["lat"], row_s["lon"]],
            tooltip=f"Kandidat Halte Baru #{int(row_s['sim_rank'])} ({row_s['kota']})",
            icon=folium.Icon(color="green", icon="plus-sign"),
        ).add_to(mini_m)
        st_folium(mini_m, width=None, height=380, returned_objects=[])

    st.markdown("#### Daftar Top 15 Kandidat Penempatan Halte Baru (Populasi + Defisit ML)")
    st.dataframe(df_sim, use_container_width=True, hide_index=True)

with tab_ml:
    st.markdown(
        f"""
        <div class="insight-card">
            <strong>Pendekatan Supervised Spatial ML ({benchmark['cv_strategy']}):</strong>
            <ul>
                <li><strong>Target Prediksi:</strong> Jumlah titik transit ideal (<code>transit_count</code>) berbasis populasi Kontur H3, aktivitas POI, jarak rel, dan RTH — <em>tanpa koordinat mentah</em> agar model memprediksi kebutuhan secara adil.</li>
                <li><strong>Model Terbaik:</strong> <code>{benchmark['best_model']}</code> dengan RMSE paling rendah di 5 blok spasial terpisah. Selisih positif antara prediksi ideal dan fakta lapangan (<code>transit_deficit</code>) menjadi dasar objektif penempatan halte baru.</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    df_bench = pd.DataFrame(benchmark["models"])
    c_b1, c_b2 = st.columns(2)
    with c_b1:
        fig_b = px.bar(
            df_bench, x="model", y="rmse", color="model", text="rmse",
            title="Perbandingan Error Model (Spatial Block CV RMSE — Lebih Kecil Lebih Baik)",
            labels={"model": "Model ML", "rmse": "Spatial CV RMSE"},
        )
        fig_b.update_layout(showlegend=False)
        st.plotly_chart(style_plotly(fig_b, theme, height=370), use_container_width=True)
    with c_b2:
        fig_fi = px.bar(
            df_fi.sort_values("importance"), x="importance", y="feature", orientation="h",
            title=f"Permutation Feature Importance ({benchmark['best_model']})",
            labels={"importance": "Penurunan R² saat Fitur Diacak", "feature": "Fitur Spasial"},
            color_discrete_sequence=[theme["accent"]],
        )
        st.plotly_chart(style_plotly(fig_fi, theme, height=370), use_container_width=True)

    fig_sc = px.scatter(
        filtered_df,
        x="predicted_ideal_transit",
        y="transit_count",
        color="kota",
        size="population",
        hover_data=["h3_id", "population", "transit_deficit", "dist_to_transit_m"],
        title="Prediksi Halte Ideal (ML) vs Fakta Lapangan (Titik di Bawah Garis Diagonal = Kekurangan Halte)",
        labels={"predicted_ideal_transit": "Prediksi Halte Ideal (ML)", "transit_count": "Jumlah Halte Aktual"},
    )
    max_v = float(max(filtered_df["predicted_ideal_transit"].max(), filtered_df["transit_count"].max())) if len(filtered_df) else 20.0
    fig_sc.add_trace(go.Scatter(x=[0, max_v], y=[0, max_v], mode="lines", name="Ideal = Aktual", line=dict(dash="dash", color=theme["muted"])))
    st.plotly_chart(style_plotly(fig_sc, theme, height=430), use_container_width=True)

    st.subheader("Tabel Benchmark 4 Model Supervised ML")
    st.dataframe(df_bench, use_container_width=True, hide_index=True)

with tab_chart:
    c1, c2 = st.columns(2)
    with c1:
        kota_pop = filtered_df.groupby("kota").agg(
            Terlayani=("population", lambda s: int(s.sum())),
            Jauh_Transit=("underserved_pop", "sum"),
        ).reset_index()
        kota_pop["Terlayani_500m"] = kota_pop["Terlayani"] - kota_pop["Jauh_Transit"]
        kota_melt = kota_pop.melt(id_vars="kota", value_vars=["Terlayani_500m", "Jauh_Transit"], var_name="Status", value_name="Penduduk")
        kota_melt["Status"] = kota_melt["Status"].replace({"Terlayani_500m": "Dalam Radius 500m Halte", "Jauh_Transit": "Di Luar 500m (Underserved)"})
        fig1 = px.bar(
            kota_melt, x="kota", y="Penduduk", color="Status",
            color_discrete_map={"Dalam Radius 500m Halte": "#2563EB", "Di Luar 500m (Underserved)": "#DC2626"},
            title="Penduduk Terlayani vs Di Luar Jangkauan 500m Halte per Kota",
            barmode="stack",
        )
        st.plotly_chart(style_plotly(fig1, theme), use_container_width=True)
    with c2:
        kc = filtered_df.groupby(["kota", "cluster_label"]).size().reset_index(name="jumlah_sel")
        fig2 = px.bar(
            kc, x="kota", y="jumlah_sel", color="cluster_label",
            color_discrete_map=CLUSTER_COLORS,
            title="Komposisi Klaster GeoAI per Kota Administrasi",
            labels={"kota": "Kota Administrasi", "jumlah_sel": "Jumlah Heksagon", "cluster_label": "Klaster"},
            barmode="stack",
        )
        st.plotly_chart(style_plotly(fig2, theme), use_container_width=True)

    st.subheader("Top 10 Zona Prioritas Intervensi Mobilitas & Ketahanan Hujan")
    st.dataframe(df_top10, use_container_width=True, hide_index=True)
    st.download_button(
        "Unduh Top 10 Zona Prioritas (CSV)",
        data=df_top10.to_csv(index=False).encode("utf-8"),
        file_name="jakarta_top10_priority.csv",
        mime="text/csv",
    )

with tab_method:
    st.markdown(
        f"""
        <div class="stack-grid">
            <div class="stack-card">
                <div class="stack-cat">Spatial Indexing</div>
                <div class="stack-name">Uber H3 (Resolusi {stats['h3_resolution']})</div>
                <div class="stack-desc">{stats['total_hexagons']} sel heksagon seragam (~0,74 km²/sel) mencakup 5 Kota Administrasi DKI Jakarta daratan.</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Populasi Grid</div>
                <div class="stack-name">Kontur Population H3 (2023)</div>
                <div class="stack-desc">{stats.get('total_population', 0):,} jiwa terpetakan langsung 1-ke-1 ke H3 Res 8; {stats.get('underserved_pct', 0)}% berada &gt;500m dari halte.</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Supervised Spatial ML</div>
                <div class="stack-name">{benchmark['best_model']} (5-Fold Spatial CV)</div>
                <div class="stack-desc">Memprediksi kebutuhan halte ideal dari populasi &amp; POI untuk menemukan defisit transit secara objektif tanpa bias lokasi.</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Statistik &amp; Clustering</div>
                <div class="stack-name">Moran's I &amp; K-Means (k={stats['kmeans_k']})</div>
                <div class="stack-desc">Moran's I jarak transit = {stats['moran_transit_I']} (p={stats['moran_transit_p']}), membuktikan ketimpangan akses terklaster signifikan.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
