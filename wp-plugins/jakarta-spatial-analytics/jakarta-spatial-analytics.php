<?php
/**
 * Plugin Name: Jakarta Spatial Analytics & GeoAI
 * Description: Interactive Swiss-editorial spatial analytics dashboard for DKI Jakarta (875 H3 Res 8 hexagons, flood risk, DEM 30m, transit deficit & What-If simulator) via [jakarta_spatial_analytics] shortcode.
 * Version: 2.0.2
 * Author: Julianda Rosyadi
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'IIIJUL_JSA_VER', '2.0.2' );

/**
 * Lightweight Nominatim geocoding proxy with 24h transient cache and proper User-Agent.
 * GET /wp-json/iiijul-spatial/v1/geocode?q=...
 */
function iiijul_jsa_register_rest_routes() {
	register_rest_route(
		'iiijul-spatial/v1',
		'/geocode',
		array(
			'methods'             => 'GET',
			'permission_callback' => '__return_true',
			'callback'            => 'iiijul_jsa_geocode_handler',
			'args'                => array(
				'q' => array(
					'required'          => true,
					'sanitize_callback' => 'sanitize_text_field',
				),
			),
		)
	);
}
add_action( 'rest_api_init', 'iiijul_jsa_register_rest_routes' );

function iiijul_jsa_geocode_handler( WP_REST_Request $request ) {
	$raw_q = trim( (string) $request->get_param( 'q' ) );
	if ( '' === $raw_q || strlen( $raw_q ) > 180 ) {
		return new WP_REST_Response( array(), 200 );
	}

	$full_q    = ( false !== stripos( $raw_q, 'jakarta' ) ) ? $raw_q : ( $raw_q . ', Jakarta, Indonesia' );
	$cache_key = 'iiijul_jsa_geo_' . md5( strtolower( $full_q ) );
	$cached    = get_transient( $cache_key );
	if ( false !== $cached ) {
		return new WP_REST_Response( $cached, 200 );
	}

	// Lightweight per-IP rate limit for uncached Nominatim calls (max 20 / min)
	$ip       = isset( $_SERVER['REMOTE_ADDR'] ) ? sanitize_text_field( wp_unslash( $_SERVER['REMOTE_ADDR'] ) ) : 'unknown';
	$rl_key   = 'iiijul_jsa_rl_' . md5( $ip );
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
			'viewbox'      => '106.68,-6.08,106.98,-6.38',
			'bounded'      => 0,
		),
		'https://nominatim.openstreetmap.org/search'
	);

	$resp = wp_remote_get(
		$url,
		array(
			'timeout' => 12,
			'headers' => array(
				'User-Agent'      => 'JakartaSpatialAnalytics/1.0 (https://iiijul.id)',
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

/**
 * Render full-page dashboard when a singular page contains [jakarta_spatial_analytics].
 * Matches iiijul.id bookmarked-laws-viewer full-page pattern (no narrow column or iframe scroll issues).
 */
function iiijul_jsa_fullpage_render() {
	if ( ! is_singular( 'page' ) ) {
		return;
	}

	global $post;
	if ( ! $post || ! has_shortcode( $post->post_content, 'jakarta_spatial_analytics' ) ) {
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
	$config     = array(
		'dataBase'   => $assets_url . 'data/',
		'pdfUrl'     => $assets_url . 'Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf',
		'geocodeUrl' => rest_url( 'iiijul-spatial/v1/geocode' ),
		'backUrl'    => home_url( '/portfolio/' ),
		'jaboUrl'    => home_url( '/jabodetabek-spatial-analytics/' ),
		'version'    => IIIJUL_JSA_VER,
	);

	// Rewrite relative CSS/JS paths and canonical URLs
	$page_url = get_permalink( $post );
	$html     = str_replace(
		array(
			'href="styles.css?v=2.0.2"',
			'src="app.js?v=2.0.2"',
			'https://iiijul.id/jakarta-spatial-analytics/',
		),
		array(
			'href="' . esc_url( $assets_url . 'styles.css?v=' . IIIJUL_JSA_VER ) . '"',
			'src="' . esc_url( $assets_url . 'app.js?v=' . IIIJUL_JSA_VER ) . '"',
			esc_url( $page_url ),
		),
		$html
	);

	$inject = '<script>window.__JSA_CONFIG__ = ' . wp_json_encode( $config ) . ';</script>';
	$html   = str_replace( '</head>', $inject . "\n</head>", $html );

	status_header( 200 );
	header( 'Content-Type: text/html; charset=utf-8' );
	echo $html; // phpcs:ignore WordPress.Security.EscapeOutput.OutputNotEscaped
	exit;
}
add_action( 'template_redirect', 'iiijul_jsa_fullpage_render' );

/**
 * Fallback shortcode (for block editor preview or non-singular contexts).
 */
function iiijul_jsa_shortcode() {
	$src = plugins_url( 'assets/index.html?v=' . IIIJUL_JSA_VER, __FILE__ );
	return '<div class="iiijul-jsa-wrap" style="width:100%;"><iframe src="' . esc_url( $src ) . '" title="Jakarta Spatial Analytics & GeoAI" style="width:100%;min-height:860px;border:1px solid #DCDCD8;border-radius:10px;display:block;"></iframe></div>';
}
add_shortcode( 'jakarta_spatial_analytics', 'iiijul_jsa_shortcode' );
