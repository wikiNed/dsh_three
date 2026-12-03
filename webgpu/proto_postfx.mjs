#!/usr/bin/env node
/*
 * proto_postfx.mjs — TSL 后处理验证页截图 + 像素级验收
 * ---------------------------------------------------------------------------
 * 用法:
 *   node proto_postfx.mjs                 # 默认 1280x720
 *   node proto_postfx.mjs --w 1600 --h 900
 *   node proto_postfx.mjs --keep-open     # 不关闭浏览器（调试用，60s 后自动退出）
 *
 * 做的事:
 *   1. 用 Edge 158 打开 proto_postfx.html（file:// + WebGPU）
 *   2. 等页面自检 ok，冻结动画（保证 A/B 差分零噪声）
 *   3. 逐项开关后处理，截图并做像素级对比 —— 证明每个效果确实在起作用
 *   4. 用"全屏纯色探针"断言最终像素 == ACES+sRGB 单次变换的期望值（证明没有双重 tonemap）
 *   5. 汇总 PASS/FAIL，写 shots/postfx/report.json
 *
 * 依赖: puppeteer-core（ds41/package.json 已有）；PNG 解码用 Node 内置 zlib，无第三方依赖。
 */
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname( fileURLToPath( import.meta.url ) );

/* ------------------------------------------------------------------------- */
/* 配置                                                                        */
/* ------------------------------------------------------------------------- */
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = path.join( __dirname, 'proto_postfx.html' );
const OUT = path.join( __dirname, 'shots', 'postfx' );

const argv = process.argv.slice( 2 );
const argOf = ( name, dflt ) => {
  const i = argv.indexOf( '--' + name );
  return i >= 0 && argv[ i + 1 ] ? argv[ i + 1 ] : dflt;
};
const VW = parseInt( argOf( 'w', '1280' ), 10 );
const VH = parseInt( argOf( 'h', '720' ), 10 );
const KEEP_OPEN = argv.includes( '--keep-open' );

const T0 = Date.now();
const reports = [];
const ok = ( name, pass, detail ) => {
  reports.push( { name, pass: !! pass, detail } );
  const tag = pass ? '  PASS' : '  FAIL';
  console.log( `${ tag }  ${ name }  —  ${ detail }` );
};

/* ------------------------------------------------------------------------- */
/* PNG 解码（无第三方依赖：zlib inflate + 手写 5 种 unfilter）                  */
/* ------------------------------------------------------------------------- */
function decodePNG( buf ) {

  if ( buf.readUInt32BE( 0 ) !== 0x89504e47 ) throw new Error( 'not a PNG' );

  let pos = 8;
  let width = 0, height = 0, bitDepth = 8, colorType = 6;
  const idat = [];

  while ( pos < buf.length ) {

    const len = buf.readUInt32BE( pos );
    const type = buf.toString( 'ascii', pos + 4, pos + 8 );
    const data = buf.subarray( pos + 8, pos + 8 + len );

    if ( type === 'IHDR' ) {

      width = data.readUInt32BE( 0 );
      height = data.readUInt32BE( 4 );
      bitDepth = data[ 8 ];
      colorType = data[ 9 ];

    } else if ( type === 'IDAT' ) {

      idat.push( data );

    } else if ( type === 'IEND' ) break;

    pos += 12 + len;

  }

  if ( bitDepth !== 8 ) throw new Error( 'unsupported bitDepth ' + bitDepth );

  const channels = { 0: 1, 2: 3, 4: 2, 6: 4 }[ colorType ];
  if ( ! channels ) throw new Error( 'unsupported colorType ' + colorType );

  const raw = zlib.inflateSync( Buffer.concat( idat ) );
  const bpp = channels;
  const stride = width * bpp;
  const out = Buffer.alloc( height * stride );
  let prev = Buffer.alloc( stride );

  for ( let y = 0; y < height; y ++ ) {

    const ft = raw[ y * ( stride + 1 ) ];
    const line = raw.subarray( y * ( stride + 1 ) + 1, y * ( stride + 1 ) + 1 + stride );
    const cur = out.subarray( y * stride, ( y + 1 ) * stride );
    line.copy( cur );

    for ( let x = 0; x < stride; x ++ ) {

      const a = x >= bpp ? cur[ x - bpp ] : 0;
      const b = prev[ x ];
      const c = x >= bpp ? prev[ x - bpp ] : 0;
      let v = cur[ x ];

      switch ( ft ) {
        case 1: v += a; break;
        case 2: v += b; break;
        case 3: v += ( a + b ) >> 1; break;
        case 4: {
          const p = a + b - c;
          const pa = Math.abs( p - a ), pb = Math.abs( p - b ), pc = Math.abs( p - c );
          v += ( pa <= pb && pa <= pc ) ? a : ( pb <= pc ? b : c );
          break;
        }
        default: break; // ft === 0 → 无 filter
      }

      cur[ x ] = v & 0xff;

    }

    prev = cur;

  }

  return { width, height, channels, data: out };

}

