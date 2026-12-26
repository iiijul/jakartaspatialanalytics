#!/usr/bin/env python3
"""
Step 1 — Fetch & cache all open GIS layers for Jabodetabek (13 Kota/Kabupaten):
  - Boundaries (5 DKI from local cache + 8 Bodetabek via Nominatim polygon_geojson)
  - OSM Transit, Rail, POI, Green Areas, Water Bodies (via Overpass API, cached to GPKG)
  - Kontur Population H3 Indonesia 2023 (clipped to Jabodetabek)
  - Copernicus DEM GLO-30m (merged S07_E106 + S07_E107, clipped to Jabodetabek)
  - PetaBencana.id Flood Reports 2023-2026 (ID-JK cached + ID-JB + ID-BT clipped to Jabodetabek)
"""

import gzip
import json
import os
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.mask import mask as rio_mask
from rasterio.merge import merge as rio_merge
import requests
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping, shape

CRS_WGS84 = "EPSG:4326"
CRS_UTM48S = "EPSG:32748"

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "pipeline" / "data_jabodetabek"
DKI_DIR = REPO_ROOT / "pipeline" / "data_jakarta"
DATA_DIR.mkdir(parents=True, exist_ok=True)

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

BODETABEK_QUERIES = [
    ("Kota Bogor", "Kota Bogor, Jawa Barat, Indonesia", "Jawa Barat"),
    ("Kabupaten Bogor", "Kabupaten Bogor, Jawa Barat, Indonesia", "Jawa Barat"),
    ("Kota Depok", "Kota Depok, Jawa Barat, Indonesia", "Jawa Barat"),
    ("Kota Bekasi", "Kota Bekasi, Jawa Barat, Indonesia", "Jawa Barat"),
    ("Kabupaten Bekasi", "Kabupaten Bekasi, Jawa Barat, Indonesia", "Jawa Barat"),
    ("Kota Tangerang", "Kota Tangerang, Banten, Indonesia", "Banten"),
    ("Kota Tangerang Selatan", "Kota Tangerang Selatan, Banten, Indonesia", "Banten"),
    ("Kabupaten Tangerang", "Kabupaten Tangerang, Banten, Indonesia", "Banten"),
]


