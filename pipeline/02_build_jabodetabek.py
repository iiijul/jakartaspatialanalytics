#!/usr/bin/env python3
"""
Step 2 — Jabodetabek Spatial Analytics & GeoAI (H3 Res 8, Pipeline v2.0)
Processes 13 Kota/Kabupaten (~6,500 km2, ~8,500-9,000 H3 Res 8 hexagons):
  - DBSCAN 30 m OSM transit stop deduplication
  - Fractional 500 m walking-equivalent coverage (385 m buffer = 500 m walk at 1.3x detour)
  - Hulu-Hilir Copernicus DEM 30m hydrology (D8 Flow Accumulation, TWI, TPI, water area %)
  - PetaBencana.id 2023-2026 spatial-temporal deduplication (ID-JK + ID-JB + ID-BT)
  - 5-Fold Spatial Block GroupKFold Dual ML (Flood Classification + Transit Deficit Regression)
  - Compact 5-decimal GeoJSON export + summary.json + 1200x630 Swiss og-image.png
"""

import json
import math
import time
import urllib.request
from pathlib import Path

import geopandas as gpd
import h3
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import rasterio
from rasterio.features import geometry_mask
from scipy.ndimage import gaussian_filter, uniform_filter
from shapely.geometry import Polygon, mapping
from sklearn.cluster import DBSCAN, KMeans
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
    silhouette_score,
)
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

CRS_WGS84 = "EPSG:4326"
CRS_UTM48S = "EPSG:32748"
H3_RES = 8
WALK_DETOUR_FACTOR = 1.30
WALK_EUCLIDEAN_EQ_M = round(500.0 / WALK_DETOUR_FACTOR, 1)  # 384.6 m
DEDUP_RADIUS_M = 30.0

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE = REPO_ROOT / "wp-plugins" / "jabodetabek-spatial-analytics"
DATA_DIR = REPO_ROOT / "pipeline" / "data_jabodetabek"
OUT_DIR = BASE / "assets" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def compute_hydrology_from_dem(dem_path: Path):
    """Compute 30m terrain stats + 60m macro D8 Flow Accumulation & TWI for Jabodetabek."""
    with rasterio.open(dem_path) as src:
        dem30 = src.read(1).astype(np.float32)
        nodata = src.nodata
        tf30 = src.transform
        crs = src.crs
        dx30 = abs(tf30.a) * 110700.0
        dy30 = abs(tf30.e) * 110600.0

    valid30 = np.isfinite(dem30)
    if nodata is not None:
        valid30 &= dem30 != nodata
    valid30 &= dem30 > -500.0

    med_val = float(np.median(dem30[valid30]))
    dem30_clean = np.where(valid30, dem30, med_val)

    # Downsample 2x2 (~60 m) for fast, noise-resistant watershed D8 flow accumulation & TWI
    h2 = (dem30.shape[0] // 2) * 2
    w2 = (dem30.shape[1] // 2) * 2
    dem60 = dem30_clean[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2).mean(axis=(1, 3)).astype(np.float64)
    val60 = valid30[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2).any(axis=(1, 3))
    dx60, dy60 = dx30 * 2.0, dy30 * 2.0
    cell_area60 = dx60 * dy60

    dem60_s = gaussian_filter(dem60, sigma=0.6)
    gy, gx = np.gradient(dem60_s, dy60, dx60)
    slope_rad = np.arctan(np.hypot(gx, gy))
    slope_deg60 = np.degrees(slope_rad)
    tpi60 = dem60 - uniform_filter(dem60, size=11, mode="nearest")

    nrows, ncols = dem60_s.shape
    offsets = [
        (-1, -1, math.hypot(dx60, dy60)),
        (-1, 0, dy60),
        (-1, 1, math.hypot(dx60, dy60)),
        (0, -1, dx60),
        (0, 1, dx60),
        (1, -1, math.hypot(dx60, dy60)),
        (1, 0, dy60),
        (1, 1, math.hypot(dx60, dy60)),
    ]
    best_slope = np.zeros((nrows, ncols), dtype=np.float64)
    down_r = np.full((nrows, ncols), -1, dtype=np.int32)
    down_c = np.full((nrows, ncols), -1, dtype=np.int32)

    for dr, dc, dist in offsets:
        r0, r1 = max(0, -dr), nrows - max(0, dr)
        c0, c1 = max(0, -dc), ncols - max(0, dc)
        drop = (dem60_s[r0:r1, c0:c1] - dem60_s[r0 + dr : r1 + dr, c0 + dc : c1 + dc]) / dist
        better = drop > best_slope[r0:r1, c0:c1]
        best_slope[r0:r1, c0:c1] = np.where(better, drop, best_slope[r0:r1, c0:c1])
        rr, cc = np.meshgrid(np.arange(r0, r1), np.arange(c0, c1), indexing="ij")
        down_r[r0:r1, c0:c1] = np.where(better, rr + dr, down_r[r0:r1, c0:c1])
        down_c[r0:r1, c0:c1] = np.where(better, cc + dc, down_c[r0:r1, c0:c1])

    flow_acc = np.ones((nrows, ncols), dtype=np.float64)
    flat_order = np.argsort(dem60_s.ravel())[::-1]
    dr_f = down_r.ravel()
    dc_f = down_c.ravel()
    fa_f = flow_acc.ravel()
    val_f = val60.ravel()
    for idx in flat_order:
        if not val_f[idx]:
            continue
        nr = dr_f[idx]
        if nr >= 0:
            fa_f[nr * ncols + dc_f[idx]] += fa_f[idx]

    flow_acc = fa_f.reshape((nrows, ncols))
    sca = (flow_acc * cell_area60) / dx60
    twi60 = np.log(sca / np.maximum(np.tan(slope_rad), 0.005))
    tf60 = rasterio.Affine(tf30.a * 2.0, tf30.b, tf30.c, tf30.d, tf30.e * 2.0, tf30.f)

    return {
        "dem60": dem60,
        "val60": val60,
        "slope_deg": slope_deg60,
        "tpi": tpi60,
        "twi": twi60,
        "log_fa": np.log1p(flow_acc),
        "tf60": tf60,
        "crs": crs,
        "shape": (nrows, ncols),
        "med_val": med_val,
    }


def make_recommendation(row):
    recs = []
    if row["walk_500m_coverage_pct"] < 50.0 or row["est_walk_dist_m"] > 500.0:
        recs.append("Tambah rute feeder/halte pengumpan KRL/BRT")
    if row["green_ratio"] < 2.0:
        recs.append("Bangun taman mikro & sumur resapan")
    if row["dist_to_water_m"] < 250 or row["twi_mean"] >= 10.5:
        recs.append("Normalisasi drainase/tanggul & kolam retensi")
    return "; ".join(recs) if recs else "Optimasi akses pejalan kaki & drainase"


def reverse_geocode_centroids(rows: list):
    cache_path = DATA_DIR / "area_label_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    needed = {r["h3_id"]: (r["lat"], r["lon"]) for r in rows if not cache.get(r["h3_id"], {}).get("area_label")}
    if needed:
        print(f"[GEOCODE] Reverse-geocoding {len(needed)} priority/simulator centroids...")
        for i, (hid, (lat, lon)) in enumerate(needed.items(), 1):
            url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=16&addressdetails=1&accept-language=id"
            req = urllib.request.Request(url, headers={"User-Agent": "JabodetabekSpatialAnalytics/1.0 (https://iiijul.id)"})
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                addr = data.get("address", {})
                kel = addr.get("village") or addr.get("suburb") or addr.get("neighbourhood") or addr.get("quarter") or ""
                kec = addr.get("city_district") or addr.get("municipality") or addr.get("district") or ""
                label = f"{kel}, {kec}" if (kel and kec and kel.lower() != kec.lower()) else (kel or kec or "Kawasan Jabodetabek")
                cache[hid] = {"kelurahan": kel, "kecamatan": kec, "area_label": label}
                print(f"  [{i}/{len(needed)}] {hid} -> {label}")
            except Exception as e:
                print(f"  [{i}/{len(needed)}] {hid} ERR: {e}")
                cache[hid] = {"kelurahan": "", "kecamatan": "", "area_label": ""}
            time.sleep(1.05)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    return cache


def export_compact_geojson(gdf: gpd.GeoDataFrame, cols: list, out_path: Path):
    """Export compact 5-decimal GeoJSON to minimize browser payload for ~8,500 H3 cells."""
    feats = []
    for _, row in gdf.iterrows():
        geom = row.geometry
        if geom.geom_type == "Polygon":
            coords = [[[round(x, 5), round(y, 5)] for x, y in geom.exterior.coords]]
            g_dict = {"type": "Polygon", "coordinates": coords}
        else:
            # MultiPolygon fallback
            polys = [[[[round(x, 5), round(y, 5)] for x, y in p.exterior.coords]] for p in geom.geoms]
            g_dict = {"type": "MultiPolygon", "coordinates": polys}
        props = {}
        for c in cols:
            v = row[c]
            if isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating,)):
                v = round(float(v), 2)
            props[c] = v
        feats.append({"type": "Feature", "properties": props, "geometry": g_dict})
    payload = {"type": "FeatureCollection", "features": feats}
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[EXPORT] Compact GeoJSON: {out_path.name} ({out_path.stat().st_size / 1e6:.2f} MB, {len(feats):,} hexagons)")