/* ------------------------------------------------------------------------- */
/* 图像度量                                                                    */
/* ------------------------------------------------------------------------- */
const LUM_R = 0.2126, LUM_G = 0.7152, LUM_B = 0.0722;

const lumAt = ( img, x, y ) => {

  const i = ( y * img.width + x ) * img.channels;
  return LUM_R * img.data[ i ] + LUM_G * img.data[ i + 1 ] + LUM_B * img.data[ i + 2 ];

};

/** rect 用归一化坐标 [x0,y0,x1,y1]，y=0 在图像顶部 */
const rectPx = ( img, r ) => ( {
  x0: Math.round( r[ 0 ] * img.width ), y0: Math.round( r[ 1 ] * img.height ),
  x1: Math.round( r[ 2 ] * img.width ), y1: Math.round( r[ 3 ] * img.height )
} );

function meanLum( img, r ) {

  const { x0, y0, x1, y1 } = rectPx( img, r );
  let s = 0, n = 0;

  for ( let y = y0; y < y1; y ++ ) for ( let x = x0; x < x1; x ++ ) { s += lumAt( img, x, y ); n ++; }

  return n ? s / n : 0;

}

/** 两张图在 rect 内的平均亮度绝对差（0..255） */
function meanAbsDiff( a, b, r ) {

  const A = rectPx( a, r );
  let s = 0, n = 0;

  for ( let y = A.y0; y < A.y1; y ++ ) {

    for ( let x = A.x0; x < A.x1; x ++ ) {

      s += Math.abs( lumAt( a, x, y ) - lumAt( b, x, y ) );
      n ++;

    }

  }

  return n ? s / n : 0;

}

/** 平均梯度能量：衡量锐利/模糊 */
function edgeEnergy( img, r ) {

  const { x0, y0, x1, y1 } = rectPx( img, r );
  let s = 0, n = 0;

  for ( let y = y0; y < y1 - 1; y ++ ) {

    for ( let x = x0; x < x1 - 1; x ++ ) {

      const c = lumAt( img, x, y );
      s += Math.abs( lumAt( img, x + 1, y ) - c ) + Math.abs( lumAt( img, x, y + 1 ) - c );
      n ++;

    }

  }

  return n ? s / n : 0;

}

/** 高梯度像素占比：对稀疏高频内容（网格线）比平均梯度更敏感，不被大面积平滑区稀释 */
function edgeCount( img, r, thr ) {

  const { x0, y0, x1, y1 } = rectPx( img, r );
  let n = 0, hit = 0;

  for ( let y = y0; y < y1 - 1; y ++ ) {

    for ( let x = x0; x < x1 - 1; x ++ ) {

      const c = lumAt( img, x, y );
      const g = Math.abs( lumAt( img, x + 1, y ) - c ) + Math.abs( lumAt( img, x, y + 1 ) - c );
      if ( g > thr ) hit ++;
      n ++;

    }

  }

  return hit / Math.max( n, 1 );

}

const RGB = ( img, x, y ) => {

  const i = ( y * img.width + x ) * img.channels;
  return [ img.data[ i ], img.data[ i + 1 ], img.data[ i + 2 ] ];

};

/* 区域常量 */
const R_ALL = [ 0, 0, 1, 1 ];
const R_CENTER = [ 0.38, 0.38, 0.62, 0.62 ];
const R_CORNERS = [ [ 0.02, 0.02, 0.14, 0.16 ], [ 0.86, 0.02, 0.98, 0.16 ], [ 0.02, 0.84, 0.14, 0.98 ], [ 0.86, 0.84, 0.98, 0.98 ] ];
const R_WALL = [ 0.15, 0.10, 0.85, 0.40 ];   // 背景墙网格区（焦外高频内容）
const meanCorners = ( img ) => R_CORNERS.reduce( ( a, r ) => a + meanLum( img, r ), 0 ) / R_CORNERS.length;

