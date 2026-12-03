// =====================================================================================
//  proto_gi.mjs —— 动态辐照度探针场（three.js r187 WebGPU compute）截图 / 验收脚本
//
//  用法：
//    node proto_gi.mjs                 # 默认输出到 ./shots/
//    node proto_gi.mjs ./my_shots      # 自定义输出目录
//
//  产出（每张图 + 数值指标）：
//    01_gi_off.png          GI 关闭（只有 1 盏方向光 → 阴影区纯黑）
//    02_gi_on.png           GI 开启（探针场提供间接光 → 阴影区被墙面/地面反射照亮）
//    03_gi_moved_on.png     移动红盒后重新 dispatch（GI 开启，间接光分布改变）
//    04_gi_moved_off.png    移动后 GI 关闭（对照，证明变化不是「盒子本身动了」而是 GI 场）
//    05_gi_field_only.png   仅把探针辐照度当 emissive 输出（可视化场的空间分布）
//
//  环境中需要：Edge（支持 WebGPU 的版本）+ node_modules/puppeteer-core
// =====================================================================================

import puppeteer from 'puppeteer-core';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname( fileURLToPath( import.meta.url ) );

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE_URL = 'file:///' + path.join( __dirname, 'proto_gi.html' ).replace( /\\/g, '/' );

const OUT_DIR = path.resolve( process.argv[ 2 ] || path.join( __dirname, 'shots' ) );
fs.mkdirSync( OUT_DIR, { recursive: true } );

const sleep = ( ms ) => new Promise( ( r ) => setTimeout( r, ms ) );
const VIEW = { width: 1600, height: 900 };

function log( ...a ) { console.log( ...a ); }

const browser = await puppeteer.launch( {
	executablePath: EDGE,
	headless: 'new',
	args: [
		'--no-sandbox',
		'--disable-dev-shm-usage',
		'--enable-unsafe-webgpu',
		'--enable-features=Vulkan',
		'--use-angle=d3d11',
		'--hide-scrollbars',
		`--window-size=${VIEW.width},${VIEW.height}`,
	],
} );

const report = {
	pageUrl: PAGE_URL,
	viewport: VIEW,
	shots: [],
	metrics: {},
	pageLogs: [],
	consoleLogs: [],
	consoleErrors: [],
	ok: false,
};

let exitCode = 0;

try {

	const page = await browser.newPage();
	await page.setViewport( { ...VIEW, deviceScaleFactor: 1 } );

	page.on( 'console', ( m ) => {

		const line = `[${m.type()}] ${m.text()}`;
		report.consoleLogs.push( line );
		if ( m.type() === 'error' ) report.consoleErrors.push( line );

	} );
	page.on( 'pageerror', ( e ) => {

		report.consoleErrors.push( `[pageerror] ${e.message}` );

	} );
	page.on( 'requestfailed', ( r ) => {

		report.consoleErrors.push( `[requestfailed] ${r.url()} ${r.failure()?.errorText || ''}` );

	} );

	log( '> open', PAGE_URL );
	await page.goto( PAGE_URL, { waitUntil: 'load', timeout: 60000 } );

	// 等页面初始化完成（首帧编译 + 预热 bake 全部结束）
	await page.waitForFunction( () => window.__done === true, { timeout: 180000, polling: 150 } );
	await sleep( 600 );

	const init = await page.evaluate( () => window.__result || null );
	report.pageLogs = init?.logs || [];
	report.stats = init?.stats || null;
	report.env = init?.env || null;

	// ---------------------------------------------------------------- 截图 + 指标
	const shot = async ( name, label ) => {

		const file = path.join( OUT_DIR, name );
		await page.screenshot( { path: file } );
		const bytes = fs.statSync( file ).size;
		report.shots.push( { file, label, bytes } );
		log( `> shot ${name}  (${( bytes / 1024 ).toFixed( 0 )} KB)  ${label}` );
		return file;

	};

	const measure = async ( key ) => {

		const m = await page.evaluate( async () => window.__api.measure() );
		report.metrics[ key ] = m;
		log( `    measure[${key}]`, JSON.stringify( m ) );
		return m;

	};

	// ---- (1) GI OFF -------------------------------------------------------------
	log( '\n--- 1/5  GI OFF ---' );
	await page.evaluate( () => window.__api.setGI( false ) );
	await sleep( 500 );
	await measure( 'gi_off' );
	await shot( '01_gi_off.png', 'GI off (only direct sun light)' );

	// ---- (2) GI ON --------------------------------------------------------------
	log( '\n--- 2/5  GI ON ---' );
	const bakeOn = await page.evaluate( async () => {

		window.__api.setGI( true );
		await window.__api.rebake();
		return window.__api.stats();

	} );
	report.stats = bakeOn;
	await sleep( 500 );
	await measure( 'gi_on' );
	await shot( '02_gi_on.png', 'GI on (probe field irradiance added to indirect diffuse)' );

	// ---- (3) 移动盒子 + 重新 dispatch（GI ON）------------------------------------
	log( '\n--- 3/5  move box-A + rebake (GI ON) ---' );
	const moved = await page.evaluate( async () => {

		await window.__api.moveBoxA( 'move' );
		return { stats: window.__api.stats(), boxes: window.__api.boxes() };

	} );
	report.stats = moved.stats;
	report.boxes = moved.boxes;
	await sleep( 500 );
	await measure( 'gi_on_moved' );
	await shot( '03_gi_moved_on.png', 'box-A moved, probe field rebaked (GI on)' );

	// ---- (4) 移动后关掉 GI（对照）------------------------------------------------
	log( '\n--- 4/5  box-A moved, GI OFF (control) ---' );
	await page.evaluate( () => window.__api.setGI( false ) );
	await sleep( 500 );
	await measure( 'gi_off_moved' );
	await shot( '04_gi_moved_off.png', 'box-A moved, GI off (control: change is not from GI)' );

	// ---- (5) 仅 GI 场可视化（把探针辐照度直接当 emissive 输出）--------------------
	log( '\n--- 5/5  GI field visualization (irradiance as emissive) ---' );
	await page.evaluate( async () => {

		await window.__api.setGI( true );
		await window.__api.rebake();
		window.__api.setDebugGI( true );

	} );
	await sleep( 500 );
	await measure( 'gi_debug_emissive' );
	await shot( '05_gi_field_only.png', 'probe-field irradiance visualized as emissive (spatial distribution check)' );
	await page.evaluate( () => window.__api.setDebugGI( false ) );

	// ---- 复原并再烘一次（证明非破坏性）------------------------------------------
	await page.evaluate( async () => {

		await window.__api.moveBoxA( 'reset' );
		await window.__api.setGI( true );
		await window.__api.rebake();

	} );

	report.ok = report.consoleErrors.length === 0;

} catch ( e ) {

	report.ok = false;
	report.fatal = String( e && e.stack || e );
	exitCode = 1;

} finally {

	await browser.close();

}