def build_og_image(h3_gdf: gpd.GeoDataFrame, summary: dict):
    s = summary["stats"]
    cmap = LinearSegmentedColormap.from_list("swiss_flood", ["#1B6B46", "#EAB308", "#EA580C", "#C41E14"])
    fig, ax = plt.subplots(figsize=(6.0, 5.2), dpi=150)
    fig.patch.set_facecolor("#F7F7F5")
    ax.set_facecolor("#F7F7F5")
    h3_gdf.plot(column="flood_prob_pct", cmap=cmap, vmin=15, vmax=85, edgecolor="#111111", linewidth=0.08, ax=ax)
    t10 = summary["top10_priority"]
    ax.scatter([r["lon"] for r in t10], [r["lat"] for r in t10], s=36, facecolor="#FFFFFF", edgecolor="#111111", linewidth=1.3, zorder=5)
    ax.set_axis_off()
    plt.tight_layout(pad=0.08)
    tmp = Path("/tmp/jabo_og_map.png")
    fig.savefig(tmp, dpi=150, facecolor="#F7F7F5", bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#F7F7F5")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 8], fill="#111111")
    draw.rectangle([60, 56, 74, 70], fill="#C41E14")

    def font(size, bold=False):
        idx = 1 if bold else 0
        for p in ["/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc"]:
            if Path(p).exists():
                try:
                    return ImageFont.truetype(p, size, index=idx)
                except Exception:
                    return ImageFont.truetype(p, size)
        return ImageFont.load_default()

    f_kicker = font(18, False)
    f_title = font(48, True)
    f_sub = font(21, False)
    f_num = font(32, True)
    f_lbl = font(15, False)
    f_foot = font(17, True)

    map_img = Image.open(tmp).convert("RGB")
    map_img.thumbnail((540, 455), Image.Resampling.LANCZOS)
    img.paste(map_img, (W - map_img.width - 48, 46))

    draw.text((88, 52), "PORTFOLIO #05  ·  JABODETABEK GEOAI (13 WILAYAH)", fill="#6C6C68", font=f_kicker)
    draw.text((60, 108), "Jabodetabek Spatial", fill="#111111", font=f_title)
    draw.text((60, 164), "Analytics & GeoAI", fill="#111111", font=f_title)

    draw.text((60, 238), f"Pemetaan {s['total_hexagons']:,} heksagon H3 Res 8 lintas".replace(",", "."), fill="#3A3A38", font=f_sub)
    draw.text((60, 268), "DKI Jakarta, Jawa Barat, & Banten: hidrologi", fill="#3A3A38", font=f_sub)
    draw.text((60, 298), "hulu-hilir DEM 30m, akses KRL/BRT, & ML banjir.", fill="#3A3A38", font=f_sub)

    draw.line([(60, 354), (575, 354)], fill="#DCDCD8", width=2)

    kpis = [
        (f"{s['total_population']/1e6:.1f} jt".replace(".", ","), "Populasi Kontur\n13 Kota/Kab"),
        (f"{s['underserved_pct']:.1f}%".replace(".", ","), "Di luar 500 m\njalan kaki halte"),
        (f"{s['best_flood_roc_auc']:.2f}".replace(".", ","), "ROC-AUC Banjir\n(Spatial CV)"),
    ]
    kx = 60
    for val, lbl in kpis:
        draw.rectangle([kx, 384, kx + 3, 464], fill="#111111")
        draw.text((kx + 14, 380), val, fill="#111111", font=f_num)
        draw.text((kx + 14, 424), lbl, fill="#6C6C68", font=f_lbl)
        kx += 178

    draw.line([(60, 540), (W - 60, 540)], fill="#111111", width=2)
    draw.text((60, 560), "iiijul.id/jabodetabek-spatial-analytics", fill="#111111", font=f_foot)
    draw.text((W - 365, 560), "in litera, in cortice  ·  H3 Res 8", fill="#6C6C68", font=f_kicker)

    out_path = BASE / "assets" / "og-image.png"
    img.save(out_path, optimize=True)
    print(f"[EXPORT] OG Image: {out_path.name} ({out_path.stat().st_size / 1024:.1f} KB)")


def main():
    print("=== STEP 2: BUILD JABODETABEK H3 RES 8 GEOAI PIPELINE ===")
    admin = gpd.read_file(DATA_DIR / "jabodetabek_admin.gpkg").to_crs(CRS_WGS84)
    union_geom = admin.geometry.union_all()
    area_km2 = round(float(admin.to_crs(CRS_UTM48S).geometry.area.sum() / 1e6), 1)

    # 1. Generate H3 Res 8 grid
    cells = sorted(list(h3.geo_to_cells(mapping(union_geom), res=H3_RES)))
    polys = [Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)]) for c in cells]
    h3_gdf = gpd.GeoDataFrame({"h3_id": cells}, geometry=polys, crs=CRS_WGS84)
    h3_utm = h3_gdf.to_crs(CRS_UTM48S)
    h3_utm["cell_area_m2"] = h3_utm.geometry.area
    centroids_utm = h3_utm[["h3_id", "geometry"]].copy()
    centroids_utm["geometry"] = h3_utm.geometry.centroid
    centroids_wgs = centroids_utm.to_crs(CRS_WGS84)
    h3_gdf["lat"] = np.round(centroids_wgs.geometry.y.values, 5)
    h3_gdf["lon"] = np.round(centroids_wgs.geometry.x.values, 5)

    adm_join = gpd.sjoin(centroids_wgs, admin[["kota", "provinsi", "geometry"]], how="left", predicate="within")
    adm_first = adm_join.groupby("h3_id")[["kota", "provinsi"]].first()
    h3_gdf["kota"] = h3_gdf["h3_id"].map(adm_first["kota"]).fillna("Jabodetabek")
    h3_gdf["provinsi"] = h3_gdf["h3_id"].map(adm_first["provinsi"]).fillna("Jabodetabek")
    print(f"[1/6] H3 Res 8 Grid: {len(h3_gdf):,} hexagons across {len(admin)} cities/regencies ({area_km2:,.1f} km2)")

    # 2. Kontur Population exact H3 join
    kontur = gpd.read_file(DATA_DIR / "jabodetabek_kontur_pop.gpkg")
    pop_map = kontur.set_index("h3")["population"]
    h3_gdf["population"] = h3_gdf["h3_id"].map(pop_map).fillna(0).astype(int)

    # 3. OSM Transit (DBSCAN 30 m deduplication), Rail, POI, Green, Water
    transit_raw = gpd.read_file(DATA_DIR / "transit_all.gpkg").to_crs(CRS_UTM48S)
    coords_xy = np.column_stack([transit_raw.geometry.x.values, transit_raw.geometry.y.values])
    db = DBSCAN(eps=DEDUP_RADIUS_M, min_samples=1).fit(coords_xy)
    dedup_df = pd.DataFrame({"x": coords_xy[:, 0], "y": coords_xy[:, 1], "cid": db.labels_}).groupby("cid", as_index=False)[["x", "y"]].mean()
    transit_dedup = gpd.GeoDataFrame(dedup_df, geometry=gpd.points_from_xy(dedup_df["x"], dedup_df["y"]), crs=CRS_UTM48S)
    raw_stop_n, dedup_stop_n = len(transit_raw), len(transit_dedup)
    print(f"[2/6] Transit dedup (30m): {raw_stop_n:,} raw -> {dedup_stop_n:,} unique (-{(1 - dedup_stop_n/raw_stop_n)*100:.1f}%)")

    rail = gpd.read_file(DATA_DIR / "rail_stations.gpkg").to_crs(CRS_WGS84)
    # Deduplicate rail stations within 120 m (multiple platforms/entrances at same station)
    rail_utm = rail.to_crs(CRS_UTM48S)
    r_xy = np.column_stack([rail_utm.geometry.x.values, rail_utm.geometry.y.values])
    rdb = DBSCAN(eps=120.0, min_samples=1).fit(r_xy)
    rail["rcid"] = rdb.labels_
    rail_dedup_rows = []
    for cid, grp in rail.groupby("rcid"):
        names = [n for n in grp["name"].astype(str) if n.strip()]
        best_name = names[0] if names else "Stasiun Rel"
        rail_dedup_rows.append({"name": best_name, "geometry": grp.geometry.iloc[0]})
    rail_dedup = gpd.GeoDataFrame(rail_dedup_rows, crs=CRS_WGS84)
    rail_dedup.to_file(OUT_DIR / "transit_stations.geojson", driver="GeoJSON")
    rail_dedup_utm = rail_dedup.to_crs(CRS_UTM48S)
    print(f"      Rail stations (dedup 120m): {len(rail):,} -> {len(rail_dedup):,} stations")

    pois_utm = gpd.read_file(DATA_DIR / "pois.gpkg").to_crs(CRS_UTM48S)
    green_utm = gpd.read_file(DATA_DIR / "green_areas.gpkg").to_crs(CRS_UTM48S)
    water_utm = gpd.read_file(DATA_DIR / "water_bodies.gpkg").to_crs(CRS_UTM48S)

    t_cnt = gpd.sjoin(transit_dedup[["geometry"]], h3_utm[["h3_id", "geometry"]], how="inner", predicate="within").groupby("h3_id").size()
    p_cnt = gpd.sjoin(pois_utm[["geometry"]], h3_utm[["h3_id", "geometry"]], how="inner", predicate="within").groupby("h3_id").size()
    h3_gdf["transit_count"] = h3_gdf["h3_id"].map(t_cnt).fillna(0).astype(int)
    h3_gdf["poi_count"] = h3_gdf["h3_id"].map(p_cnt).fillna(0).astype(int)

    def nearest_m(target_gdf):
        j = gpd.sjoin_nearest(centroids_utm[["h3_id", "geometry"]], target_gdf[["geometry"]], how="left", distance_col="dist_m")
        return j.groupby("h3_id")["dist_m"].min()

    h3_gdf["dist_to_transit_m"] = h3_gdf["h3_id"].map(nearest_m(transit_dedup)).round(1)
    h3_gdf["est_walk_dist_m"] = (h3_gdf["dist_to_transit_m"] * WALK_DETOUR_FACTOR).round(1)
    h3_gdf["dist_to_rail_m"] = h3_gdf["h3_id"].map(nearest_m(rail_dedup_utm)).round(1)
    h3_gdf["dist_to_water_m"] = h3_gdf["h3_id"].map(nearest_m(water_utm)).round(1)

    # Fractional 500 m walking-equivalent coverage
    walk_buf = gpd.GeoDataFrame(geometry=[transit_dedup.geometry.buffer(WALK_EUCLIDEAN_EQ_M).union_all()], crs=CRS_UTM48S)
    cov_inter = gpd.overlay(h3_utm[["h3_id", "cell_area_m2", "geometry"]], walk_buf, how="intersection")
    cov_inter["cov_m2"] = cov_inter.geometry.area
    cov_map = cov_inter.groupby("h3_id")["cov_m2"].sum()
    h3_gdf["walk_500m_coverage_pct"] = (h3_gdf["h3_id"].map(cov_map).fillna(0.0) / h3_utm["cell_area_m2"].values * 100.0).clip(0, 100).round(1)
    h3_gdf["underserved_pop"] = np.round(h3_gdf["population"].values * (1.0 - h3_gdf["walk_500m_coverage_pct"].values / 100.0)).astype(int)
    h3_gdf["pop_per_transit"] = (h3_gdf["population"] / (h3_gdf["transit_count"] + 1)).round(1)

    # Green ratio & water area %
    green_u = gpd.GeoDataFrame(geometry=[green_utm.geometry.union_all()], crs=CRS_UTM48S)
    g_inter = gpd.overlay(h3_utm[["h3_id", "cell_area_m2", "geometry"]], green_u, how="intersection")
    g_inter["g_m2"] = g_inter.geometry.area
    h3_gdf["green_ratio"] = (h3_gdf["h3_id"].map(g_inter.groupby("h3_id")["g_m2"].sum()).fillna(0.0) / h3_utm["cell_area_m2"].values * 100.0).clip(0, 100).round(2)

    w_polys = water_utm[water_utm.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    if len(w_polys):
        w_u = gpd.GeoDataFrame(geometry=[w_polys.geometry.union_all()], crs=CRS_UTM48S)
        w_inter = gpd.overlay(h3_utm[["h3_id", "cell_area_m2", "geometry"]], w_u, how="intersection")
        w_inter["w_m2"] = w_inter.geometry.area
        h3_gdf["water_area_pct"] = (h3_gdf["h3_id"].map(w_inter.groupby("h3_id")["w_m2"].sum()).fillna(0.0) / h3_utm["cell_area_m2"].values * 100.0).clip(0, 100).round(2)
    else:
        h3_gdf["water_area_pct"] = 0.0

    print(f"[3/6] Computing Hulu-Hilir DEM Hydrology (D8 TWI/TPI) across {len(h3_gdf):,} hexagons...")
    hydro = compute_hydrology_from_dem(DATA_DIR / "jabodetabek_dem_30m.tif")

    # Fast vectorized pixel-to-hexagon aggregation via rasterized cell index
    from rasterio.features import rasterize
    h3_dem_crs = h3_gdf.to_crs(hydro["crs"])
    shapes = ((geom, idx + 1) for idx, geom in enumerate(h3_dem_crs.geometry))
    cell_raster = rasterize(shapes, out_shape=hydro["shape"], transform=hydro["tf60"], fill=0, dtype="int32")

    valid_mask = (cell_raster > 0) & hydro["val60"]
    c_ids = cell_raster[valid_mask] - 1
    df_px = pd.DataFrame(
        {
            "cid": c_ids,
            "elev": hydro["dem60"][valid_mask],
            "slope": hydro["slope_deg"][valid_mask],
            "twi": hydro["twi"][valid_mask],
            "tpi": hydro["tpi"][valid_mask],
            "log_fa": hydro["log_fa"][valid_mask],
            "low5": (hydro["dem60"][valid_mask] < 5.0).astype(np.float32) * 100.0,
        }
    )
    agg = df_px.groupby("cid").agg(
        elev_mean_m=("elev", "mean"),
        elev_min_m=("elev", "min"),
        elev_p10_m=("elev", lambda x: np.percentile(x, 10)),
        elev_std_m=("elev", "std"),
        slope_mean_deg=("slope", "mean"),
        twi_mean=("twi", "mean"),
        twi_p90=("twi", lambda x: np.percentile(x, 90)),
        tpi_mean=("tpi", "mean"),
        log_flow_acc_p95=("log_fa", lambda x: np.percentile(x, 95)),
        low_lying_5m_pct=("low5", "mean"),
    )
    for col, digits in [
        ("elev_mean_m", 1), ("elev_min_m", 1), ("elev_p10_m", 1), ("elev_std_m", 2),
        ("slope_mean_deg", 2), ("twi_mean", 2), ("twi_p90", 2), ("tpi_mean", 3),
        ("log_flow_acc_p95", 2), ("low_lying_5m_pct", 1),
    ]:
        s_col = pd.Series(range(len(h3_gdf))).map(agg[col])
        h3_gdf[col] = s_col.fillna(s_col.median()).round(digits).values

    # 4. Spatial lag via fast H3 ring-1 lookup
    idx_df = h3_gdf.set_index("h3_id")
    id_set = set(idx_df.index)
    nbr_map = {c: [n for n in h3.grid_disk(c, 1) if n != c and n in id_set] for c in h3_gdf["h3_id"]}

    def h3_lag(col, digits=2):
        arr = idx_df[col].to_dict()
        return np.round([np.mean([arr[n] for n in nbr_map[c]]) if nbr_map[c] else arr[c] for c in h3_gdf["h3_id"]], digits)

    h3_gdf["nbr_transit_avg"] = h3_lag("transit_count", 2)
    h3_gdf["nbr_green_avg"] = h3_lag("green_ratio", 2)
    h3_gdf["nbr_poi_avg"] = h3_lag("poi_count", 2)
    h3_gdf["nbr_pop_avg"] = h3_lag("population", 1)
    h3_gdf["nbr_elev_mean"] = h3_lag("elev_mean_m", 2)
    h3_gdf["elev_diff_nbr"] = np.round(h3_gdf["elev_mean_m"] - h3_gdf["nbr_elev_mean"], 2)
    h3_gdf["nbr_twi_mean"] = h3_lag("twi_mean", 2)

    # 5. Flood reports spatial-temporal deduplication
    flood_gdf = gpd.read_file(DATA_DIR / "jabodetabek_flood_reports.gpkg").to_crs(CRS_WGS84)
    coord_key = flood_gdf.geometry.x.round(4).astype(str) + "," + flood_gdf.geometry.y.round(4).astype(str)
    spam_coords = set(coord_key.value_counts()[lambda s: s > 50].index)
    flood_clean = flood_gdf[~coord_key.isin(spam_coords)].copy()
    fl_join = gpd.sjoin(flood_clean[["created_at", "geometry"]], h3_gdf[["h3_id", "geometry"]], how="inner", predicate="within")
    fl_unique = fl_join.drop_duplicates(subset=["h3_id", "created_at"])
    fl_cnt = fl_unique.groupby("h3_id").size()
    h3_gdf["flood_reports_count"] = h3_gdf["h3_id"].map(fl_cnt).fillna(0).astype(int)
    h3_gdf["is_flood_prone"] = (h3_gdf["flood_reports_count"] >= 1).astype(int)
    print(f"[4/6] Flood reports dedup: {int(h3_gdf['flood_reports_count'].sum()):,} unique cell-days | {int(h3_gdf['is_flood_prone'].sum()):,} / {len(h3_gdf):,} cells")

    # Vulnerability index & GeoAI K-Means Clustering (k=4)
    raw_v = (
        0.35 * (0.65 * h3_gdf["dist_to_transit_m"].rank(pct=True) + 0.35 * h3_gdf["dist_to_rail_m"].rank(pct=True))
        + 0.20 * (0.60 * h3_gdf["poi_count"].rank(pct=True) + 0.40 * h3_gdf["nbr_poi_avg"].rank(pct=True))
        + 0.25 * (1.0 - (0.65 * h3_gdf["green_ratio"].rank(pct=True) + 0.35 * h3_gdf["nbr_green_avg"].rank(pct=True)))
        + 0.20 * (1.0 - h3_gdf["dist_to_water_m"].rank(pct=True))
    )
    h3_gdf["vulnerability_index"] = np.round(raw_v * 100.0, 1)

    cl_feats = ["transit_count", "dist_to_transit_m", "dist_to_rail_m", "poi_count", "green_ratio", "dist_to_water_m", "nbr_transit_avg", "nbr_green_avg"]
    X_cl = StandardScaler().fit_transform(np.log1p(h3_gdf[cl_feats].clip(lower=0)))
    km = KMeans(n_clusters=4, random_state=42, n_init=20)
    cl_raw = km.fit_predict(X_cl)
    sil = round(float(silhouette_score(X_cl, cl_raw, sample_size=min(3000, len(X_cl)), random_state=42)), 4)

    # Order clusters semantically by (avg_transit, avg_green, avg_vuln)
    tmp_cl = pd.DataFrame({"c": cl_raw, "tr": h3_gdf["transit_count"], "gr": h3_gdf["green_ratio"], "vu": h3_gdf["vulnerability_index"]})
    c_prof = tmp_cl.groupby("c").mean()
    hub_c = int(c_prof["tr"].idxmax())
    rem = [c for c in c_prof.index if c != hub_c]
    green_c = int(c_prof.loc[rem, "gr"].idxmax())
    rem = [c for c in rem if c != green_c]
    desert_c = int(c_prof.loc[rem, "vu"].idxmax())
    dense_c = [c for c in rem if c != desert_c][0]
    label_map = {
        hub_c: "Pusat Transit & Aktivitas Padat",
        green_c: "Zona Terlayani & Relatif Hijau",
        desert_c: "Transit Desert & Rentan Hujan",
        dense_c: "Permukiman Padat Minim RTH",
    }
    h3_gdf["cluster_label"] = pd.Series(cl_raw).map(label_map).values

    # 6. Dual Supervised Spatial ML (5-Fold Spatial Block GroupKFold)
    print("[5/6] Training & benchmarking Dual Spatial ML (5-Fold Spatial Block CV)...")
    spatial_blocks = KMeans(n_clusters=5, random_state=42, n_init=20).fit_predict(h3_gdf[["lat", "lon"]])
    gkf = GroupKFold(n_splits=5)

    # Model 1: Flood Risk Classification (Pure Physical-Hydrological)
    fl_features = [
        "elev_mean_m", "elev_min_m", "elev_p10_m", "elev_std_m", "slope_mean_deg",
        "twi_mean", "twi_p90", "tpi_mean", "log_flow_acc_p95", "low_lying_5m_pct",
        "elev_diff_nbr", "nbr_twi_mean", "dist_to_water_m", "water_area_pct",
        "green_ratio", "nbr_green_avg",
    ]
    X_fl = h3_gdf[fl_features].copy()
    y_fl = h3_gdf["is_flood_prone"].values

    fl_models = {
        "Logistic Regression": Pipeline([("scaler", StandardScaler()), ("model", LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000, random_state=42))]),
        "Random Forest": RandomForestClassifier(n_estimators=220, max_depth=7, min_samples_leaf=12, class_weight="balanced", random_state=42, n_jobs=-1),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=140, max_depth=3, learning_rate=0.04, min_samples_leaf=12, random_state=42),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=150, max_depth=4, learning_rate=0.04, min_samples_leaf=15, class_weight="balanced", random_state=42),
    }
    fl_rows, fl_oof = [], {}
    for name, mdl in fl_models.items():
        proba = cross_val_predict(mdl, X_fl, y_fl, cv=gkf, groups=spatial_blocks, method="predict_proba")[:, 1]
        pred = (proba >= 0.5).astype(int)
        fl_oof[name] = proba
        fl_rows.append({
            "model": name,
            "roc_auc": round(float(roc_auc_score(y_fl, proba)), 4),
            "pr_auc": round(float(average_precision_score(y_fl, proba)), 4),
            "f1": round(float(f1_score(y_fl, pred)), 4),
            "accuracy": round(float(accuracy_score(y_fl, pred)), 4),
        })
    fl_bench_df = pd.DataFrame(fl_rows).sort_values("roc_auc", ascending=False).reset_index(drop=True)
    best_fl_name = fl_bench_df.loc[0, "model"]
    best_fl_mdl = fl_models[best_fl_name]
    best_fl_mdl.fit(X_fl, y_fl)
    h3_gdf["flood_prob_pct"] = np.round(fl_oof[best_fl_name] * 100.0, 1)

    perm_fl = permutation_importance(best_fl_mdl, X_fl, y_fl, scoring="roc_auc", n_repeats=10, random_state=42, n_jobs=-1)
    fl_fi_df = pd.DataFrame({"feature": fl_features, "importance": np.round(perm_fl.importances_mean, 4), "std": np.round(perm_fl.importances_std, 4)}).sort_values("importance", ascending=False).head(10).reset_index(drop=True)

    # Model 2: Transit Deficit Regression
    tr_features = ["population", "nbr_pop_avg", "poi_count", "nbr_poi_avg", "dist_to_rail_m", "green_ratio", "nbr_green_avg", "dist_to_water_m"]
    X_tr = h3_gdf[tr_features].copy()
    y_tr = h3_gdf["transit_count"].values
    tr_models = {
        "Ridge Regression": Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=10.0))]),
        "Random Forest": RandomForestRegressor(n_estimators=200, max_depth=8, min_samples_leaf=8, random_state=42, n_jobs=-1),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=160, max_depth=3, learning_rate=0.05, random_state=42),
        "HistGradientBoosting": HistGradientBoostingRegressor(max_iter=160, max_depth=4, learning_rate=0.05, random_state=42),
    }
    tr_rows, tr_oof = [], {}
    for name, mdl in tr_models.items():
        pred = np.clip(cross_val_predict(mdl, X_tr, y_tr, cv=gkf, groups=spatial_blocks), 0, None)
        tr_oof[name] = pred
        tr_rows.append({
            "model": name,
            "r2": round(float(r2_score(y_tr, pred)), 4),
            "mae": round(float(mean_absolute_error(y_tr, pred)), 3),
            "rmse": round(float(root_mean_squared_error(y_tr, pred)), 3),
        })
    tr_bench_df = pd.DataFrame(tr_rows).sort_values("rmse").reset_index(drop=True)
    best_tr_name = tr_bench_df.loc[0, "model"]
    best_tr_mdl = tr_models[best_tr_name]
    best_tr_mdl.fit(X_tr, y_tr)
    h3_gdf["predicted_ideal_transit"] = np.round(tr_oof[best_tr_name], 1)
    h3_gdf["transit_deficit"] = np.round(h3_gdf["predicted_ideal_transit"] - h3_gdf["transit_count"], 1)

    perm_tr = permutation_importance(best_tr_mdl, X_tr, y_tr, n_repeats=10, random_state=42, n_jobs=-1)
    tr_fi_df = pd.DataFrame({"feature": tr_features, "importance": np.round(perm_tr.importances_mean, 4), "std": np.round(perm_tr.importances_std, 4)}).sort_values("importance", ascending=False).reset_index(drop=True)

    # Top 10 Priority & Top 15 Simulator
    active = h3_gdf[h3_gdf["population"] >= 5000].copy()
    active["integrated_priority_score"] = (
        0.35 * active["vulnerability_index"].rank(pct=True)
        + 0.30 * active["underserved_pop"].rank(pct=True)
        + 0.20 * active["transit_deficit"].rank(pct=True)
        + 0.15 * active["flood_prob_pct"].rank(pct=True)
    ) * 100.0
    active["integrated_priority_score"] = active["integrated_priority_score"].round(1)
    top10 = active.sort_values("integrated_priority_score", ascending=False).head(10).copy()
    top10["rank"] = range(1, len(top10) + 1)
    top10["rekomendasi"] = top10.apply(make_recommendation, axis=1)

    cand = h3_gdf[(h3_gdf["population"] >= 5000) & (h3_gdf["transit_deficit"] > 0)].copy()
    cand["impact_priority_score"] = (
        0.50 * cand["transit_deficit"].rank(pct=True)
        + 0.35 * cand["underserved_pop"].rank(pct=True)
        + 0.15 * cand["vulnerability_index"].rank(pct=True)
    ) * 100.0
    cand["impact_priority_score"] = cand["impact_priority_score"].round(1)
    top15 = cand.sort_values("impact_priority_score", ascending=False).head(15).copy()
    top15["sim_rank"] = range(1, len(top15) + 1)

    top10_recs = top10[[
        "rank", "h3_id", "kota", "provinsi", "lat", "lon", "population", "underserved_pop",
        "walk_500m_coverage_pct", "elev_mean_m", "twi_mean", "flood_reports_count",
        "flood_prob_pct", "dist_to_transit_m", "est_walk_dist_m", "transit_deficit",
        "green_ratio", "vulnerability_index", "integrated_priority_score", "rekomendasi",
    ]].to_dict(orient="records")

    top15_recs = top15[[
        "sim_rank", "h3_id", "kota", "provinsi", "lat", "lon", "population", "underserved_pop",
        "walk_500m_coverage_pct", "transit_count", "predicted_ideal_transit", "transit_deficit",
        "dist_to_transit_m", "est_walk_dist_m", "dist_to_rail_m", "poi_count", "nbr_poi_avg",
        "green_ratio", "nbr_green_avg", "dist_to_water_m", "elev_mean_m", "elev_min_m",
        "slope_mean_deg", "twi_mean", "tpi_mean", "flood_reports_count", "flood_prob_pct",
        "vulnerability_index", "impact_priority_score",
    ]].to_dict(orient="records")

    area_cache = reverse_geocode_centroids(top10_recs + top15_recs)
    for r in top10_recs + top15_recs:
        info = area_cache.get(r["h3_id"], {})
        r["kelurahan"] = info.get("kelurahan", "")
        r["kecamatan"] = info.get("kecamatan", "")
        r["area_label"] = info.get("area_label", "")

    tot_pop = int(h3_gdf["population"].sum())
    und_pop = int(h3_gdf["underserved_pop"].sum())
    high_fl = h3_gdf[h3_gdf["flood_prob_pct"] >= 60.0]

    # Top province/city in top 10
    top10_kota_counts = pd.Series([r["kota"] for r in top10_recs]).value_counts()
    top_kota_name = str(top10_kota_counts.index[0])
    top_kota_cnt = int(top10_kota_counts.iloc[0])

    spatial_stats = {
        "pipeline_version": "2.0-jabodetabek",
        "region_name": "Jabodetabek (13 Kota/Kabupaten)",
        "area_km2": area_km2,
        "total_hexagons": int(len(h3_gdf)),
        "h3_resolution": H3_RES,
        "kmeans_k": 4,
        "silhouette_score": sil,
        "raw_transit_nodes": int(raw_stop_n),
        "dedup_transit_stops": int(dedup_stop_n),
        "rail_stations_count": int(len(rail_dedup)),
        "total_population": tot_pop,
        "underserved_population_500m": und_pop,
        "underserved_pct": round(und_pop / tot_pop * 100.0, 1),
        "total_flood_reports": int(h3_gdf["flood_reports_count"].sum()),
        "flood_prone_cells": int(h3_gdf["is_flood_prone"].sum()),
        "best_flood_model": best_fl_name,
        "best_flood_roc_auc": float(fl_bench_df.loc[0, "roc_auc"]),
        "best_flood_pr_auc": float(fl_bench_df.loc[0, "pr_auc"]),
        "best_flood_f1": float(fl_bench_df.loc[0, "f1"]),
        "best_ml_model": best_tr_name,
        "best_ml_r2": float(tr_bench_df.loc[0, "r2"]),
        "best_ml_mae": float(tr_bench_df.loc[0, "mae"]),
        "best_ml_rmse": float(tr_bench_df.loc[0, "rmse"]),
        "high_flood_cells_60pct": int(len(high_fl)),
        "transit_stops_flood_risk": int(high_fl["transit_count"].sum()),
        "population_flood_risk": int(high_fl["population"].sum()),
        "top10_leading_kota": top_kota_name,
        "top10_leading_count": top_kota_cnt,
    }

    flood_hotspots = h3_gdf[h3_gdf["flood_reports_count"] >= 3][
        ["h3_id", "kota", "provinsi", "lat", "lon", "flood_reports_count", "elev_mean_m", "twi_mean", "flood_prob_pct"]
    ].to_dict(orient="records")

    summary = {
        "stats": spatial_stats,
        "flood_benchmark": {
            "cv_strategy": "5-Fold Spatial Block GroupKFold",
            "target": "is_flood_prone (hari banjir unik PetaBencana >= 1)",
            "features_note": "16 fitur fisik-hidrologis murni (DEM 30m, D8 TWI/TPI, luas badan air & RTH) lintas DAS hulu-hilir Jabodetabek",
            "best_model": best_fl_name,
            "models": fl_bench_df.to_dict(orient="records"),
        },
        "model_benchmark": {
            "cv_strategy": "5-Fold Spatial Block GroupKFold",
            "target": "transit_count (deduplikasi 30m)",
            "best_model": best_tr_name,
            "models": tr_bench_df.to_dict(orient="records"),
        },
        "feature_importance": tr_fi_df.to_dict(orient="records"),
        "flood_feature_importance": fl_fi_df.to_dict(orient="records"),
        "top10_priority": top10_recs,
        "top15_sim": top15_recs,
        "flood_hotspots": flood_hotspots,
    }

    # Export compact GeoJSON + summary.json + OG image
    print("[6/6] Exporting compact web assets & Swiss OG image...")
    compact_cols = [
        "h3_id", "kota", "provinsi", "lat", "lon", "cluster_label", "vulnerability_index",
        "transit_count", "predicted_ideal_transit", "transit_deficit",
        "dist_to_transit_m", "est_walk_dist_m", "walk_500m_coverage_pct",
        "dist_to_rail_m", "poi_count", "nbr_poi_avg",
        "green_ratio", "nbr_green_avg", "dist_to_water_m",
        "population", "underserved_pop",
        "elev_mean_m", "elev_min_m", "slope_mean_deg", "twi_mean",
        "flood_reports_count", "flood_prob_pct",
    ]
    export_compact_geojson(h3_gdf, compact_cols, OUT_DIR / "jabodetabek_h3_results.geojson")
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    build_og_image(h3_gdf, summary)

    print("\n================ JABODETABEK v2.0 RESULTS ================")
    print(f"Hexagons (H3 Res 8): {len(h3_gdf):,} | Area: {area_km2:,.1f} km2")
    print(f"Population         : {tot_pop:,} | Underserved 500m walk: {und_pop:,} ({und_pop/tot_pop*100:.1f}%)")
    print(f"Transit Stops      : {raw_stop_n:,} raw -> {dedup_stop_n:,} unique | Rail: {len(rail_dedup):,}")
    print(f"Flood ML Best      : {best_fl_name} | ROC-AUC={fl_bench_df.loc[0,'roc_auc']:.4f} | PR-AUC={fl_bench_df.loc[0,'pr_auc']:.4f} | F1={fl_bench_df.loc[0,'f1']:.4f}")
    print(f"Transit ML Best    : {best_tr_name} | R2={tr_bench_df.loc[0,'r2']:.4f} | RMSE={tr_bench_df.loc[0,'rmse']:.3f}")
    print(f"Top 10 Priority    : {top_kota_cnt}/10 in {top_kota_name}")
    for r in top10_recs[:5]:
        print(f"  #{r['rank']} {r['area_label']} ({r['kota']}) | Pop {r['population']:,} | WalkCov {r['walk_500m_coverage_pct']}% | Flood {r['flood_prob_pct']}%")


if __name__ == "__main__":
    main()