/* ------------------------------------------------------------------------- */
/* 主流程                                                                      */
/* ------------------------------------------------------------------------- */
console.log( '='.repeat( 78 ) );
console.log( 'TSL POSTFX · 截图 + 像素级验收' );
console.log( '  page   :', PAGE );
console.log( '  edge   :', EDGE );
console.log( '  view   :', VW + 'x' + VH );
console.log( '  out    :', OUT );
console.log( '='.repeat( 78 ) );

if ( ! fs.existsSync( PAGE ) ) { console.error( '缺少页面文件: ' + PAGE ); process.exit( 2 ); }
if ( ! fs.existsSync( EDGE ) ) { console.error( '找不到 Edge: ' + EDGE ); process.exit( 2 ); }
fs.mkdirSync( OUT, { recursive: true } );

const { default: puppeteer } = await import( 'puppeteer-core' );

const browser = await puppeteer.launch( {
  executablePath: EDGE,
  headless: 'new',
  protocolTimeout: 180000,
  args: [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--enable-unsafe-webgpu',
    '--enable-features=Vulkan',
    '--use-angle=d3d11',
    '--hide-scrollbars',
    '--window-size=' + VW + ',' + VH,
    '--force-device-scale-factor=1'
  ]
} );

const page = await browser.newPage();
await page.setViewport( { width: VW, height: VH, deviceScaleFactor: 1 } );

const consoleAll = [];
const consoleErr = [];
page.on( 'console', ( m ) => {

  const t = m.type();
  const text = m.text();
  consoleAll.push( { type: t, text } );
  if ( t === 'error' ) consoleErr.push( text );

} );
page.on( 'pageerror', ( e ) => consoleErr.push( 'pageerror: ' + ( e.stack || e.message ) ) );
page.on( 'requestfailed', ( r ) => consoleErr.push( 'requestfailed: ' + r.url() + ' ' + ( r.failure()?.errorText || '' ) ) );

const shot = async ( name ) => {

  const file = path.join( OUT, name + '.png' );
  await page.screenshot( { path: file, type: 'png', captureBeyondViewport: false } );
  return decodePNG( fs.readFileSync( file ) );

};

const waitFrames = ( n ) => page.evaluate( ( n ) => new Promise( ( resolve ) => {

  const target = window.__postfx.frames + n;
  const tick = () => ( window.__postfx.frames >= target ? resolve() : requestAnimationFrame( tick ) );
  tick();

} ), n );

const api = ( fn, ...args ) => page.evaluate( ( fn, args ) => window.__postfx.api[ fn ]( ...args ), fn, args );

let exitCode = 0;
const fail = ( msg ) => { console.error( 'FATAL: ' + msg ); exitCode = 1; };

try {

  /* ---- 1. 打开页面 ------------------------------------------------------ */
  const url = 'file:///' + PAGE.replace( /\\/g, '/' );
  console.log( '\n> 打开页面…' );
  await page.goto( url, { waitUntil: 'load', timeout: 120000 } );

  await page.waitForFunction( 'window.__postfx && window.__postfx.ok === true', { timeout: 120000, polling: 250 } );
  await waitFrames( 30 );

  const info = await page.evaluate( () => ( {
    checklist: window.__postfx.checklist,
    params: window.__postfx.params,
    probe: window.__postfx.probe,
    revision: window.__postfx.revision,
    backend: window.__postfx.backend,
    stage: window.__postfx.stage,
    log: window.__postfx.log
  } ) );

  console.log( '\n--- 页面自检 ---' );
  console.log( 'three r' + info.revision + ' · backend=' + info.backend + ' · stage=' + info.stage );
  console.log( 'checklist:', JSON.stringify( info.checklist ) );
  console.log( 'params   :', JSON.stringify( info.params ) );
  console.log( 'probe    :', JSON.stringify( info.probe ) );
  for ( const line of info.log ) console.log( '  · ' + line );

  ok( '页面加载 + pipeline 运行', info.stage === 'running', 'stage=' + info.stage + ' backend=' + info.backend );

  const cl = info.checklist;
  ok( 'checklist 6 项全部 true', Object.values( cl ).every( Boolean ), JSON.stringify( cl ) );

  /* ---- 2. 冻结动画 → 差分零噪声 ---------------------------------------- */
  await api( 'freeze', true );
  await waitFrames( 4 );
  console.log( '\n--- 截图（动画已冻结，A/B 差分无运动噪声）---' );

  const main = await shot( '00_main' );
  const noise = await shot( '01_noise_floor' );
  const noiseAll = meanAbsDiff( main, noise, R_ALL );
  ok( '冻结后两帧完全相同（差分噪声基线）', noiseAll < 0.05, 'meanAbsDiff=' + noiseAll.toFixed( 4 ) + ' / 255' );

  /* ---- 3. 探针：证明只做了一次 tonemap + sRGB 编码 ---------------------- */
  await api( 'probe', 2 );                 // 2 = 全屏纯色
  await waitFrames( 4 );
  const probeImg = await shot( '02_probe_fullscreen' );
  await api( 'probe', 0 );
  await waitFrames( 4 );

  const pc = RGB( probeImg, probeImg.width >> 1, probeImg.height >> 1 );
  const exp = info.probe.expected;
  const wrong = info.probe.doubleTonemapped;
  const dExp = Math.max( ...pc.map( ( v, i ) => Math.abs( v - exp[ i ] ) ) );
  const dWrong = Math.max( ...pc.map( ( v, i ) => Math.abs( v - wrong[ i ] ) ) );
  ok(
    '最终像素 == ACES+sRGB 单次变换期望值（无双重 tonemap）',
    dExp <= 4,
    '实测 ' + JSON.stringify( pc ) + ' vs 期望 ' + JSON.stringify( exp ) + ' (Δ=' + dExp + ')'
      + ' · 若二次 tonemap 会是 ' + JSON.stringify( wrong ) + ' (Δ=' + dWrong + ')'
  );

  /* ---- 4. 逐项 A/B 差分 ------------------------------------------------- */
  console.log( '\n--- 逐项 A/B 差分（每项单独关闭后与 main 对比）---' );

  const abTest = async ( name, setter, restore, rect = R_ALL, extra ) => {

    await setter();
    await waitFrames( 4 );
    const off = await shot( name.file );
    await restore();
    await waitFrames( 4);

    const diff = meanAbsDiff( main, off, rect );
    const sig = diff / Math.max( noiseAll, 0.01 );
    let pass = diff > 1.0;
    let detail = name.label + ' meanAbsDiff=' + diff.toFixed( 2 ) + ' (' + sig.toFixed( 0 ) + '× 噪声)';
    if ( extra ) {

      const e = extra( off );
      pass = pass && e.pass;
      detail += ' · ' + e.detail;

    }

    ok( name.label, pass, detail );
    return off;

  };

  // (2) bloom
  await abTest(
    { label: 'bloom 生效（关闭后画面变化）', file: '03_bloom_off' },
    () => api( 'bloom', 0 ), () => api( 'bloom', 1.0 )
  );

  // (4) 体积光
  const noShafts = await abTest(
    { label: '体积光 raymarch 生效（关闭后光柱消失）', file: '04_shafts_off' },
    () => api( 'shafts', 0 ), () => api( 'shafts', 1.25 )
  );

  // (3) dof：关闭后应该更锐利（背景墙网格线的高梯度像素变多）
  const noDof = await abTest(
    { label: '景深生效（关闭后背景网格更清晰）', file: '05_dof_off' },
    () => api( 'bokeh', 0 ), () => api( 'bokeh', 9.5 ),
    R_WALL,
    ( off ) => {

      const cOff = edgeCount( off, R_WALL, 16 );
      const cOn = edgeCount( main, R_WALL, 16 );
      const eOff = edgeEnergy( off, R_WALL );
      const eOn = edgeEnergy( main, R_WALL );
      return {
        pass: cOff > cOn * 1.12,
        detail: '高梯度像素 关=' + ( cOff * 100 ).toFixed( 2 ) + '% 开=' + ( cOn * 100 ).toFixed( 2 ) + '% ('
          + ( cOff / Math.max( cOn, 1e-9 ) ).toFixed( 2 ) + '×) · 平均梯度 关=' + eOff.toFixed( 2 ) + ' 开=' + eOn.toFixed( 2 )
      };

    }
  );

  // (5a) 暗角
  await abTest(
    { label: '暗角生效（关闭后四角变亮）', file: '06_vignette_off' },
    () => api( 'vig', 0 ), () => api( 'vig', 0.62 ),
    R_ALL,
    ( off ) => {

      const cOn = meanCorners( main ), cOff = meanCorners( off );
      const centerOn = meanLum( main, R_CENTER ), centerOff = meanLum( off, R_CENTER );
      return {
        pass: cOff > cOn + 0.5 && ( centerOn / Math.max( cOn, 1e-6 ) ) > 1.15,
        detail: '四角亮度 开=' + cOn.toFixed( 2 ) + ' 关=' + cOff.toFixed( 2 )
          + ' · 开时 中心/四角=' + ( centerOn / Math.max( cOn, 1e-6 ) ).toFixed( 2 )
      };

    }
  );

  // (5b) 胶片颗粒
  await abTest(
    { label: '胶片颗粒生效（关闭后画面变化）', file: '07_grain_off' },
    () => api( 'grain', 0 ), () => api( 'grain', 0.055 ),
    [ 0.2, 0.2, 0.8, 0.8 ]
  );

  // (5c) S 曲线 + split toning
  await abTest(
    { label: 'S 曲线 + split toning 生效', file: '08_grade_off' },
    async () => { await api( 'sCurve', 0 ); await api( 'split', 0 ); },
    async () => { await api( 'sCurve', 0.42 ); await api( 'split', 1.0 ); }
  );

  /* ---- 5. 最终全效画面（确保恢复后重拍一张作为交付图）------------------ */
  await waitFrames( 6 );
  const final = await shot( '09_final' );
  const finalVsMain = meanAbsDiff( main, final, R_ALL );
  ok( '参数全部恢复（终图与首图一致）', finalVsMain < 0.05, 'meanAbsDiff=' + finalVsMain.toFixed( 4 ) );

  /* ---- 6. 图像层面的定性检查 ------------------------------------------- */
  console.log( '\n--- 图像内容检查 ---' );
  const centerL = meanLum( final, R_CENTER );
  const cornerL = meanCorners( final );
  ok( '画面存在暗角（中心明显亮于四角）', centerL > cornerL * 1.2, '中心=' + centerL.toFixed( 2 ) + ' 四角=' + cornerL.toFixed( 2 ) + ' 比=' + ( centerL / Math.max( cornerL, 1e-6 ) ).toFixed( 2 ) );

  const shaftBand = meanLum( final, [ 0.15, 0.10, 0.85, 0.45 ] );
  ok( '画面上部有明显亮区（光柱/光晕）', shaftBand > 6, '上部平均亮度=' + shaftBand.toFixed( 2 ) + ' / 255' );

  const bright = RGB( final, Math.round( final.width * 0.5 ), Math.round( final.height * 0.5 ) );
  ok( '主画面非纯黑/非纯白（HDR 内容正常）', bright.some( ( v ) => v > 8 ) && bright.some( ( v ) => v < 250 ), '中心像素=' + JSON.stringify( bright ) );

  /* ---- 7. console 检查 -------------------------------------------------- */
  console.log( '\n--- 浏览器控制台 ---' );
  if ( consoleAll.length ) {

    for ( const c of consoleAll ) console.log( '  [' + c.type + '] ' + c.text.slice( 0, 300 ) );

  } else {

    console.log( '  (无输出)' );

  }

  ok( '无 console error / pageerror', consoleErr.length === 0, consoleErr.length ? JSON.stringify( consoleErr.slice( 0, 5 ) ) : '0 条' );

} catch ( e ) {

  fail( e && e.stack ? e.stack : String( e ) );

} finally {

  /* ---- 汇总 ------------------------------------------------------------- */
  const passed = reports.filter( ( r ) => r.pass ).length;
  const total = reports.length;
  console.log( '\n' + '='.repeat( 78 ) );
  console.log( `结果: ${ passed }/${ total } PASS · ${ ( ( Date.now() - T0 ) / 1000 ).toFixed( 1 ) }s` );

  if ( exitCode === 0 && passed !== total ) exitCode = 1;
  console.log( '截图目录:', OUT );
  console.log( '='.repeat( 78 ) );

  const report = {
    generatedAt: new Date().toISOString(),
    page: PAGE,
    viewport: [ VW, VH ],
    totals: { passed, total, exitCode },
    consoleErrors: consoleErr,
    consoleLog: consoleAll.map( ( c ) => '[' + c.type + '] ' + c.text ),
    checks: reports
  };
  fs.writeFileSync( path.join( OUT, 'report.json' ), JSON.stringify( report, null, 2 ) );
  console.log( '报告:', path.join( OUT, 'report.json' ) );

  if ( KEEP_OPEN ) await new Promise( ( r ) => setTimeout( r, 60000 ) );
  await browser.close();
  process.exit( exitCode );

}