// ---------------------------------------------------------------------- 汇总输出
const diff = ( a, b ) => {

	const out = {};
	for ( const k of [ 'avg', 'darkRatio', 'maxLum' ] ) {

		if ( a?.[ k ] === undefined || b?.[ k ] === undefined ) continue;
		out[ k ] = +( b[ k ] - a[ k ] ).toFixed( 5 );

	}
	if ( a?.grid9 && b?.grid9 ) out.grid9 = a.grid9.map( ( v, i ) => +( b.grid9[ i ] - v ).toFixed( 4 ) );
	return out;

};

const M = report.metrics;

log( '\n' + '='.repeat( 92 ) );
log( '  proto-gi  acceptance report' );
log( '='.repeat( 92 ) );

log( '\n[env]', JSON.stringify( report.env, null, 2 ) );

if ( report.stats ) {

	const s = report.stats;
	log( '\n[timing]' );
	log( `  first bake (includes pipeline compile) : gpu ${( s.compileMs || 0 ).toFixed( 1 )} ms` );
	for ( const h of ( s.history || [] ) ) {

		log( `  bake#${h.call}: submit ${h.submitMs.toFixed( 2 )} ms  |  gpu(dispatch+fence) ${h.gpuMs.toFixed( 2 )} ms  |  readback ${h.readbackMs.toFixed( 2 )} ms  |  probe flux avg ${h.probeAvg} max ${h.probeMax}` );

	}

	if ( s.bench ) {

		log( `  bench: 3 dispatches × ${s.bench.runs.length}  →  fence median ${s.bench.fenceMedian.toFixed( 2 )} ms, min ${s.bench.fenceMin.toFixed( 2 )} ms  (CPU submit median ${s.bench.submitMedian.toFixed( 2 )} ms)` );
		for ( const r of s.bench.runs ) log( `     - submit ${r.submitMs.toFixed( 2 )} ms / gpu fence ${r.fenceMs.toFixed( 2 )} ms` );

	}

}

log( '\n[metrics]  (linear luminance; darkRatio = fraction of pixels with L < 0.02)' );
for ( const k of [ 'gi_off', 'gi_on', 'gi_on_moved', 'gi_off_moved', 'gi_debug_emissive' ] ) {

	if ( M[ k ] ) log( `  ${k.padEnd( 18 )} avg=${String( M[ k ].avg ).padEnd( 9 )} darkRatio=${String( M[ k ].darkRatio ).padEnd( 8 )} max=${M[ k ].maxLum}` );

}

log( '\n[diff]' );
log( '  GI ON  - GI OFF      :', JSON.stringify( diff( M.gi_off, M.gi_on ) ) );
log( '  (moved) - (not moved):', JSON.stringify( diff( M.gi_on, M.gi_on_moved ) ), '  <- GI 开启时的场变化' );
log( '  control: GI off 移动前后:', JSON.stringify( diff( M.gi_off, M.gi_off_moved ) ) );

log( '\n[shots]' );
for ( const s of report.shots ) log( `  ${s.file}  (${( s.bytes / 1024 ).toFixed( 0 )} KB)  ${s.label}` );

log( '\n[console errors]', report.consoleErrors.length );
for ( const e of report.consoleErrors ) log( '  ' + e );

log( '\n[page log]' );
for ( const l of report.pageLogs ) log( '  ' + l );

if ( report.consoleLogs.length ) {

	log( '\n[console] (' + report.consoleLogs.length + ' lines)' );
	for ( const l of report.consoleLogs.slice( 0, 40 ) ) log( '  ' + l );

}

if ( report.fatal ) log( '\n[fatal]\n' + report.fatal );

fs.writeFileSync( path.join( OUT_DIR, 'proto_gi_report.json' ), JSON.stringify( report, null, 2 ) );

log( '\n' + '='.repeat( 92 ) );
log( report.ok ? '  RESULT: PASS  (no console errors)' : '  RESULT: FAIL  (see console errors above)' );
log( '='.repeat( 92 ) );

process.exit( report.ok ? exitCode : 1 );
