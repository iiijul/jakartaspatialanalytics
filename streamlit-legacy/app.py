import html
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import folium
import branca.colormap as cm
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(
    page_title="Jakarta Spatial Analytics — Cek Alamat, Mobilitas & Risiko Banjir",
    page_icon=":material/map:",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_DIR = Path(__file__).parent / "data"
PDF_PATH = Path(__file__).parent / "Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf"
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
        a {{ color: {t['accent']} !important; }}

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
            font-size: 1.45rem !important;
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
        [data-baseweb="input"] input {{
            color: {t['text']} !important;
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
        [data-baseweb="tag"] span {{ color: {t['text']} !important; }}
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
        button[kind="primary"] {{
            background-color: {t['accent']} !important;
            border-color: {t['accent']} !important;
            color: #FFFFFF !important;
        }}
        button[kind="primary"] p {{
            color: #FFFFFF !important;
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
            min-height: 112px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
            margin-bottom: 10px;
        }}
        .status-card.low {{ background-color: {t['low_bg']}; border: 1px solid {t['low']}; }}
        .status-card.warn {{ background-color: {t['warn_bg']}; border: 1px solid {t['warn']}; }}
        .status-card.high {{ background-color: {t['high_bg']}; border: 1px solid {t['high']}; }}
        .status-label {{ font-size: 0.83rem; font-weight: 600; color: {t['muted']} !important; margin-bottom: 4px; }}
        .status-value-low {{ font-size: 1.35rem; font-weight: 800; color: {t['low']} !important; }}
        .status-value-warn {{ font-size: 1.35rem; font-weight: 800; color: {t['warn']} !important; }}
        .status-value-high {{ font-size: 1.35rem; font-weight: 800; color: {t['high']} !important; }}
        .status-hint {{ font-size: 0.78rem; color: {t['muted']} !important; margin-top: 4px; line-height: 1.4; }}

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
        .stack-name {{ font-size: 0.98rem; font-weight: 700; color: {t['text']} !important; margin-bottom: 3px; }}
        .stack-desc {{ font-size: 0.82rem; color: {t['muted']} !important; line-height: 1.45; }}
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
        .legend-dot {{ width: 12px; height: 12px; border-radius: 3px; flex-shrink: 0; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_plotly(fig, t: dict, height: int = 400):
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


# --- SPATIAL HELPERS (pure Python, zero heavy geo dependencies) ---
def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def point_in_ring(lon, lat, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def find_h3_for_point(lat, lon, geojson_data):
    # 1. Exact point-in-polygon check
    for feat in geojson_data["features"]:
        geom = feat["geometry"]
        if geom["type"] == "Polygon":
            if point_in_ring(lon, lat, geom["coordinates"][0]):
                return feat, 0.0
        elif geom["type"] == "MultiPolygon":
            for poly in geom["coordinates"]:
                if point_in_ring(lon, lat, poly[0]):
                    return feat, 0.0
    # 2. Fallback to nearest hexagon centroid (within 1.5 km for coastal/border points)
    best_feat, best_d = None, float("inf")
    for feat in geojson_data["features"]:
        p = feat["properties"]
        d = haversine_m(lat, lon, p["lat"], p["lon"])
        if d < best_d:
            best_d = d
            best_feat = feat
    if best_d <= 1500.0:
        return best_feat, best_d
    return None, best_d


def find_nearest_rail(lat, lon, rail_data):
    best_name, best_d, best_coords = "Stasiun Rel", float("inf"), None
    for feat in rail_data["features"]:
        rlon, rlat = feat["geometry"]["coordinates"]
        d = haversine_m(lat, lon, rlat, rlon)
        if d < best_d:
            best_d = d
            best_name = feat["properties"].get("name") or "Stasiun Rel"
            best_coords = (rlat, rlon)
    return best_name, best_d, best_coords


@st.cache_data(ttl=3600, show_spinner=False)
def geocode_jakarta(address_query: str):
    q = address_query.strip()
    if "jakarta" not in q.lower():
        q_search = f"{q}, Jakarta, Indonesia"
    else:
        q_search = f"{q}, Indonesia"
    params = urllib.parse.urlencode({
        "q": q_search,
        "format": "json",
        "limit": 5,
        "countrycodes": "id",
        "addressdetails": 1,
    })
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "JakartaSpatialAnalytics/1.0 (streamlit)"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = []
    for item in data:
        results.append({
            "display_name": item.get("display_name", q),
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
        })
    return results


@st.cache_data
def load_data():
    with open(DATA_DIR / "jakarta_h3_results.geojson", "r", encoding="utf-8") as f:
        h3_geojson = json.load(f)
    with open(DATA_DIR / "transit_stations.geojson", "r", encoding="utf-8") as f:
        rail_geojson = json.load(f)
    with open(DATA_DIR / "spatial_stats.json", "r", encoding="utf-8") as f:
        stats = json.load(f)
    with open(DATA_DIR / "model_benchmark.json", "r", encoding="utf-8") as f:
        transit_bench = json.load(f)
    with open(DATA_DIR / "flood_benchmark.json", "r", encoding="utf-8") as f:
        flood_bench = json.load(f)
    df_h3 = pd.DataFrame([feat["properties"] for feat in h3_geojson["features"]])
    df_top10 = pd.read_csv(DATA_DIR / "top10_priority.csv")
    df_cluster = pd.read_csv(DATA_DIR / "cluster_summary.csv")
    df_fi = pd.read_csv(DATA_DIR / "feature_importance.csv")
    df_flood_fi = pd.read_csv(DATA_DIR / "flood_feature_importance.csv")
    df_sim = pd.read_csv(DATA_DIR / "top15_deficit_simulator.csv")
    df_hotspots = pd.read_csv(DATA_DIR / "flood_hotspots.csv")
    return (
        h3_geojson, rail_geojson, stats, transit_bench, flood_bench,
        df_h3, df_top10, df_cluster, df_fi, df_flood_fi, df_sim, df_hotspots
    )


(
    h3_geojson, rail_geojson, stats, transit_bench, flood_bench,
    df_h3, df_top10, df_cluster, df_fi, df_flood_fi, df_sim, df_hotspots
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
    st.markdown("### Kontrol Peta Utama")
    map_mode = st.radio(
        "Mode Pewarnaan H3",
        [
            "Probabilitas Rawan Banjir (ML %)",
            "Elevasi Tanah DEM 30m (m dpl)",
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
    show_flood_pts = st.checkbox("Tampilkan Hotspot Riwayat Banjir (≥3 laporan)", value=True)
    show_rail = st.checkbox("Tampilkan Stasiun Rel (KRL/MRT/LRT)", value=True)
    show_top10 = st.checkbox("Tampilkan Pin Top 10 Zona Prioritas", value=False)

    st.divider()
    if PDF_PATH.exists():
        pdf_bytes_sb = PDF_PATH.read_bytes()
        st.download_button(
            "Unduh Dokumentasi Proyek (PDF)",
            data=pdf_bytes_sb,
            file_name="Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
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
            <p class="hero-sub">Cek Kondisi Alamat, Mobilitas (OSM), Populasi (Kontur H3), Topografi (Copernicus DEM 30m), &amp; Risiko Banjir (PetaBencana.id)</p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Filter data untuk tab peta & analitik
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

# --- TABS (Cek Kondisi Alamat sebagai Halaman Pertama!) ---
tab_addr, tab_map, tab_sim, tab_ml, tab_chart, tab_method = st.tabs([
    "Cek Kondisi Alamat",
    "Peta Interaktif DKI",
    "Simulator Halte Baru (What-If)",
    "Model ML & Benchmark",
    "Grafik & Top 10 Prioritas",
    "Metodologi & Stack",
])

# ==============================================================================
# TAB 1 (HALAMAN PERTAMA): CEK KONDISI ALAMAT DI JAKARTA
# ==============================================================================
with tab_addr:
    st.subheader("Cek Kondisi Alamat Kamu di Jakarta")
    st.caption(
        "Masukkan nama jalan, kelurahan, kampus, kantor, atau kawasan di DKI Jakarta untuk melihat "
        "profil risiko banjir, elevasi tanah, akses transportasi publik, dan Ruang Terbuka Hijau di sekitar lokasi tersebut."
    )

    if "addr_query" not in st.session_state:
        st.session_state["addr_query"] = "Kelapa Gading, Jakarta Utara"

    # Quick preset buttons
    presets = [
        "Kelapa Gading, Jakarta Utara",
        "Jl. Jenderal Sudirman, Jakarta Pusat",
        "Cengkareng, Jakarta Barat",
        "Kemang, Jakarta Selatan",
        "Cakung, Jakarta Timur",
    ]
    p_cols = st.columns(len(presets))
    for idx, p_txt in enumerate(presets):
        if p_cols[idx].button(p_txt.split(",")[0], key=f"preset_{idx}", use_container_width=True):
            st.session_state["addr_query"] = p_txt

    with st.form("addr_form", clear_on_submit=False):
        in_col, btn_col = st.columns([4, 1])
        addr_input = in_col.text_input(
            "Alamat atau Nama Kawasan di Jakarta",
            value=st.session_state["addr_query"],
            placeholder="Contoh: Jl. Tebet Raya, Jakarta Selatan / Cengkareng / Monas",
            label_visibility="collapsed",
        )
        submitted = btn_col.form_submit_button("Cek Lokasi", type="primary", use_container_width=True)
        if submitted and addr_input.strip():
            st.session_state["addr_query"] = addr_input.strip()

    active_query = st.session_state["addr_query"]
    if active_query:
        try:
            with st.spinner(f"Mencari koordinat '{active_query}' di OpenStreetMap..."):
                geo_results = geocode_jakarta(active_query)
        except Exception as e:
            geo_results = []
            st.error(f"Gagal menghubungi layanan geocoding OpenStreetMap Nominatim: {e}")

        if not geo_results:
            st.warning(
                f"Alamat **'{active_query}'** tidak ditemukan. Coba tulis nama jalan/kelurahan/kecamatan yang lebih umum (mis. *'Tebet, Jakarta Selatan'*)."
            )
        else:
            if len(geo_results) > 1:
                chosen_idx = st.selectbox(
                    "Beberapa lokasi cocok — pilih alamat yang paling sesuai:",
                    range(len(geo_results)),
                    format_func=lambda i: geo_results[i]["display_name"],
                )
            else:
                chosen_idx = 0

            loc = geo_results[chosen_idx]
            lat_q, lon_q = loc["lat"], loc["lon"]
            matched_feat, snap_dist = find_h3_for_point(lat_q, lon_q, h3_geojson)

            if matched_feat is None:
                st.warning(
                    f"Lokasi **{loc['display_name']}** berada di luar cakupan daratan 5 Kota Administrasi DKI Jakarta "
                    f"(jarak {snap_dist/1000:.1f} km dari batas grid). Silakan masukkan alamat di wilayah DKI Jakarta."
                )
            else:
                p = matched_feat["properties"]
                rail_name, rail_dist, rail_coords = find_nearest_rail(lat_q, lon_q, rail_geojson)
                safe_disp = html.escape(str(loc["display_name"]))
                safe_query = html.escape(str(active_query))
                safe_kota = html.escape(str(p["kota"]))
                safe_cluster = html.escape(str(p["cluster_label"]))
                safe_rail = html.escape(str(rail_name))

                st.success(f"**Lokasi ditemukan:** {loc['display_name']}  \n**Wilayah:** {p['kota']} | **Grid H3:** `{p['h3_id']}` | **Klaster GeoAI:** {p['cluster_label']}")

                # --- 3 STATUS CARDS (Banjir, Mobilitas, Lingkungan) ---
                fl_prob = float(p["flood_prob_pct"])
                fl_tier = "high" if fl_prob >= 60 else ("warn" if fl_prob >= 40 else "low")
                fl_txt = "Risiko Banjir Tinggi" if fl_tier == "high" else ("Risiko Banjir Sedang" if fl_tier == "warn" else "Risiko Banjir Rendah")

                tr_dist = float(p["dist_to_transit_m"])
                tr_tier = "low" if tr_dist <= 350 else ("warn" if tr_dist <= 600 else "high")
                tr_txt = "Akses Transit Baik" if tr_tier == "low" else ("Akses Transit Sedang" if tr_tier == "warn" else "Transit Desert (Jauh)")

                vu_score = float(p["vulnerability_index"])
                vu_tier = "high" if vu_score >= 65 else ("warn" if vu_score >= 45 else "low")
                vu_txt = "Kerentanan Tinggi" if vu_tier == "high" else ("Kerentanan Sedang" if vu_tier == "warn" else "Relatif Tangguh")

                sc1, sc2, sc3 = st.columns(3)
                sc1.markdown(
                    f"""
                    <div class="status-card {fl_tier}">
                        <div class="status-label">Risiko Banjir (Prediksi ML &amp; DEM 30m)</div>
                        <div class="status-value-{fl_tier}">{fl_txt} ({fl_prob:.1f}%)</div>
                        <div class="status-hint">Elevasi tanah: <b>{p['elev_mean_m']} m dpl</b> (min {p['elev_min_m']} m) | Riwayat PetaBencana: <b>{int(p['flood_reports_count'])} laporan</b></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                sc2.markdown(
                    f"""
                    <div class="status-card {tr_tier}">
                        <div class="status-label">Akses Mobilitas &amp; Transportasi Publik</div>
                        <div class="status-value-{tr_tier}">{tr_txt} ({tr_dist:.0f} m)</div>
                        <div class="status-hint">Halte di zona: <b>{int(p['transit_count'])}</b> (ideal ML: {p['predicted_ideal_transit']}) | Rel terdekat: <b>{safe_rail}</b> ({rail_dist/1000:.2f} km)</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                sc3.markdown(
                    f"""
                    <div class="status-card {vu_tier}">
                        <div class="status-label">Ketahanan Lingkungan &amp; Kerentanan</div>
                        <div class="status-value-{vu_tier}">{vu_txt} ({vu_score:.1f}/100)</div>
                        <div class="status-hint">Ruang Terbuka Hijau: <b>{p['green_ratio']}%</b> | Jarak sungai/kanal: <b>{p['dist_to_water_m']:.0f} m</b></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # --- KPI METRICS VS RATA-RATA JAKARTA ---
                avg_pop = df_h3["population"].mean()
                avg_elev = df_h3["elev_mean_m"].mean()
                avg_rth = df_h3["green_ratio"].mean()
                avg_poi = df_h3["poi_count"].mean()

                km1, km2, km3, km4 = st.columns(4)
                km1.metric("Penduduk di Zona (~0,74 km²)", f"{int(p['population']):,} jiwa", delta=f"{int(p['population'] - avg_pop):+,} vs rata-rata JKT")
                km2.metric("Elevasi & Lereng (DEM 30m)", f"{p['elev_mean_m']} m | {p['slope_mean_deg']}°", delta=f"{p['elev_mean_m'] - avg_elev:+.1f} m vs rata-rata JKT")
                km3.metric("Ruang Terbuka Hijau (RTH)", f"{p['green_ratio']}%", delta=f"{p['green_ratio'] - avg_rth:+.2f}% vs rata-rata JKT")
                km4.metric("Fasilitas Harian (POI)", f"{int(p['poi_count'])} titik", delta=f"{p['poi_count'] - avg_poi:+.1f} vs rata-rata JKT")

                # --- PETA FOKUS ALAMAT + REKOMENDASI PRAKTIS ---
                col_m, col_rec = st.columns([1.45, 1.0])
                with col_m:
                    addr_map = folium.Map(location=[lat_q, lon_q], zoom_start=14, tiles="OpenStreetMap")
                    folium.GeoJson(
                        {"type": "FeatureCollection", "features": [matched_feat]},
                        style_function=lambda x: {
                            "fillColor": CLUSTER_COLORS.get(p["cluster_label"], "#2563EB"),
                            "color": "#0F172A",
                            "weight": 2.2,
                            "fillOpacity": 0.25,
                        },
                        tooltip=f"Zona H3 {p['h3_id']} ({p['kota']}) — {p['cluster_label']}",
                    ).add_to(addr_map)
                    folium.Circle(
                        location=[lat_q, lon_q],
                        radius=500,
                        color="#2563EB",
                        fill=True,
                        fill_color="#3B82F6",
                        fill_opacity=0.10,
                        tooltip="Radius jalan kaki 500 meter dari alamat",
                    ).add_to(addr_map)
                    folium.Marker(
                        location=[lat_q, lon_q],
                        tooltip=f"Alamat Dicari: {safe_query}",
                        popup=folium.Popup(f"<b>{safe_disp}</b><br>Elevasi: {p['elev_mean_m']} m | Prob. Banjir: {p['flood_prob_pct']}%", max_width=260),
                        icon=folium.Icon(color="red", icon="home"),
                    ).add_to(addr_map)
                    if rail_coords:
                        folium.CircleMarker(
                            location=[rail_coords[0], rail_coords[1]],
                            radius=6,
                            color="#1D4ED8",
                            fill=True,
                            fill_color="#3B82F6",
                            fill_opacity=0.95,
                            tooltip=f"Stasiun Rel Terdekat: {rail_name} ({rail_dist/1000:.2f} km)",
                        ).add_to(addr_map)
                    st_folium(addr_map, width=None, height=400, returned_objects=[])

                with col_rec:
                    notes = []
                    if fl_prob >= 60 or p["elev_mean_m"] < 8:
                        notes.append(
                            f"<strong>Siaga Musim Hujan:</strong> Elevasi tanah relatif rendah ({p['elev_mean_m']} m dpl) dengan probabilitas banjir ML {fl_prob:.1f}% dan {int(p['flood_reports_count'])} riwayat laporan banjir di zona ini. Pantau tinggi muka air & siapkan rute alternatif saat hujan deras."
                        )
                    else:
                        notes.append(
                            f"<strong>Kondisi Topografi Cukup Aman:</strong> Elevasi rata-rata {p['elev_mean_m']} m dpl dengan probabilitas banjir ML {fl_prob:.1f}%."
                        )
                    if tr_dist > 500:
                        notes.append(
                            f"<strong>Akses Transportasi Publik Terbatas:</strong> Jarak garis lurus ke halte terdekat sekitar {tr_dist:.0f} m (≈ {tr_dist*1.3:.0f} m jalan kaki aktual), dengan defisit prediksi ML sebesar {p['transit_deficit']:+.1f} halte. Pertimbangkan moda pengumpan (JakLingko/ojol) menuju <b>{safe_rail}</b> ({rail_dist/1000:.2f} km)."
                        )
                    else:
                        notes.append(
                            f"<strong>Akses Transit Memadai:</strong> Halte terdekat berjarak ±{tr_dist:.0f} m ({int(p['transit_count'])} titik transit di zona ini), dan stasiun rel terdekat adalah <b>{safe_rail}</b> ({rail_dist/1000:.2f} km)."
                        )
                    if p["green_ratio"] < 2.0:
                        notes.append(
                            f"<strong>Minim Ruang Hijau/Resapan:</strong> Proporsi RTH hanya {p['green_ratio']}% (sangat rendah). Area ini sangat diuntungkan oleh penambahan lubang biopori, sumur resapan, dan taman mikro."
                        )
                    else:
                        notes.append(
                            f"<strong>Daya Resapan Relatif Baik:</strong> Proporsi Ruang Terbuka Hijau mencapai {p['green_ratio']}% (di atas rata-rata banyak zona padat Jakarta)."
                        )

                    li_html = "".join([f"<li>{n}</li>" for n in notes])
                    st.markdown(
                        f"""
                        <div class="insight-card">
                            <strong>Ringkasan &amp; Rekomendasi untuk Lokasi Ini:</strong>
                            <ul>{li_html}</ul>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

# ==============================================================================
# TAB 2: PETA INTERAKTIF DKI JAKARTA
# ==============================================================================
with tab_map:
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Penduduk Terfilter", f"{int(filtered_df['population'].sum()):,}")
    k2.metric("Warga >500m dari Halte", f"{int(filtered_df['underserved_pop'].sum()):,}")
    k3.metric("Rata-rata Elevasi (DEM)", f"{filtered_df['elev_mean_m'].mean():.1f} m" if len(filtered_df) else "-")
    k4.metric("Laporan Banjir (2023–26)", f"{int(filtered_df['flood_reports_count'].sum()):,}")
    k5.metric("Halte di Risiko Banjir ≥60%", f"{int(filtered_df[filtered_df['flood_prob_pct'] >= 60]['transit_count'].sum()):,}")

    m = folium.Map(location=[-6.2088, 106.8456], zoom_start=11, tiles=basemap)

    if map_mode == "Probabilitas Rawan Banjir (ML %)":
        fl_cmap = cm.LinearColormap(colors=["#059669", "#FDE047", "#F97316", "#DC2626"], vmin=15, vmax=85)
        fl_cmap.caption = "Probabilitas Rawan Banjir ML (%, Spatial CV)"
        fl_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": fl_cmap(max(15, min(85, feat["properties"]["flood_prob_pct"]))),
            "color": "#1E293B",
            "weight": 0.35,
            "fillOpacity": 0.62,
        }
    elif map_mode == "Elevasi Tanah DEM 30m (m dpl)":
        el_cmap = cm.LinearColormap(colors=["#1D4ED8", "#38BDF8", "#FDE68A", "#15803D"], vmin=0, vmax=50)
        el_cmap.caption = "Elevasi Rata-rata Copernicus DEM 30m (Biru = Dataran Rendah 0–5m)"
        el_cmap.add_to(m)
        style_fn = lambda feat: {
            "fillColor": el_cmap(max(0, min(50, feat["properties"]["elev_mean_m"]))),
            "color": "#1E293B",
            "weight": 0.35,
            "fillOpacity": 0.62,
        }
    elif map_mode == "Klaster GeoAI":
        style_fn = lambda feat: {
            "fillColor": CLUSTER_COLORS.get(feat["properties"]["cluster_label"], "#64748B"),
            "color": "#1E293B",
            "weight": 0.45,
            "fillOpacity": 0.56,
        }
    elif map_mode == "Defisit Transit (Prediksi ML)":
        def_cmap = cm.LinearColormap(colors=["#059669", "#F8FAFC", "#FBBF24", "#DC2626"], vmin=-6, vmax=10)
        def_cmap.caption = "Defisit Transit = Prediksi Ideal ML - Fakta Lapangan (Merah = Kurang Halte)"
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
                    "kota", "cluster_label", "population", "elev_mean_m",
                    "flood_reports_count", "flood_prob_pct",
                    "transit_count", "transit_deficit", "green_ratio",
                ],
                aliases=[
                    "Kota:", "Klaster:", "Penduduk (jiwa):", "Elevasi DEM (m):",
                    "Laporan Banjir:", "Prob. Banjir ML (%):",
                    "Halte Saat Ini:", "Defisit Halte ML:", "RTH (%):",
                ],
                localize=True,
            ),
        ).add_to(m)

    if show_flood_pts:
        for _, r in df_hotspots[df_hotspots["kota"].isin(selected_kota)].iterrows():
            rad = min(11, 3 + int(r["flood_reports_count"]) ** 0.45)
            folium.CircleMarker(
                location=[r["lat"], r["lon"]],
                radius=rad,
                color="#7C3AED",
                fill=True,
                fill_color="#A855F7",
                fill_opacity=0.72,
                tooltip=f"Hotspot Banjir ({r['kota']}): {int(r['flood_reports_count'])} laporan | Elevasi {r['elev_mean_m']} m | Prob {r['flood_prob_pct']}%",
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
                f"Jarak Transit: {row['dist_to_transit_m']:.0f} m | RTH: {row['green_ratio']:.2f}%<br>"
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

# ==============================================================================
# TAB 3: SIMULATOR HALTE BARU (WHAT-IF)
# ==============================================================================
with tab_sim:
    st.subheader("Simulator Intervensi Penempatan Halte Baru & Mitigasi Banjir (What-If)")
    st.caption(
        "Pilih salah satu dari Top 15 heksagon dengan defisit transit & penduduk terdampak tertinggi, "
        "lalu simulasikan penambahan halte/rute feeder TransJakarta dan Ruang Terbuka Hijau."
    )

    sim_labels = [
        f"#{int(r['sim_rank'])} | {r['kota']} ({r['h3_id']}) — {int(r['population']):,} jiwa | Defisit +{r['transit_deficit']:.1f} halte | Prob. Banjir {r['flood_prob_pct']}%"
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

        coverage_gain = min(1.0, 0.55 + 0.15 * add_stops)
        newly_served = int(row_s["underserved_pop"] * coverage_gain) if row_s["underserved_pop"] > 0 else int(pop_cell * 0.25)

        # Hitung ulang Indeks Kerentanan secara eksak terhadap distribusi persentil 875 heksagon DKI Jakarta
        h3_match = df_h3[df_h3["h3_id"] == row_s["h3_id"]]
        h3_r = h3_match.iloc[0] if len(h3_match) else row_s
        sim_dist_transit = max(120.0, float(h3_r.get("dist_to_transit_m", 500.0)) / (1.0 + 0.75 * add_stops))
        sim_green = min(100.0, float(h3_r.get("green_ratio", 0.0)) + add_green)
        pct_tr_new = float((df_h3["dist_to_transit_m"] <= sim_dist_transit).mean())
        pct_rail = float((df_h3["dist_to_rail_m"] <= float(h3_r.get("dist_to_rail_m", df_h3["dist_to_rail_m"].median()))).mean())
        pct_poi = float((df_h3["poi_count"] <= float(h3_r.get("poi_count", df_h3["poi_count"].median()))).mean())
        pct_nbr_poi = float((df_h3["nbr_poi_avg"] <= float(h3_r.get("nbr_poi_avg", df_h3["nbr_poi_avg"].median()))).mean()) if "nbr_poi_avg" in df_h3.columns else pct_poi
        pct_gr_new = float((df_h3["green_ratio"] <= sim_green).mean())
        pct_nbr_gr = float((df_h3["nbr_green_avg"] <= float(h3_r.get("nbr_green_avg", df_h3["nbr_green_avg"].median()))).mean()) if "nbr_green_avg" in df_h3.columns else pct_gr_new
        pct_water = float((df_h3["dist_to_water_m"] <= float(h3_r.get("dist_to_water_m", df_h3["dist_to_water_m"].median()))).mean())

        raw_new = (
            0.35 * (0.65 * pct_tr_new + 0.35 * pct_rail)
            + 0.20 * (0.60 * pct_poi + 0.40 * pct_nbr_poi)
            + 0.25 * (1.0 - (0.65 * pct_gr_new + 0.35 * pct_nbr_gr))
            + 0.20 * (1.0 - pct_water)
        )
        new_vuln = round(min(100.0, max(0.0, raw_new * 100.0)), 1)
        delta_vuln = round(new_vuln - float(row_s["vulnerability_index"]), 1)

        tier = "low" if new_vuln < 45 else ("warn" if new_vuln < 65 else "high")
        tier_label = "Terlayani Baik" if tier == "low" else ("Risiko Sedang" if tier == "warn" else "Masih Prioritas Tinggi")

        st.markdown(
            f"""
            <div class="status-card {tier}">
                <div class="status-label">Status Zona Pasca-Intervensi</div>
                <div class="status-value-{tier}">{tier_label} ({new_vuln} / 100)</div>
                <div class="status-hint">Turun {abs(delta_vuln):.1f} poin | Elevasi {row_s['elev_mean_m']} m dpl | Riwayat Banjir: {int(row_s['flood_reports_count'])} laporan (Prob. {row_s['flood_prob_pct']}%)</div>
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

    st.markdown("#### Daftar Top 15 Kandidat Penempatan Halte Baru (Populasi + Defisit ML + Risiko Banjir)")
    st.dataframe(df_sim, use_container_width=True, hide_index=True)

# ==============================================================================
# TAB 4: MODEL ML & BENCHMARK
# ==============================================================================
with tab_ml:
    ml_task = st.radio(
        "Pilih Model Supervised Spatial ML",
        [
            "Model 1 — Klasifikasi Probabilitas Rawan Banjir (DEM 30m + PetaBencana)",
            "Model 2 — Regresi Prediksi Defisit Transit (Populasi Kontur H3 + POI)",
        ],
        horizontal=True,
    )

    if ml_task.startswith("Model 1"):
        st.markdown(
            f"""
            <div class="insight-card">
                <strong>Klasifikasi Risiko Banjir DKI Jakarta ({flood_bench['cv_strategy']}):</strong>
                <ul>
                    <li><strong>Target Nyata:</strong> <code>is_flood_prone</code> dari <strong>{stats.get('total_flood_reports', 0):,}</strong> laporan banjir PetaBencana.id (2023–2026) — 451/875 heksagon (51,5%) pernah banjir.</li>
                    <li><strong>Model Terbaik:</strong> <code>{flood_bench['best_model']}</code> (ROC-AUC <code>{stats.get('best_flood_roc_auc', 0):.4f}</code>) menggunakan elevasi &amp; lereng Copernicus DEM 30m, jarak sungai, RTH, dan kepadatan urban.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        f1, f2, f3 = st.columns(3)
        f1.metric("Zona Risiko Banjir ≥60%", f"{stats.get('high_flood_cells_60pct', 0)} heksagon")
        f2.metric("Titik Transit Berisiko", f"{stats.get('transit_stops_flood_risk', 0):,} halte/stasiun")
        f3.metric("Penduduk Berisiko Tinggi", f"{stats.get('population_flood_risk', 0):,} jiwa")

        df_fb = pd.DataFrame(flood_bench["models"])
        cb1, cb2 = st.columns(2)
        with cb1:
            fig_fb = px.bar(
                df_fb, x="model", y="roc_auc", color="model", text="roc_auc",
                title="Perbandingan ROC-AUC Model Banjir (Spatial Block CV)",
                labels={"model": "Model Klasifikasi", "roc_auc": "Spatial CV ROC-AUC"},
            )
            fig_fb.update_layout(showlegend=False, yaxis_range=[0.5, 0.75])
            st.plotly_chart(style_plotly(fig_fb, theme, height=360), use_container_width=True)
        with cb2:
            fig_ffi = px.bar(
                df_flood_fi.sort_values("importance"), x="importance", y="feature", orientation="h",
                title=f"Permutation Feature Importance ({flood_bench['best_model']})",
                labels={"importance": "Penurunan ROC-AUC saat Fitur Diacak", "feature": "Fitur Fisik & Urban"},
                color_discrete_sequence=["#7C3AED"],
            )
            st.plotly_chart(style_plotly(fig_ffi, theme, height=360), use_container_width=True)

        st.subheader("Tabel Benchmark 4 Model Klasifikasi Risiko Banjir")
        st.dataframe(df_fb, use_container_width=True, hide_index=True)

    else:
        st.markdown(
            f"""
            <div class="insight-card">
                <strong>Regresi Prediksi Defisit Transit ({transit_bench['cv_strategy']}):</strong>
                <ul>
                    <li><strong>Target Prediksi:</strong> Jumlah titik transit ideal (<code>transit_count</code>) berbasis populasi Kontur H3 &amp; aktivitas POI — tanpa koordinat mentah.</li>
                    <li><strong>Model Terbaik:</strong> <code>{transit_bench['best_model']}</code>; residual positif (<code>transit_deficit</code>) menjadi dasar objektif penempatan halte baru.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        df_tb = pd.DataFrame(transit_bench["models"])
        c_b1, c_b2 = st.columns(2)
        with c_b1:
            fig_b = px.bar(
                df_tb, x="model", y="rmse", color="model", text="rmse",
                title="Perbandingan Error Model Transit (Spatial CV RMSE)",
                labels={"model": "Model Regresi", "rmse": "Spatial CV RMSE"},
            )
            fig_b.update_layout(showlegend=False)
            st.plotly_chart(style_plotly(fig_b, theme, height=360), use_container_width=True)
        with c_b2:
            fig_fi = px.bar(
                df_fi.sort_values("importance"), x="importance", y="feature", orientation="h",
                title=f"Permutation Feature Importance ({transit_bench['best_model']})",
                labels={"importance": "Penurunan R² saat Fitur Diacak", "feature": "Fitur Spasial"},
                color_discrete_sequence=[theme["accent"]],
            )
            st.plotly_chart(style_plotly(fig_fi, theme, height=360), use_container_width=True)

        fig_sc = px.scatter(
            filtered_df,
            x="predicted_ideal_transit",
            y="transit_count",
            color="kota",
            size="population",
            hover_data=["h3_id", "population", "transit_deficit", "dist_to_transit_m"],
            title="Prediksi Halte Ideal (ML) vs Fakta Lapangan (Di Bawah Garis = Kekurangan Halte)",
            labels={"predicted_ideal_transit": "Prediksi Halte Ideal (ML)", "transit_count": "Jumlah Halte Aktual"},
        )
        max_v = float(max(filtered_df["predicted_ideal_transit"].max(), filtered_df["transit_count"].max())) if len(filtered_df) else 20.0
        fig_sc.add_trace(go.Scatter(x=[0, max_v], y=[0, max_v], mode="lines", name="Ideal = Aktual", line=dict(dash="dash", color=theme["muted"])))
        st.plotly_chart(style_plotly(fig_sc, theme, height=420), use_container_width=True)

        st.subheader("Tabel Benchmark 4 Model Regresi Defisit Transit")
        st.dataframe(df_tb, use_container_width=True, hide_index=True)

# ==============================================================================
# TAB 5: GRAFIK & TOP 10 PRIORITAS
# ==============================================================================
with tab_chart:
    c1, c2 = st.columns(2)
    with c1:
        kota_pop = filtered_df.groupby("kota").agg(
            Total=("population", "sum"),
            Jauh_Transit=("underserved_pop", "sum"),
        ).reset_index()
        kota_pop["Terlayani_500m"] = kota_pop["Total"] - kota_pop["Jauh_Transit"]
        kota_melt = kota_pop.melt(id_vars="kota", value_vars=["Terlayani_500m", "Jauh_Transit"], var_name="Status", value_name="Penduduk")
        kota_melt["Status"] = kota_melt["Status"].replace({"Terlayani_500m": "Dalam Radius 500m Halte", "Jauh_Transit": "Di Luar 500m (Underserved)"})
        fig1 = px.bar(
            kota_melt, x="kota", y="Penduduk", color="Status",
            color_discrete_map={"Dalam Radius 500m Halte": "#2563EB", "Di Luar 500m (Underserved)": "#DC2626"},
            title="Penduduk Terlayani vs Di Luar Jangkauan 500m Halte",
            barmode="stack",
        )
        st.plotly_chart(style_plotly(fig1, theme), use_container_width=True)
    with c2:
        fig2 = px.box(
            filtered_df, x="kota", y="elev_mean_m", color="kota",
            title="Profil Elevasi Tanah (Copernicus DEM 30m) per Kota",
            labels={"kota": "Kota Administrasi", "elev_mean_m": "Elevasi Rata-rata (m dpl)"},
        )
        fig2.update_layout(showlegend=False)
        st.plotly_chart(style_plotly(fig2, theme), use_container_width=True)

    st.subheader("Top 10 Zona Prioritas Intervensi Mobilitas & Ketahanan Hujan")
    st.dataframe(df_top10, use_container_width=True, hide_index=True)
    st.download_button(
        "Unduh Top 10 Zona Prioritas (CSV)",
        data=df_top10.to_csv(index=False).encode("utf-8"),
        file_name="jakarta_top10_priority.csv",
        mime="text/csv",
    )

# ==============================================================================
# TAB 6: METODOLOGI & STACK
# ==============================================================================
with tab_method:
    st.markdown(
        f"""
        <div class="stack-grid">
            <div class="stack-card">
                <div class="stack-cat">Geocoding &amp; Lookup</div>
                <div class="stack-name">OpenStreetMap Nominatim + H3</div>
                <div class="stack-desc">Mengubah alamat Jakarta menjadi koordinat lat/lon lalu mencocokkannya ke sel H3 Res 8 &amp; stasiun rel terdekat.</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Populasi Grid</div>
                <div class="stack-name">Kontur Population H3 (2023)</div>
                <div class="stack-desc">{stats.get('total_population', 0):,} jiwa terpetakan langsung ke H3 Res 8; {stats.get('underserved_pct', 0)}% berada &gt;500m dari halte.</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Topografi &amp; Riwayat Banjir</div>
                <div class="stack-name">Copernicus DEM 30m + PetaBencana.id</div>
                <div class="stack-desc">Elevasi &amp; lereng 30m + {stats.get('total_flood_reports', 0):,} hari-heksagon banjir unik (dideduplikasi spasial-temporal untuk mencegah bias pelaporan).</div>
            </div>
            <div class="stack-card">
                <div class="stack-cat">Dual Spatial ML &amp; Transparansi</div>
                <div class="stack-name">{flood_bench['best_model']} &amp; {transit_bench['best_model']}</div>
                <div class="stack-desc">Model banjir memakai fitur fisik murni (ROC-AUC {stats.get('best_flood_roc_auc', 0):.3f}); jarak transit memakai Euclidean 500m (≈650m jalan kaki aktual).</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if PDF_PATH.exists():
        st.subheader("Dokumentasi Proyek (PDF)")
        st.caption("Ringkasan latar belakang, tujuan, sumber data, alur metodologi, serta temuan utama proyek dalam format PDF siap unduh.")
        st.download_button(
            "Unduh Dokumentasi Proyek (PDF)",
            data=PDF_PATH.read_bytes(),
            file_name="Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf",
            mime="application/pdf",
            key="dl_pdf_method",
        )

    st.divider()
    st.subheader("Atribusi Sumber Data")
    st.markdown(
        """
        <div class="insight-card">
            <ul>
                <li><strong>OpenStreetMap &amp; Nominatim:</strong> Data transportasi publik, fasilitas harian, RTH, badan air, <em>basemap</em>, serta layanan <em>geocoding</em> alamat bersumber dari &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap contributors</a> (lisensi ODbL).</li>
                <li><strong>Kontur Population (2023):</strong> Data kepadatan penduduk grid H3 bersumber dari <a href="https://www.kontur.io/portfolio/population-dataset/" target="_blank">Kontur Population Dataset</a> melalui Humanitarian Data Exchange (lisensi CC BY 4.0).</li>
                <li><strong>Copernicus DEM GLO-30m:</strong> Data elevasi tanah 30 meter bersumber dari <a href="https://registry.opendata.aws/copernicus-dem/" target="_blank">Copernicus Programme / AWS Open Data</a> (&copy; DLR e.V. 2010–2014 &amp; &copy; Airbus Defence and Space GmbH 2014–2018).</li>
                <li><strong>PetaBencana.id:</strong> Data arsip laporan banjir DKI Jakarta (2023–2026) bersumber dari <a href="https://petabencana.id/" target="_blank">Yayasan Peta Bencana (PetaBencana.id)</a> bekerja sama dengan BNPB dan BPBD DKI Jakarta.</li>
                <li><strong>Uber H3:</strong> Sistem indeks spasial heksagon menggunakan pustaka sumber terbuka <a href="https://h3geo.org/" target="_blank">Uber H3</a> (Apache 2.0).</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )
