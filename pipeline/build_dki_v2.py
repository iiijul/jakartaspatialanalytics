#!/usr/bin/env python3
"""
Jakarta Spatial Analytics & GeoAI — Pipeline v2.0
Deep analytical upgrades over v1.0:
  1. OSM Transit Stop Deduplication (DBSCAN 30 m in EPSG:32748)
  2. Fractional 500 m Walking-Equivalent Coverage (385 m Euclidean = 500 m street walk at 1.3x detour)
     eliminating the binary centroid cliff in underserved_pop
  3. Hydrological Terrain Indices from Copernicus DEM 30m:
     - D8 Flow Accumulation & Topographic Wetness Index (TWI)
     - Topographic Position Index (TPI — local depression/basin detection)
     - Low-lying fraction (< 5 m dpl), Water body area %, Neighbor elevation differential
  4. Re-benchmarked Dual Supervised Spatial ML (5-Fold Spatial Block GroupKFold)
     comparing v2.0 vs v1.0 cleanly with zero target/reporting-bias leakage
"""

import json
import math
import time
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from scipy.ndimage import uniform_filter, gaussian_filter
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
)
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

CRS_WGS84 = "EPSG:4326"
CRS_UTM48S = "EPSG:32748"
WALK_DETOUR_FACTOR = 1.30
WALK_TARGET_M = 500.0
WALK_EUCLIDEAN_EQ_M = round(WALK_TARGET_M / WALK_DETOUR_FACTOR, 1)  # ~384.6 m
DEDUP_RADIUS_M = 30.0

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "pipeline" / "data_jakarta"
OUT_DIR = REPO_ROOT / "wp-plugins" / "jakarta-spatial-analytics" / "assets" / "data"


def compute_d8_twi_tpi(dem_path: Path):
    """Compute D8 Flow Accumulation, TWI, TPI, and Slope from Copernicus DEM 30m."""
    with rasterio.open(dem_path) as src:
        dem_raw = src.read(1).astype(np.float64)
        nodata = src.nodata
        transform = src.transform
        crs = src.crs
        # Approximate pixel size in meters (near equator lat -6.2: 1 deg ~ 110.6 km lat, 110.7 km lon)
        dx_m = abs(transform.a) * 110700.0
        dy_m = abs(transform.e) * 110600.0
        cell_area = dx_m * dy_m

    valid = np.isfinite(dem_raw)
    if nodata is not None:
        valid &= dem_raw != nodata
    valid &= dem_raw > -500.0

    # Fill invalid pixels with median valid elevation for filtering
    med_val = float(np.median(dem_raw[valid]))
    dem_clean = np.where(valid, dem_raw, med_val)

    # Slight smoothing to remove 30m quantization steps before gradient/D8
    dem_smooth = gaussian_filter(dem_clean, sigma=0.6)

    # Slope in radians & degrees
    gy, gx = np.gradient(dem_smooth, dy_m, dx_m)
    slope_rad = np.arctan(np.hypot(gx, gy))
    slope_deg = np.degrees(slope_rad)

    # TPI (Topographic Position Index): elevation minus local ~450m (15x15 px) mean
    local_mean = uniform_filter(dem_clean, size=15, mode="nearest")
    tpi = dem_clean - local_mean

    # D8 Flow Direction & Accumulation (topological sort descending elevation)
    nrows, ncols = dem_smooth.shape
    offsets = [
        (-1, -1, math.hypot(dx_m, dy_m)),
        (-1, 0, dy_m),
        (-1, 1, math.hypot(dx_m, dy_m)),
        (0, -1, dx_m),
        (0, 1, dx_m),
        (1, -1, math.hypot(dx_m, dy_m)),
        (1, 0, dy_m),
        (1, 1, math.hypot(dx_m, dy_m)),
    ]

    best_slope = np.zeros((nrows, ncols), dtype=np.float64)
    down_r = np.full((nrows, ncols), -1, dtype=np.int32)
    down_c = np.full((nrows, ncols), -1, dtype=np.int32)

    for dr, dc, dist in offsets:
        r0 = max(0, -dr)
        r1 = nrows - max(0, dr)
        c0 = max(0, -dc)
        c1 = ncols - max(0, dc)
        drop = (dem_smooth[r0:r1, c0:c1] - dem_smooth[r0 + dr : r1 + dr, c0 + dc : c1 + dc]) / dist
        better = drop > best_slope[r0:r1, c0:c1]
        best_slope[r0:r1, c0:c1] = np.where(better, drop, best_slope[r0:r1, c0:c1])
        rr, cc = np.meshgrid(np.arange(r0, r1), np.arange(c0, c1), indexing="ij")
        down_r[r0:r1, c0:c1] = np.where(better, rr + dr, down_r[r0:r1, c0:c1])
        down_c[r0:r1, c0:c1] = np.where(better, cc + dc, down_c[r0:r1, c0:c1])

    # Accumulate from highest elevation to lowest
    flow_acc = np.ones((nrows, ncols), dtype=np.float64)
    flat_order = np.argsort(dem_smooth.ravel())[::-1]
    dr_flat = down_r.ravel()
    dc_flat = down_c.ravel()
    fa_flat = flow_acc.ravel()
    valid_flat = valid.ravel()

    for idx in flat_order:
        if not valid_flat[idx]:
            continue
        nr = dr_flat[idx]
        if nr >= 0:
            nc = dc_flat[idx]
            fa_flat[nr * ncols + nc] += fa_flat[idx]

    flow_acc = fa_flat.reshape((nrows, ncols))
    # Specific catchment area a = (flow_acc * cell_area) / dx_m
    sca = (flow_acc * cell_area) / dx_m
    tan_beta = np.maximum(np.tan(slope_rad), 0.005)
    twi = np.log(sca / tan_beta)

    return {
        "dem": dem_raw,
        "valid": valid,
        "slope_deg": slope_deg,
        "tpi": tpi,
        "twi": twi,
        "log_flow_acc": np.log1p(flow_acc),
        "transform": transform,
        "crs": crs,
        "shape": (nrows, ncols),
    }


def make_recommendation(row):
    recs = []
    if row["walk_500m_coverage_pct"] < 50.0 or row["est_walk_dist_m"] > 500.0:
        recs.append("Tambah rute feeder/halte TransJakarta")
    if row["green_ratio"] < 2.0:
        recs.append("Bangun taman mikro & sumur resapan")
    if row["dist_to_water_m"] < 250 or row["twi_mean"] >= 10.5:
        recs.append("Normalisasi drainase/tanggul & kolam retensi")
    return "; ".join(recs) if recs else "Optimasi akses pejalan kaki & drainase"


def reverse_geocode_missing(area_cache: dict, rows: list):
    """Reverse-geocode only H3 centroids not already cached."""
    needed = {}
    for r in rows:
        hid = r["h3_id"]
        if hid not in area_cache or not area_cache[hid].get("area_label"):
            needed[hid] = (r["lat"], r["lon"])

    if not needed:
        return area_cache

    print(f"[GEOCODE] Reverse-geocoding {len(needed)} new priority/simulator centroids...")
    for idx, (hid, (lat, lon)) in enumerate(needed.items(), 1):
        url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=16&addressdetails=1&accept-language=id"
        req = urllib.request.Request(url, headers={"User-Agent": "JakartaSpatialAnalytics/2.0 (https://iiijul.id)"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            addr = data.get("address", {})
            kel = addr.get("village") or addr.get("suburb") or addr.get("neighbourhood") or addr.get("quarter") or ""
            kec = addr.get("city_district") or addr.get("municipality") or addr.get("district") or ""
            label = f"{kel}, {kec}" if (kel and kec and kel.lower() != kec.lower()) else (kel or kec or "Kawasan DKI")
            area_cache[hid] = {"kelurahan": kel, "kecamatan": kec, "area_label": label}
            print(f"  [{idx}/{len(needed)}] {hid} -> {label}")
        except Exception as e:
            print(f"  [{idx}/{len(needed)}] {hid} ERR: {e}")
            area_cache[hid] = {"kelurahan": "", "kecamatan": "", "area_label": ""}
        time.sleep(1.05)
    return area_cache


def main():
    print("=== JAKARTA SPATIAL ANALYTICS v2.0 DEEP ANALYTICAL PIPELINE ===")

    # Load existing H3 grid (preserves exact 875 hexagons, kontur pop, deduplicated flood reports, kota)
    h3_gdf = gpd.read_file(OUT_DIR / "jakarta_h3_results.geojson").to_crs(CRS_WGS84)
    h3_utm = h3_gdf.to_crs(CRS_UTM48S)
    h3_utm["cell_area_m2"] = h3_utm.geometry.area
    centroids_utm = h3_utm[["h3_id", "geometry"]].copy()
    centroids_utm["geometry"] = h3_utm.geometry.centroid

    # Load existing area_label cache from summary.json
    old_summary = json.loads((OUT_DIR / "summary.json").read_text(encoding="utf-8"))
    area_cache = {}
    for r in old_summary.get("top10_priority", []) + old_summary.get("top15_sim", []):
        if r.get("area_label"):
            area_cache[r["h3_id"]] = {
                "kelurahan": r.get("kelurahan", ""),
                "kecamatan": r.get("kecamatan", ""),
                "area_label": r.get("area_label", ""),
            }

    # ------------------------------------------------------------------
    # 1. TRANSIT STOP DEDUPLICATION (DBSCAN 30 m in UTM 48S)
    # ------------------------------------------------------------------
    transit_raw = gpd.read_file(RAW_DIR / "transit_all.gpkg").to_crs(CRS_UTM48S)
    transit_pts = transit_raw.copy()
    transit_pts["geometry"] = transit_pts.geometry.centroid
    coords_xy = np.column_stack([transit_pts.geometry.x.values, transit_pts.geometry.y.values])

    db = DBSCAN(eps=DEDUP_RADIUS_M, min_samples=1, metric="euclidean").fit(coords_xy)
    transit_pts["stop_cluster"] = db.labels_
    dedup_xy = (
        pd.DataFrame({"x": coords_xy[:, 0], "y": coords_xy[:, 1], "cid": db.labels_})
        .groupby("cid", as_index=False)[["x", "y"]]
        .mean()
    )
    transit_dedup = gpd.GeoDataFrame(
        dedup_xy,
        geometry=gpd.points_from_xy(dedup_xy["x"], dedup_xy["y"]),
        crs=CRS_UTM48S,
    )
    raw_stop_n = len(transit_pts)
    dedup_stop_n = len(transit_dedup)
    print(f"[1/4] Transit deduplication (30m): {raw_stop_n:,} raw nodes -> {dedup_stop_n:,} unique stops (-{(1 - dedup_stop_n/raw_stop_n)*100:.1f}%)")

    # Recompute transit_count & dist_to_transit_m using deduplicated stops
    t_cnt = (
        gpd.sjoin(transit_dedup[["geometry"]], h3_utm[["h3_id", "geometry"]], how="inner", predicate="within")
        .groupby("h3_id")
        .size()
    )
    h3_gdf["transit_count"] = h3_gdf["h3_id"].map(t_cnt).fillna(0).astype(int)

    t_near = (
        gpd.sjoin_nearest(centroids_utm[["h3_id", "geometry"]], transit_dedup[["geometry"]], how="left", distance_col="dist_m")
        .groupby("h3_id")["dist_m"]
        .min()
    )
    h3_gdf["dist_to_transit_m"] = h3_gdf["h3_id"].map(t_near).round(1)
    h3_gdf["est_walk_dist_m"] = (h3_gdf["dist_to_transit_m"] * WALK_DETOUR_FACTOR).round(1)

    # ------------------------------------------------------------------
    # 2. FRACTIONAL 500m WALKING-EQUIVALENT COVERAGE (No Binary Cliff!)
    # ------------------------------------------------------------------
    walk_buf_union = transit_dedup.geometry.buffer(WALK_EUCLIDEAN_EQ_M).union_all()
    walk_buf_gdf = gpd.GeoDataFrame(geometry=[walk_buf_union], crs=CRS_UTM48S)
    cov_inter = gpd.overlay(h3_utm[["h3_id", "cell_area_m2", "geometry"]], walk_buf_gdf, how="intersection")
    cov_inter["cov_m2"] = cov_inter.geometry.area
    cov_map = cov_inter.groupby("h3_id")["cov_m2"].sum()
    h3_gdf["walk_500m_coverage_pct"] = (
        (h3_gdf["h3_id"].map(cov_map).fillna(0.0) / h3_utm["cell_area_m2"].values * 100.0).clip(0, 100).round(1)
    )
    h3_gdf["underserved_pop"] = np.round(
        h3_gdf["population"].values * (1.0 - h3_gdf["walk_500m_coverage_pct"].values / 100.0)
    ).astype(int)
    h3_gdf["pop_per_transit"] = (h3_gdf["population"] / (h3_gdf["transit_count"] + 1)).round(1)

    tot_pop = int(h3_gdf["population"].sum())
    und_pop = int(h3_gdf["underserved_pop"].sum())
    print(f"[2/4] Fractional 500m walk coverage (385m eq): {und_pop:,} / {tot_pop:,} jiwa ({und_pop/tot_pop*100:.1f}%) underserved")

    # ------------------------------------------------------------------
    # 3. HYDROLOGICAL TERRAIN INDICES (TWI, TPI, Flow Acc, Water Area %)
    # ------------------------------------------------------------------
    print("[3/4] Computing D8 Flow Accumulation, TWI, TPI & Water Area % from DEM 30m...")
    hydro = compute_d8_twi_tpi(RAW_DIR / "jakarta_dem_30m.tif")

    # Water body area % per hexagon
    water_utm = gpd.read_file(RAW_DIR / "water_bodies.gpkg").to_crs(CRS_UTM48S)
    water_polys = water_utm[water_utm.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    if len(water_polys):
        water_union = gpd.GeoDataFrame(geometry=[water_polys.geometry.union_all()], crs=CRS_UTM48S)
        w_inter = gpd.overlay(h3_utm[["h3_id", "cell_area_m2", "geometry"]], water_union, how="intersection")
        w_inter["w_m2"] = w_inter.geometry.area
        w_map = w_inter.groupby("h3_id")["w_m2"].sum()
        h3_gdf["water_area_pct"] = (h3_gdf["h3_id"].map(w_map).fillna(0.0) / h3_utm["cell_area_m2"].values * 100.0).clip(0, 100).round(2)
    else:
        h3_gdf["water_area_pct"] = 0.0

    # Aggregate DEM raster features per hexagon
    h3_dem_crs = h3_gdf.to_crs(hydro["crs"])
    twi_mean_list, twi_p90_list, tpi_mean_list, flow_max_list, low5_pct_list, elev_p10_list, elev_std_list = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    for geom in h3_dem_crs.geometry:
        mask_in = ~geometry_mask([geom], out_shape=hydro["shape"], transform=hydro["transform"], invert=False)
        m = mask_in & hydro["valid"]
        if not np.any(m):
            twi_mean_list.append(8.0)
            twi_p90_list.append(10.0)
            tpi_mean_list.append(0.0)
            flow_max_list.append(1.0)
            low5_pct_list.append(0.0)
            elev_p10_list.append(float(np.median(hydro["dem"][hydro["valid"]])))
            elev_std_list.append(1.0)
            continue
        d_vals = hydro["dem"][m]
        twi_vals = hydro["twi"][m]
        tpi_vals = hydro["tpi"][m]
        fa_vals = hydro["log_flow_acc"][m]
        twi_mean_list.append(round(float(np.mean(twi_vals)), 2))
        twi_p90_list.append(round(float(np.percentile(twi_vals, 90)), 2))
        tpi_mean_list.append(round(float(np.mean(tpi_vals)), 3))
        flow_max_list.append(round(float(np.percentile(fa_vals, 95)), 2))
        low5_pct_list.append(round(float(np.mean(d_vals < 5.0) * 100.0), 1))
        elev_p10_list.append(round(float(np.percentile(d_vals, 10)), 2))
        elev_std_list.append(round(float(np.std(d_vals)), 2))

    h3_gdf["twi_mean"] = twi_mean_list
    h3_gdf["twi_p90"] = twi_p90_list
    h3_gdf["tpi_mean"] = tpi_mean_list
    h3_gdf["log_flow_acc_p95"] = flow_max_list
    h3_gdf["low_lying_5m_pct"] = low5_pct_list
    h3_gdf["elev_p10_m"] = elev_p10_list
    h3_gdf["elev_std_m"] = elev_std_list

    # Spatial neighbor graph (Queen contiguity via touch/intersect in UTM)
    sidx = h3_utm.sindex
    nbr_elev, nbr_twi, nbr_water, nbr_transit = [], [], [], []
    for i, geom in enumerate(h3_utm.geometry):
        cand_idx = list(sidx.intersection(geom.bounds))
        nbrs = [j for j in cand_idx if j != i and geom.touches(h3_utm.geometry.iloc[j])]
        if not nbrs:
            nbrs = [i]
        nbr_elev.append(float(h3_gdf["elev_mean_m"].iloc[nbrs].mean()))
        nbr_twi.append(float(h3_gdf["twi_mean"].iloc[nbrs].mean()))
        nbr_water.append(float(h3_gdf["water_area_pct"].iloc[nbrs].mean()))
        nbr_transit.append(float(h3_gdf["transit_count"].iloc[nbrs].mean()))

    h3_gdf["nbr_elev_mean"] = np.round(nbr_elev, 2)
    h3_gdf["elev_diff_nbr"] = np.round(h3_gdf["elev_mean_m"] - h3_gdf["nbr_elev_mean"], 2)
    h3_gdf["nbr_twi_mean"] = np.round(nbr_twi, 2)
    h3_gdf["nbr_water_pct"] = np.round(nbr_water, 2)
    h3_gdf["nbr_transit_avg"] = np.round(nbr_transit, 2)

    # Recompute Vulnerability Index (exact formula using updated dist_to_transit_m)
    pct_tr = h3_gdf["dist_to_transit_m"].rank(pct=True)
    pct_rail = h3_gdf["dist_to_rail_m"].rank(pct=True)
    pct_poi = h3_gdf["poi_count"].rank(pct=True)
    pct_nbr_poi = h3_gdf["nbr_poi_avg"].rank(pct=True)
    pct_gr = h3_gdf["green_ratio"].rank(pct=True)
    pct_nbr_gr = h3_gdf["nbr_green_avg"].rank(pct=True)
    pct_water = h3_gdf["dist_to_water_m"].rank(pct=True)
    raw_v = (
        0.35 * (0.65 * pct_tr + 0.35 * pct_rail)
        + 0.20 * (0.60 * pct_poi + 0.40 * pct_nbr_poi)
        + 0.25 * (1.0 - (0.65 * pct_gr + 0.35 * pct_nbr_gr))
        + 0.20 * (1.0 - pct_water)
    )
    h3_gdf["vulnerability_index"] = np.round(raw_v * 100.0, 1)

    # ------------------------------------------------------------------
    # 4. DUAL SUPERVISED SPATIAL ML (5-Fold Spatial Block GroupKFold)
    # ------------------------------------------------------------------
    print("[4/4] Training & benchmarking Dual Spatial ML (v2.0)...")
    spatial_blocks = KMeans(n_clusters=5, random_state=42, n_init=20).fit_predict(h3_gdf[["lat", "lon"]])
    gkf = GroupKFold(n_splits=5)

    # --- Model 1: Flood Risk Classification (Pure Physical-Hydrological Features) ---
    flood_features = [
        "elev_mean_m",
        "elev_min_m",
        "elev_p10_m",
        "elev_std_m",
        "slope_mean_deg",
        "twi_mean",
        "twi_p90",
        "tpi_mean",
        "log_flow_acc_p95",
        "low_lying_5m_pct",
        "elev_diff_nbr",
        "nbr_twi_mean",
        "dist_to_water_m",
        "water_area_pct",
        "green_ratio",
        "nbr_green_avg",
    ]
    X_fl = h3_gdf[flood_features].copy()
    y_fl = h3_gdf["is_flood_prone"].astype(int).values

    fl_models = {
        "Random Forest": RandomForestClassifier(n_estimators=300, max_depth=6, min_samples_leaf=8, class_weight="balanced", random_state=42, n_jobs=-1),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=140, max_depth=3, learning_rate=0.04, min_samples_leaf=8, random_state=42),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=150, max_depth=4, learning_rate=0.04, min_samples_leaf=10, random_state=42),
        "Logistic Regression": Pipeline([("scaler", StandardScaler()), ("model", LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000, random_state=42))]),
    }

    fl_rows = []
    fl_oof = {}
    for name, mdl in fl_models.items():
        proba = cross_val_predict(mdl, X_fl, y_fl, cv=gkf, groups=spatial_blocks, method="predict_proba")[:, 1]
        pred = (proba >= 0.5).astype(int)
        fl_oof[name] = proba
        fl_rows.append(
            {
                "model": name,
                "roc_auc": round(float(roc_auc_score(y_fl, proba)), 4),
                "pr_auc": round(float(average_precision_score(y_fl, proba)), 4),
                "f1": round(float(f1_score(y_fl, pred)), 4),
                "accuracy": round(float(accuracy_score(y_fl, pred)), 4),
            }
        )
    fl_bench_df = pd.DataFrame(fl_rows).sort_values("roc_auc", ascending=False).reset_index(drop=True)
    best_fl_name = fl_bench_df.loc[0, "model"]
    best_fl_mdl = fl_models[best_fl_name]
    best_fl_mdl.fit(X_fl, y_fl)
    h3_gdf["flood_prob_pct"] = np.round(fl_oof[best_fl_name] * 100.0, 1)

    perm_fl = permutation_importance(best_fl_mdl, X_fl, y_fl, scoring="roc_auc", n_repeats=15, random_state=42, n_jobs=-1)
    fl_fi_df = (
        pd.DataFrame(
            {
                "feature": flood_features,
                "importance": np.round(perm_fl.importances_mean, 4),
                "std": np.round(perm_fl.importances_std, 4),
            }
        )
        .sort_values("importance", ascending=False)
        .head(10)
        .reset_index(drop=True)
    )

    # Fit Logistic Regression for interpretable RTH sensitivity parameter
    lr_pipe = fl_models["Logistic Regression"]
    lr_pipe.fit(X_fl, y_fl)
    scaler_fl = lr_pipe.named_steps["scaler"]
    lr_fl = lr_pipe.named_steps["model"]
    flood_model_params = {
        "model": "Logistic Regression (Physical-Hydrological v2)",
        "features": flood_features,
        "scaler_mean": [round(float(x), 6) for x in scaler_fl.mean_],
        "scaler_scale": [round(float(x), 6) for x in scaler_fl.scale_],
        "coef": [round(float(x), 6) for x in lr_fl.coef_[0]],
        "intercept": round(float(lr_fl.intercept_[0]), 6),
    }

    # --- Model 2: Transit Deficit Regression (Deduplicated 30 m stops) ---
    tr_features = [
        "population",
        "nbr_pop_avg",
        "poi_count",
        "nbr_poi_avg",
        "dist_to_rail_m",
        "green_ratio",
        "nbr_green_avg",
        "dist_to_water_m",
    ]
    X_tr = h3_gdf[tr_features].copy()
    y_tr = h3_gdf["transit_count"].values

    tr_models = {
        "Ridge Regression": Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=10.0))]),
        "Random Forest": RandomForestRegressor(n_estimators=250, max_depth=8, min_samples_leaf=5, random_state=42, n_jobs=-1),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=180, max_depth=3, learning_rate=0.05, random_state=42),
        "HistGradientBoosting": HistGradientBoostingRegressor(max_iter=180, max_depth=4, learning_rate=0.05, random_state=42),
    }

    tr_rows = []
    tr_oof = {}
    for name, mdl in tr_models.items():
        pred = np.clip(cross_val_predict(mdl, X_tr, y_tr, cv=gkf, groups=spatial_blocks), 0, None)
        tr_oof[name] = pred
        tr_rows.append(
            {
                "model": name,
                "r2": round(float(r2_score(y_tr, pred)), 4),
                "mae": round(float(mean_absolute_error(y_tr, pred)), 3),
                "rmse": round(float(root_mean_squared_error(y_tr, pred)), 3),
            }
        )
    tr_bench_df = pd.DataFrame(tr_rows).sort_values("rmse").reset_index(drop=True)
    best_tr_name = tr_bench_df.loc[0, "model"]
    best_tr_mdl = tr_models[best_tr_name]
    best_tr_mdl.fit(X_tr, y_tr)
    h3_gdf["predicted_ideal_transit"] = np.round(tr_oof[best_tr_name], 1)
    h3_gdf["transit_deficit"] = np.round(h3_gdf["predicted_ideal_transit"] - h3_gdf["transit_count"], 1)

    perm_tr = permutation_importance(best_tr_mdl, X_tr, y_tr, n_repeats=15, random_state=42, n_jobs=-1)
    tr_fi_df = (
        pd.DataFrame(
            {
                "feature": tr_features,
                "importance": np.round(perm_tr.importances_mean, 4),
                "std": np.round(perm_tr.importances_std, 4),
            }
        )
        .sort_values("importance", ascending=False)
        .reset_index(drop=True)
    )

    # ------------------------------------------------------------------
    # TOP 10 PRIORITY & TOP 15 SIMULATOR
    # ------------------------------------------------------------------
    active_v2 = h3_gdf[h3_gdf["population"] >= 3000].copy()
    active_v2["integrated_priority_score"] = (
        0.35 * active_v2["vulnerability_index"].rank(pct=True)
        + 0.30 * active_v2["underserved_pop"].rank(pct=True)
        + 0.20 * active_v2["transit_deficit"].rank(pct=True)
        + 0.15 * active_v2["flood_prob_pct"].rank(pct=True)
    ) * 100.0
    active_v2["integrated_priority_score"] = active_v2["integrated_priority_score"].round(1)
    top10_v2 = active_v2.sort_values("integrated_priority_score", ascending=False).head(10).copy()
    top10_v2["rank"] = range(1, len(top10_v2) + 1)
    top10_v2["rekomendasi"] = top10_v2.apply(make_recommendation, axis=1)

    cand = h3_gdf[(h3_gdf["population"] >= 3000) & (h3_gdf["transit_deficit"] > 0)].copy()
    cand["impact_priority_score"] = (
        0.50 * cand["transit_deficit"].rank(pct=True)
        + 0.35 * cand["underserved_pop"].rank(pct=True)
        + 0.15 * cand["vulnerability_index"].rank(pct=True)
    ) * 100.0
    cand["impact_priority_score"] = cand["impact_priority_score"].round(1)
    top15_v2 = cand.sort_values("impact_priority_score", ascending=False).head(15).copy()
    top15_v2["sim_rank"] = range(1, len(top15_v2) + 1)

    # Reverse-geocode any new priority/sim cells
    top10_records = top10_v2[
        [
            "rank", "h3_id", "kota", "lat", "lon", "population", "underserved_pop",
            "walk_500m_coverage_pct", "elev_mean_m", "twi_mean", "flood_reports_count",
            "flood_prob_pct", "dist_to_transit_m", "est_walk_dist_m", "transit_deficit",
            "green_ratio", "vulnerability_index", "integrated_priority_score", "rekomendasi",
        ]
    ].to_dict(orient="records")

    top15_records = top15_v2[
        [
            "sim_rank", "h3_id", "kota", "lat", "lon", "population", "underserved_pop",
            "walk_500m_coverage_pct", "transit_count", "predicted_ideal_transit", "transit_deficit",
            "dist_to_transit_m", "est_walk_dist_m", "dist_to_rail_m", "poi_count", "nbr_poi_avg",
            "green_ratio", "nbr_green_avg", "dist_to_water_m", "elev_mean_m", "elev_min_m",
            "slope_mean_deg", "twi_mean", "tpi_mean", "flood_reports_count", "flood_prob_pct",
            "vulnerability_index", "impact_priority_score",
        ]
    ].to_dict(orient="records")

    area_cache = reverse_geocode_missing(area_cache, top10_records + top15_records)
    for r in top10_records + top15_records:
        info = area_cache.get(r["h3_id"], {})
        r["kelurahan"] = info.get("kelurahan", "")
        r["kecamatan"] = info.get("kecamatan", "")
        r["area_label"] = info.get("area_label", "")

    # Stats
    high_flood = h3_gdf[h3_gdf["flood_prob_pct"] >= 60.0]
    spatial_stats = dict(old_summary["stats"])
    spatial_stats.update(
        {
            "pipeline_version": "2.0",
            "raw_transit_nodes": int(raw_stop_n),
            "dedup_transit_stops": int(dedup_stop_n),
            "dedup_radius_m": int(DEDUP_RADIUS_M),
            "walk_detour_factor": WALK_DETOUR_FACTOR,
            "walk_euclidean_eq_m": WALK_EUCLIDEAN_EQ_M,
            "total_population": tot_pop,
            "underserved_population_500m": und_pop,
            "underserved_pct": round(und_pop / tot_pop * 100.0, 1),
            "best_ml_model": best_tr_name,
            "best_ml_r2": float(tr_bench_df.loc[0, "r2"]),
            "best_ml_mae": float(tr_bench_df.loc[0, "mae"]),
            "best_ml_rmse": float(tr_bench_df.loc[0, "rmse"]),
            "best_flood_model": best_fl_name,
            "best_flood_roc_auc": float(fl_bench_df.loc[0, "roc_auc"]),
            "best_flood_pr_auc": float(fl_bench_df.loc[0, "pr_auc"]),
            "best_flood_f1": float(fl_bench_df.loc[0, "f1"]),
            "high_flood_cells_60pct": int(len(high_flood)),
            "transit_stops_flood_risk": int(high_flood["transit_count"].sum()),
            "population_flood_risk": int(high_flood["population"].sum()),
            "top10_jakbar_count": int(sum(1 for r in top10_records if r["kota"] == "Jakarta Barat")),
        }
    )

    flood_hotspots = h3_gdf[h3_gdf["flood_reports_count"] >= 3][
        ["h3_id", "kota", "lat", "lon", "flood_reports_count", "elev_mean_m", "twi_mean", "flood_prob_pct"]
    ].to_dict(orient="records")

    cluster_summary = (
        h3_gdf.groupby("cluster_label")
        .agg(
            jumlah_sel=("h3_id", "count"),
            avg_transit=("transit_count", "mean"),
            avg_dist_transit_m=("dist_to_transit_m", "mean"),
            avg_dist_rail_m=("dist_to_rail_m", "mean"),
            avg_poi=("poi_count", "mean"),
            avg_green_pct=("green_ratio", "mean"),
            avg_dist_water_m=("dist_to_water_m", "mean"),
            avg_vuln_index=("vulnerability_index", "mean"),
        )
        .round(2)
        .sort_values("avg_vuln_index", ascending=False)
        .reset_index()
        .to_dict(orient="records")
    )

    # Export updated GeoJSON & summary.json
    export_cols = [
        "h3_id", "kota", "lat", "lon", "cluster_label", "vulnerability_index",
        "transit_count", "predicted_ideal_transit", "transit_deficit",
        "dist_to_transit_m", "est_walk_dist_m", "walk_500m_coverage_pct",
        "dist_to_rail_m", "poi_count", "nbr_poi_avg",
        "green_ratio", "nbr_green_avg", "dist_to_water_m", "water_area_pct",
        "population", "nbr_pop_avg", "underserved_pop", "pop_per_transit",
        "elev_mean_m", "elev_min_m", "elev_p10_m", "slope_mean_deg",
        "twi_mean", "twi_p90", "tpi_mean", "low_lying_5m_pct",
        "flood_reports_count", "is_flood_prone", "flood_prob_pct", "geometry",
    ]
    h3_gdf[export_cols].to_file(OUT_DIR / "jakarta_h3_results.geojson", driver="GeoJSON")

    summary_v2 = {
        "stats": spatial_stats,
        "flood_benchmark": {
            "cv_strategy": "5-Fold Spatial Block GroupKFold",
            "target": "is_flood_prone (hari banjir unik PetaBencana >= 1)",
            "features_note": "16 fitur fisik-hidrologis murni: DEM 30m, D8 TWI, TPI, Flow Accumulation, elevasi relatif tetangga, luas badan air & RTH (tanpa POI/populasi)",
            "best_model": best_fl_name,
            "models": fl_bench_df.to_dict(orient="records"),
        },
        "model_benchmark": {
            "cv_strategy": "5-Fold Spatial Block GroupKFold",
            "target": "transit_count (deduplikasi 30m)",
            "best_model": best_tr_name,
            "models": tr_bench_df.to_dict(orient="records"),
        },
        "flood_model_params": flood_model_params,
        "clusters": cluster_summary,
        "feature_importance": tr_fi_df.to_dict(orient="records"),
        "flood_feature_importance": fl_fi_df.to_dict(orient="records"),
        "top10_priority": top10_records,
        "top15_sim": top15_records,
        "flood_hotspots": flood_hotspots,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary_v2, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print("\n================ BENCHMARK COMPARISON (v2.0 vs v1.0) ================")
    print(f"Transit Stops     : {raw_stop_n:,} raw -> {dedup_stop_n:,} deduplicated (30m)")
    print(f"Underserved 500m  : {und_pop:,} ({und_pop/tot_pop*100:.1f}%) [fractional walk-eq] vs 2,658,622 (25.3%) [v1 binary]")
    print(f"Flood ML Best     : {best_fl_name} | ROC-AUC = {fl_bench_df.loc[0,'roc_auc']:.4f} (v1: 0.6162) | PR-AUC = {fl_bench_df.loc[0,'pr_auc']:.4f} | F1 = {fl_bench_df.loc[0,'f1']:.4f}")
    print(fl_bench_df.to_string(index=False))
    print("\nTop 5 Flood Features:")
    print(fl_fi_df.head(5).to_string(index=False))
    print(f"\nTransit ML Best   : {best_tr_name} | R2 = {tr_bench_df.loc[0,'r2']:.4f} (v1: 0.2286) | RMSE = {tr_bench_df.loc[0,'rmse']:.3f} (v1: 5.007) | MAE = {tr_bench_df.loc[0,'mae']:.3f}")
    print(tr_bench_df.to_string(index=False))
    print(f"\nTop 10 JakBar     : {spatial_stats['top10_jakbar_count']} / 10")
    print("Top 5 Priority Zones:")
    for r in top10_records[:5]:
        print(f"  #{r['rank']} {r['area_label']} ({r['kota']}) | Pop {r['population']:,} | WalkCov {r['walk_500m_coverage_pct']}% | TWI {r['twi_mean']} | Flood {r['flood_prob_pct']}% | Score {r['integrated_priority_score']}")


if __name__ == "__main__":
    main()
