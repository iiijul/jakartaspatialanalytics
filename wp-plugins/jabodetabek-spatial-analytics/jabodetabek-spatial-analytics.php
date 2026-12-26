<?php
/**
 * Plugin Name: Jabodetabek Spatial Analytics & GeoAI
 * Description: Interactive Swiss-editorial spatial analytics dashboard for Jabodetabek (13 Kota/Kabupaten, H3 Res 8, hulu-hilir DEM 30m D8 TWI/TPI, deduplicated OSM transit & What-If simulator) via [jabodetabek_spatial_analytics] shortcode.
 * Version: 1.0.0
 * Author: Julianda Rosyadi
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'IIIJUL_JABO_VER', '1.0.0' );

/**
 * Lightweight Nominatim geocoding proxy for Jabodetabek with 24h transient cache + per-IP rate limit.
 * GET /wp-json/iiijul-jabo-spatial/v1/geocode?q=...
 */
function iiijul_jabo_register_rest_routes() {
	register_rest_route(
		'iiijul-jabo-spatial/v1',
		'/geocode',
		array(
			'methods'             => 'GET',
			'permission_callback' => '__return_true',
			'callback'            => 'iiijul_jabo_geocode_handler',
			'args'                => array(
				'q' => array(
					'required'          => true,
					'sanitize_callback' => 'sanitize_text_field',
				),
			),
		)
	);
}
add_action( 'rest_api_init', 'iiijul_jabo_register_rest_routes' );

function iiijul_jabo_geocode_handler( WP_REST_Request $request ) {
	$raw_q = trim( (string) $request->get_param( 'q' ) );
	if ( '' === $raw_q || strlen( $raw_q ) > 180 ) {
		return new WP_REST_Response( array(), 200 );
	}

	$has_region = preg_match( '/jakarta|bogor|depok|tangerang|bekasi|bsd|serpong|bintaro|cibubur|cikarang|sentul/i', $raw_q );
	$full_q     = $has_region ? ( $raw_q . ', Indonesia' ) : ( $raw_q . ', Jabodetabek, Indonesia' );
	$cache_key  = 'iiijul_jabo_geo_' . md5( strtolower( $full_q ) );
	$cached     = get_transient( $cache_key );
	if ( false !== $cached ) {
		return new WP_REST_Response( $cached, 200 );
	}

	$ip       = isset( $_SERVER['REMOTE_ADDR'] ) ? sanitize_text_field( wp_unslash( $_SERVER['REMOTE_ADDR'] ) ) : 'unknown';
	$rl_key   = 'iiijul_jabo_rl_' . md5( $ip );
	$rl_count = (int) get_transient( $rl_key );
	if ( $rl_count >= 20 ) {
		return new WP_REST_Response( array( 'error' => 'Terlalu banyak permintaan pencarian alamat. Tunggu 1 menit lalu coba lagi.' ), 429 );
	}
	set_transient( $rl_key, $rl_count + 1, MINUTE_IN_SECONDS );

	$url = add_query_arg(
		array(
			'q'            => $full_q,
			'format'       => 'json',
			'limit'        => 5,
			'countrycodes' => 'id',
			'viewbox'      => '106.33,-5.92,107.30,-6.82',
			'bounded'      => 0,
		),
		'https://nominatim.openstreetmap.org/search'
	);

	$resp = wp_remote_get(
		$url,
		array(
			'timeout' => 12,
			'headers' => array(
				'User-Agent'      => 'JabodetabekSpatialAnalytics/1.0 (https://iiijul.id)',
				'Accept-Language' => 'id,en',
			),
		)
	);

	if ( is_wp_error( $resp ) ) {
		return new WP_REST_Response( array( 'error' => $resp->get_error_message() ), 502 );
	}

	$body = json_decode( wp_remote_retrieve_body( $resp ), true );
	$out  = array();
	if ( is_array( $body ) ) {
		foreach ( $body as $item ) {
			if ( isset( $item['lat'], $item['lon'], $item['display_name'] ) ) {
				$out[] = array(
					'display_name' => (string) $item['display_name'],
					'lat'          => (float) $item['lat'],
					'lon'          => (float) $item['lon'],
				);
			}
		}
	}

	set_transient( $cache_key, $out, DAY_IN_SECONDS );
	return new WP_REST_Response( $out, 200 );
}

function iiijul_jabo_fullpage_render() {
	if ( ! is_singular( 'page' ) ) {
		return;
	}

	global $post;
	if ( ! $post || ! has_shortcode( $post->post_content, 'jabodetabek_spatial_analytics' ) ) {
		return;
	}

	$html_path = plugin_dir_path( __FILE__ ) . 'assets/index.html';
	if ( ! file_exists( $html_path ) ) {
		return;
	}

	$html = file_get_contents( $html_path );
	if ( false === $html ) {
		return;
	}

	$assets_url = plugins_url( 'assets/', __FILE__ );
	$page_url   = get_permalink( $post );
	$config     = array(
		'dataBase'   => $assets_url . 'data/',
		'geocodeUrl' => rest_url( 'iiijul-jabo-spatial/v1/geocode' ),
		'backUrl'    => home_url( '/portfolio/' ),
		'dkiUrl'     => home_url( '/jakarta-spatial-analytics/' ),
		'version'    => IIIJUL_JABO_VER,
	);

	$html = str_replace(
		array(
			'href="styles.css?v=1.0.0"',
			'src="app.js?v=1.0.0"',
			'https://iiijul.id/jabodetabek-spatial-analytics/',
		),
		array(
			'href="' . esc_url( $assets_url . 'styles.css?v=' . IIIJUL_JABO_VER ) . '"',
			'src="' . esc_url( $assets_url . 'app.js?v=' . IIIJUL_JABO_VER ) . '"',
			esc_url( $page_url ),
		),
		$html
	);

	$inject = '<script>window.__JABO_CONFIG__ = ' . wp_json_encode( $config ) . ';</script>';
	$html   = str_replace( '</head>', $inject . "\n</head>", $html );

	status_header( 200 );
	header( 'Content-Type: text/html; charset=utf-8' );
	echo $html; // phpcs:ignore WordPress.Security.EscapeOutput.OutputNotEscaped
	exit;
}
add_action( 'template_redirect', 'iiijul_jabo_fullpage_render' );

function iiijul_jabo_shortcode() {
	$src = plugins_url( 'assets/index.html?v=' . IIIJUL_JABO_VER, __FILE__ );
	return '<div class="iiijul-jabo-wrap" style="width:100%;"><iframe src="' . esc_url( $src ) . '" title="Jabodetabek Spatial Analytics & GeoAI" style="width:100%;min-height:860px;border:1px solid #DCDCD8;border-radius:10px;display:block;"></iframe></div>';
}
add_shortcode( 'jabodetabek_spatial_analytics', 'iiijul_jabo_shortcode' );