def fetch_admin_boundaries():
    out_path = DATA_DIR / "jabodetabek_admin.gpkg"
    if out_path.exists():
        gdf = gpd.read_file(out_path)
        print(f"[CACHE] jabodetabek_admin: {len(gdf)} wilayah")
        return gdf

    dki = gpd.read_file(DKI_DIR / "jakarta_admin.gpkg")[["kota", "geometry"]].copy()
    dki["provinsi"] = "DKI Jakarta"
    rows = [dki]

    for label, query, prov in BODETABEK_QUERIES:
        params = urllib.parse.urlencode(
            {"q": query, "format": "json", "limit": 3, "polygon_geojson": 1, "countrycodes": "id"}
        )
        url = f"https://nominatim.openstreetmap.org/search?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "JabodetabekSpatialAnalytics/1.0 (https://iiijul.id)"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        chosen = None
        for it in items:
            gj = it.get("geojson", {})
            if gj.get("type") in ("Polygon", "MultiPolygon"):
                chosen = shape(gj)
                break
        if chosen is None:
            raise RuntimeError(f"Failed to get polygon boundary for {label}")
        rows.append(gpd.GeoDataFrame([{"kota": label, "provinsi": prov, "geometry": chosen}], crs=CRS_WGS84))
        print(f"  [ADMIN] {label} ({prov}) OK")
        time.sleep(1.1)

    gdf = gpd.GeoDataFrame(pd.concat(rows, ignore_index=True), crs=CRS_WGS84)
    gdf.to_file(out_path, driver="GPKG")
    area_km2 = gdf.to_crs(CRS_UTM48S).geometry.area.sum() / 1e6
    print(f"[SAVED] jabodetabek_admin: {len(gdf)} wilayah | {area_km2:,.1f} km2")
    return gdf


def overpass_query(ql: str, timeout_s: int = 180):
    last_err = None
    for ep in OVERPASS_ENDPOINTS:
        try:
            r = requests.post(ep, data={"data": ql}, timeout=timeout_s, headers={"User-Agent": "JabodetabekSpatialAnalytics/1.0 (https://iiijul.id)"})
            if r.status_code == 200:
                return r.json()
            last_err = f"HTTP {r.status_code} from {ep}: {r.text[:200]}"
        except Exception as e:
            last_err = f"{ep}: {e}"
        time.sleep(2)
    raise RuntimeError(f"Overpass failed: {last_err}")


def fetch_osm_points(name: str, bbox_s_w_n_e: tuple, filters: list, union_geom):
    out_path = DATA_DIR / f"{name}.gpkg"
    if out_path.exists():
        gdf = gpd.read_file(out_path)
        print(f"[CACHE] {name}: {len(gdf):,} fitur")
        return gdf

    s, w, n, e = bbox_s_w_n_e
    body = "\n".join([f"  nwr{f}({s},{w},{n},{e});" for f in filters])
    ql = f"[out:json][timeout:180];\n(\n{body}\n);\nout center tags;"
    print(f"[FETCH] Overpass {name}...")
    data = overpass_query(ql)
    recs = []
    for el in data.get("elements", []):
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        recs.append({"name": str(tags.get("name", "")), "geometry": Point(float(lon), float(lat))})

    gdf = gpd.GeoDataFrame(recs, crs=CRS_WGS84)
    if len(gdf):
        gdf = gpd.clip(gdf, union_geom)
        gdf = gdf[gdf.geometry.notnull() & ~gdf.geometry.is_empty].reset_index(drop=True)
    gdf.to_file(out_path, driver="GPKG")
    print(f"[SAVED] {name}: {len(gdf):,} fitur")
    time.sleep(2)
    return gdf


def fetch_osm_geoms(name: str, bbox_s_w_n_e: tuple, filters: list, union_geom, want_polys_only: bool = False):
    out_path = DATA_DIR / f"{name}.gpkg"
    if out_path.exists():
        gdf = gpd.read_file(out_path)
        print(f"[CACHE] {name}: {len(gdf):,} fitur")
        return gdf

    # Split bbox into 2x2 tiles to keep Overpass responses light & fast
    s, w, n, e = bbox_s_w_n_e
    mid_lat = (s + n) / 2.0
    mid_lon = (w + e) / 2.0
    tiles = [
        (s, w, mid_lat, mid_lon),
        (s, mid_lon, mid_lat, e),
        (mid_lat, w, n, mid_lon),
        (mid_lat, mid_lon, n, e),
    ]
    seen_ids = set()
    recs = []
    print(f"[FETCH] Overpass {name} (4 tiles)...")
    for ti, (ts, tw, tn, te) in enumerate(tiles, 1):
        body = "\n".join([f"  way{f}({ts},{tw},{tn},{te});" for f in filters])
        ql = f"[out:json][timeout:180];\n(\n{body}\n);\nout geom tags;"
        data = overpass_query(ql)
        for el in data.get("elements", []):
            eid = el.get("id")
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            pts = el.get("geometry", [])
            if len(pts) < 2:
                continue
            coords = [(p["lon"], p["lat"]) for p in pts]
            is_closed = len(coords) >= 4 and coords[0] == coords[-1]
            if is_closed:
                geom = Polygon(coords)
                if not geom.is_valid:
                    geom = geom.buffer(0)
            elif not want_polys_only:
                geom = LineString(coords)
            else:
                continue
            if geom.is_empty:
                continue
            recs.append({"name": str(el.get("tags", {}).get("name", "")), "geometry": geom})
        print(f"  tile {ti}/4 -> {len(recs):,} total geoms")
        time.sleep(1.5)

    gdf = gpd.GeoDataFrame(recs, crs=CRS_WGS84)
    if len(gdf):
        if want_polys_only:
            gdf = gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
        gdf = gpd.clip(gdf, union_geom)
        gdf = gdf[gdf.geometry.notnull() & ~gdf.geometry.is_empty].reset_index(drop=True)
    gdf.to_file(out_path, driver="GPKG")
    print(f"[SAVED] {name}: {len(gdf):,} fitur")
    return gdf


def fetch_kontur(admin_gdf):
    out_path = DATA_DIR / "jabodetabek_kontur_pop.gpkg"
    if out_path.exists():
        gdf = gpd.read_file(out_path)
        print(f"[CACHE] kontur_pop: {len(gdf):,} sel H3")
        return gdf

    url = "https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_ID_20231101.gpkg.gz"
    gz_tmp = DATA_DIR / "_kontur_id.gpkg.gz"
    gpkg_tmp = DATA_DIR / "_kontur_id.gpkg"
    print("[FETCH] Downloading Kontur Population Indonesia H3 (64 MB)...")
    urllib.request.urlretrieve(url, gz_tmp)
    print("[EXTRACT] Unzipping & clipping to Jabodetabek bbox...")
    with gzip.open(gz_tmp, "rb") as f_in, open(gpkg_tmp, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    bbox_3857 = tuple(admin_gdf.to_crs("EPSG:3857").total_bounds)
    gdf = gpd.read_file(gpkg_tmp, bbox=bbox_3857)[["h3", "population", "geometry"]].copy()
    gdf = gdf.to_crs(CRS_WGS84)
    gdf.to_file(out_path, driver="GPKG")
    gz_tmp.unlink(missing_ok=True)
    gpkg_tmp.unlink(missing_ok=True)
    print(f"[SAVED] kontur_pop: {len(gdf):,} sel H3")
    return gdf


def fetch_dem(union_geom):
    out_path = DATA_DIR / "jabodetabek_dem_30m.tif"
    if out_path.exists():
        print(f"[CACHE] jabodetabek_dem_30m.tif ({out_path.stat().st_size / 1e6:.1f} MB)")
        return out_path

    # Jabodetabek spans S07_E106 and S07_E107 (lat -7 to -6, lon 106 to 108)
    tiles = [
        ("S07_E106", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S07_00_E106_00_DEM/Copernicus_DSM_COG_10_S07_00_E106_00_DEM.tif"),
        ("S07_E107", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S07_00_E107_00_DEM/Copernicus_DSM_COG_10_S07_00_E107_00_DEM.tif"),
    ]
    tmp_files = []
    for name, url in tiles:
        p = DATA_DIR / f"_cop_{name}.tif"
        if not p.exists():
            print(f"[FETCH] Downloading Copernicus DEM 30m tile {name}...")
            urllib.request.urlretrieve(url, p)
        tmp_files.append(p)

    srcs = [rasterio.open(p) for p in tmp_files]
    mosaic, out_tf = rio_merge(srcs)
    out_meta = srcs[0].meta.copy()
    out_meta.update({"height": mosaic.shape[1], "width": mosaic.shape[2], "transform": out_tf, "nodata": -9999.0})
    merged_tmp = DATA_DIR / "_dem_merged.tif"
    with rasterio.open(merged_tmp, "w", **out_meta) as dst:
        dst.write(mosaic)
    for s in srcs:
        s.close()

    with rasterio.open(merged_tmp) as src:
        buf = union_geom.buffer(0.02)
        cropped, crop_tf = rio_mask(src, [mapping(buf)], crop=True, nodata=-9999.0)
        c_meta = src.meta.copy()
        c_meta.update({"height": cropped.shape[1], "width": cropped.shape[2], "transform": crop_tf, "nodata": -9999.0, "compress": "lzw"})
        with rasterio.open(out_path, "w", **c_meta) as dst:
            dst.write(cropped)

    merged_tmp.unlink(missing_ok=True)
    for p in tmp_files:
        p.unlink(missing_ok=True)
    print(f"[SAVED] jabodetabek_dem_30m.tif ({out_path.stat().st_size / 1e6:.1f} MB)")
    return out_path


def fetch_petabencana(union_geom):
    out_path = DATA_DIR / "jabodetabek_flood_reports.gpkg"
    if out_path.exists():
        gdf = gpd.read_file(out_path)
        print(f"[CACHE] jabodetabek_flood_reports: {len(gdf):,} laporan")
        return gdf

    # Start with already-cached DKI Jakarta reports
    frames = []
    dki_fl = gpd.read_file(DKI_DIR / "jakarta_flood_reports.gpkg")
    if "created_at" in dki_fl.columns:
        frames.append(dki_fl[["created_at", "geometry"]].copy())
    print(f"  [PETABENCANA] Loaded cached ID-JK: {len(dki_fl):,} laporan")

    # Fetch ID-JB (Jawa Barat) & ID-BT (Banten) in 6-month windows (2023-01 to 2026-12)
    windows = [
        ("2023-01-01T00:00:00+0700", "2023-07-01T00:00:00+0700"),
        ("2023-07-01T00:00:00+0700", "2024-01-01T00:00:00+0700"),
        ("2024-01-01T00:00:00+0700", "2024-07-01T00:00:00+0700"),
        ("2024-07-01T00:00:00+0700", "2025-01-01T00:00:00+0700"),
        ("2025-01-01T00:00:00+0700", "2025-07-01T00:00:00+0700"),
        ("2025-07-01T00:00:00+0700", "2026-01-01T00:00:00+0700"),
        ("2026-01-01T00:00:00+0700", "2026-12-26T23:59:59+0700"),
    ]
    extra_recs = []
    for admin_code in ["ID-JB", "ID-BT"]:
        cnt_adm = 0
        for st, en in windows:
            params = urllib.parse.urlencode({"start": st, "end": en, "admin": admin_code, "geoformat": "geojson"})
            url = f"https://data.petabencana.id/reports/archive?{params}"
            try:
                r = requests.get(url, timeout=30, headers={"User-Agent": "JabodetabekSpatialAnalytics/1.0"})
                if r.status_code != 200:
                    continue
                payload = r.json()
                feats = payload.get("result", {}).get("features", [])
                for f in feats:
                    props = f.get("properties", {})
                    if props.get("disaster_type") not in (None, "flood"):
                        continue
                    geom = f.get("geometry")
                    if not geom or geom.get("type") != "Point":
                        continue
                    lon, lat = geom["coordinates"][:2]
                    dt = str(props.get("created_at", ""))[:10]
                    extra_recs.append({"created_at": dt, "geometry": Point(float(lon), float(lat))})
                    cnt_adm += 1
            except Exception as e:
                print(f"    warn {admin_code} {st[:7]}: {e}")
            time.sleep(0.4)
        print(f"  [PETABENCANA] Fetched {admin_code}: {cnt_adm:,} laporan")

    if extra_recs:
        ex_gdf = gpd.GeoDataFrame(extra_recs, crs=CRS_WGS84)
        ex_gdf = gpd.clip(ex_gdf, union_geom)
        frames.append(ex_gdf)

    all_fl = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=CRS_WGS84)
    all_fl["created_at"] = all_fl["created_at"].astype(str).str.slice(0, 10)
    all_fl.to_file(out_path, driver="GPKG")
    print(f"[SAVED] jabodetabek_flood_reports: {len(all_fl):,} laporan (clipped Jabodetabek)")
    return all_fl


def main():
    print("=== STEP 1: FETCH JABODETABEK (13 KOTA/KABUPATEN) GIS LAYERS ===")
    admin = fetch_admin_boundaries()
    union_geom = admin.geometry.union_all()
    minx, miny, maxx, maxy = union_geom.bounds
    bbox_swne = (round(miny, 4), round(minx, 4), round(maxy, 4), round(maxx, 4))
    print(f"Jabodetabek bbox (S,W,N,E): {bbox_swne}")

    fetch_osm_points(
        "transit_all",
        bbox_swne,
        ['["highway"="bus_stop"]', '["public_transport"~"platform|station"]', '["railway"~"station|halt|subway_entrance"]'],
        union_geom,
    )
    fetch_osm_points(
        "rail_stations",
        bbox_swne,
        ['["railway"~"station|halt"]'],
        union_geom,
    )
    fetch_osm_points(
        "pois",
        bbox_swne,
        [
            '["amenity"~"school|university|college|hospital|clinic|marketplace|bank|community_centre"]',
            '["shop"~"mall|supermarket|department_store"]',
        ],
        union_geom,
    )
    fetch_osm_geoms(
        "green_areas",
        bbox_swne,
        [
            '["leisure"~"park|garden|nature_reserve|recreation_ground"]',
            '["landuse"~"grass|forest|meadow|recreation_ground|village_green"]',
        ],
        union_geom,
        want_polys_only=True,
    )
    fetch_osm_geoms(
        "water_bodies",
        bbox_swne,
        ['["natural"="water"]', '["waterway"~"river|canal"]'],
        union_geom,
        want_polys_only=False,
    )
    fetch_kontur(admin)
    fetch_dem(union_geom)
    fetch_petabencana(union_geom)
    print("=== STEP 1 COMPLETE ===")


if __name__ == "__main__":
    main()
