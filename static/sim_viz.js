// シミュレーション版 可視化プレイヤー（並行記録・代表試行のアニメーション再生）
// window.SIM_DATA（simulation.py が生成し、race.html に埋め込まれる）から描画する。
// コースは course_geometry.json の 1周距離・最終直線・回り方向から組み立てる。
(function () {
  const SIM = window.SIM_DATA;
  if (!SIM || !SIM.trajectory) return;
  let T = SIM.trajectory;
  const WAKU_COLORS = {1: "#f5f5f5", 2: "#222222", 3: "#e03a3a", 4: "#2b5fc7",
                       5: "#f2c41c", 6: "#2e9e4f", 7: "#f07d1c", 8: "#ef7fa8"};
  const WAKU_TEXT = {1: "#222", 2: "#fff", 3: "#fff", 4: "#fff",
                     5: "#222", 6: "#fff", 7: "#fff", 8: "#222"};
  const NS = 'http://www.w3.org/2000/svg';
  const lapM = T.lap_m, strM = T.final_straight_m, dist = T.distance;
  const direction = T.direction || 'left';
  const flip = direction === 'right';
  // レースビュー: 区間ごとに実際の進行方向で描く（固定した視点からの投影）。
  // 右回り: 向正面は右向き、1〜4コーナーは右カーブ、最後の直線は左向き（左が前）。
  // 左回り: 向正面は左向き、コーナーは左カーブ、最後の直線は右向き（右が前）。
  const mirrorSide = flip;  // 高低差インセットの置き場所だけに使う
  const W = 900, H = 400;

  // ---- コース形状（2直線＋2半円のスタジアム型。比率はジオメトリ通り） ----
  const rM = Math.max(30, (lapM - 2 * strM) / (2 * Math.PI));
  const widthM = strM + 2 * rM, heightM = 2 * rM;
  const scale = Math.min(840 / widthM, 315 / heightM);
  const strPx = strM * scale, rPx = rM * scale;
  const cx = W / 2, cy = H / 2 + 8;
  const x0 = cx - strPx / 2, x1 = cx + strPx / 2;
  const yBot = cy + rPx, yTop = cy - rPx;
  const pathD = `M ${x0} ${yBot} L ${x1} ${yBot} A ${rPx} ${rPx} 0 0 0 ${x1} ${yTop} L ${x0} ${yTop} A ${rPx} ${rPx} 0 0 0 ${x0} ${yBot} Z`;

  const svg = document.getElementById('sim-track');
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const gFlip = el('g', flip ? {transform: `translate(${W},0) scale(-1,1)`} : {}, svg);
  const lapPath = el('path', {d: pathD, fill: 'none', stroke: '#3f7a3a',
    'stroke-width': 26, 'stroke-linecap': 'round', opacity: 0.85}, gFlip);
  el('path', {d: pathD, fill: 'none', stroke: '#274d24', 'stroke-width': 2}, gFlip);
  // 最後の3F（残り600m〜ゴール）のハイライト
  const goalMargin = strM >= 400 ? 33 : Math.max(10, strM * 0.07);
  const pGoal = strM - goalMargin;
  const s0 = ((pGoal - 600) % lapM + lapM) % lapM;
  let dash;
  if (s0 + 600 <= lapM) dash = `0 ${s0} 600 ${lapM - s0 - 600}`;
  else { const a = s0 + 600 - lapM; dash = `${a} ${lapM - 600} ${600 - a}`; }
  el('path', {d: pathD, fill: 'none', stroke: '#f07d1c', 'stroke-width': 26,
    opacity: 0.38, pathLength: lapM, 'stroke-dasharray': dash,
    'pointer-events': 'none'}, gFlip);
  const Lpx = lapPath.getTotalLength();
  function ptAt(p) { return lapPath.getPointAtLength(((p % lapM + lapM) % lapM) / lapM * Lpx); }
  // コーナーと直線の注記（走行順：最後の直線→1・2コーナー→向正面→3・4コーナー）
  {
    const arcM = Math.PI * rM;
    const backM = lapM - 2 * strM - 2 * arcM >= 0 ? strM : strM;
    const items = [
      [strM + arcM * 0.25, '1コーナー'], [strM + arcM * 0.75, '2コーナー'],
      [strM + arcM + backM / 2, '向正面'],
      [strM + arcM + backM + arcM * 0.25, '3コーナー'], [strM + arcM + backM + arcM * 0.75, '4コーナー'],
      [strM / 2, '最後の直線（' + strM + 'm）']];
    items.forEach(([p, label]) => {
      const pt = ptAt(p);
      let x = flip ? W - pt.x : pt.x, y = pt.y;
      const ox = x - cx, oy = y - cy, m = Math.hypot(ox, oy) || 1;
      const t = el('text', {x: Math.max(46, Math.min(854, x - ox / m * 36)), y: y - oy / m * 36 + 4, 'text-anchor': 'middle',
        fill: '#c8d4de', 'font-size': 13.5, 'font-weight': 'bold'}, svg);
      t.textContent = label;
    });
    // 進行方向の矢印（2か所）
    [[strM * 0.55], [strM + arcM + backM * 0.5]].forEach(([p]) => {
      const a = ptAt(p), b = ptAt(p + 2);
      let dx = b.x - a.x, dy = b.y - a.y; const m = Math.hypot(dx, dy) || 1; dx /= m; dy /= m;
      if (flip) dx = -dx;
      const x = flip ? W - a.x : a.x, y = a.y;
      const px = -dy, py = dx;
      const poly = el('polygon', {fill: '#ffffff', opacity: 0.95, stroke: '#0c0f12', 'stroke-width': 1.5,
        points: `${x + dx * 17},${y + dy * 17} ${x - dx * 11 + px * 9},${y - dy * 11 + py * 9} ${x - dx * 11 - px * 9},${y - dy * 11 - py * 9}`}, svg);
    });
  }
  function screenPt(p, lat) {
    const pt = ptAt(p), pt2 = ptAt(p + 2);
    let dx = pt2.x - pt.x, dy = pt2.y - pt.y;
    const m = Math.hypot(dx, dy) || 1; dx /= m; dy /= m;
    const lx = pt.x + (-dy) * lat, ly = pt.y + dx * lat;
    return {x: flip ? W - lx : lx, y: ly};
  }
  function marker(p, color, width, label, labelDy) {
    const a = ptAt(p), t = ptAt(p + 2);
    let dx = t.x - a.x, dy = t.y - a.y;
    const m = Math.hypot(dx, dy) || 1; dx /= m; dy /= m;
    el('line', {x1: a.x - (-dy) * 19, y1: a.y - dx * 19,
                x2: a.x + (-dy) * 19, y2: a.y + dx * 19,
                stroke: color, 'stroke-width': width}, gFlip);
    const sp = screenPt(p, 0);
    const tx = el('text', {x: sp.x, y: sp.y + labelDy, fill: color,
      'font-size': 12, 'text-anchor': 'middle'}, svg);
    tx.textContent = label;
  }
  const pStart = ((pGoal - dist) % lapM + lapM) % lapM;
  marker(pStart, '#9fb0c0', 3, 'スタート', -24);
  marker(pGoal, '#e8edf2', 4, 'ゴール', -24);
  // ラベル類
  function label(p, text, dy, color, size) {
    const sp = screenPt(p, 0);
    const tx = el('text', {x: sp.x, y: sp.y + dy, fill: color || '#9fb0c0',
      'font-size': size || 13, 'text-anchor': 'middle'}, svg);
    tx.textContent = text;
  }
  const ctr = el('text', {x: cx, y: cy - 14, fill: '#9fb0c0', 'font-size': 13,
    'text-anchor': 'middle'}, svg);
  ctr.textContent = `${T.venue || ''} ${T.surface || ''}（1周 ${lapM}m・${flip ? '右回り' : '左回り'}）`;
  const dirT = el('text', {x: cx, y: cy + 30, fill: '#ffd94d', 'font-size': 19,
    'font-weight': 'bold', 'text-anchor': 'middle'}, svg);
  dirT.textContent = flip ? '右回り ↻（時計回り）' : '左回り ↺（反時計回り）';
  const dirT2 = el('text', {x: cx, y: cy + 54, fill: '#9fb0c0', 'font-size': 12,
    'text-anchor': 'middle'}, svg);
  dirT2.textContent = '白い矢印の向きに走ります';
  const l3t = el('text', {x: cx, y: yBot + 62, fill: '#f07d1c', 'font-size': 12,
    'text-anchor': 'middle'}, svg);
  l3t.textContent = '最後の3F（残り600m〜）';
  // 進行方向の矢印（反転グループ内）
  const ag = el('g', {}, gFlip);
  [0.08, 0.33, 0.58, 0.83].forEach(fr => {
    const pt = lapPath.getPointAtLength(fr * Lpx);
    const pt2 = lapPath.getPointAtLength(fr * Lpx + 3);
    const ang = Math.atan2(pt2.y - pt.y, pt2.x - pt.x) * 180 / Math.PI;
    el('polygon', {points: '-11,-9 16,0 -11,9', fill: '#ffffff', opacity: 0.95, stroke: '#0c0f12', 'stroke-width': 1.5,
      transform: `translate(${pt.x} ${pt.y}) rotate(${ang})`}, ag);
  });

  // ---- 馬ドット（全体コース） ----
  const gDots = el('g', {}, svg);
  const els = {};
  T.horses.forEach(h => {
    const color = WAKU_COLORS[h.waku], tc = WAKU_TEXT[h.waku];
    const c = el('circle', {r: 13.5, fill: color, stroke: '#0c0f12', 'stroke-width': 1.5}, gDots);
    const t = el('text', {'text-anchor': 'middle', dy: 4, 'font-size': 13,
      'font-weight': 'bold', fill: tc}, gDots);
    t.textContent = h.no;
    els[h.no] = {c, t};
  });
  function elevAt(d) {
    const P = T.elev_profile;
    if (!P || P.length < 2) return 0;
    if (d <= P[0][0]) return P[0][1];
    for (let i = 1; i < P.length; i++) {
      if (d <= P[i][0]) {
        const k = (d - P[i - 1][0]) / Math.max(P[i][0] - P[i - 1][0], 0.001);
        return P[i - 1][1] + (P[i][1] - P[i - 1][1]) * k;
      }
    }
    return P[P.length - 1][1];
  }
  const COATS = ['#7a4a2b', '#5d3a22', '#8a5a33', '#4a2f1d', '#96684a', '#6e4525'];
  // ---- レースビュー（横スクロール・キャラクタ） ----
  const sideSvg = document.getElementById('sim-side');
  let viewW = 150;
  let PXM = 850 / viewW;  // 表示幅(viewW m)を画面850pxに収める
  const isTurf = (T.surface || '').indexOf('芝') >= 0;
  const groundCol = isTurf ? '#4d8a3d' : '#b08954';
  const groundCol2 = isTurf ? '#3f7a3a' : '#96703f';
  el('rect', {x: 0, y: 0, width: 900, height: 150, fill: '#79a6d8'}, sideSvg);
  el('rect', {x: 0, y: 118, width: 900, height: 34, fill: '#5d8a4a'}, sideSvg);
  el('rect', {x: 0, y: 150, width: 900, height: 210, fill: groundCol}, sideSvg);
  el('rect', {x: 0, y: 252, width: 900, height: 108, fill: groundCol2, opacity: 0.55}, sideSvg);
  const gWorld = el('g', {}, sideSvg);
  const gGrid = el('g', {}, sideSvg);
  function drawSideGrid() {
    while (gGrid.firstChild) gGrid.removeChild(gGrid.firstChild);
    const step = viewW >= 120 ? 20 : 10;
    for (let m = step; m < viewW; m += step) {
      const x = 610 - m * PXM;
      if (x < 4) break;
      el('line', {x1: x, x2: x, y1: 150, y2: 332, stroke: '#e8edf2', 'stroke-width': 1,
        'stroke-dasharray': '3 5', opacity: 0.35}, gGrid);
      const tx = el('text', {x: x, y: 348, 'text-anchor': 'middle', fill: '#c8d4de', 'font-size': 12}, gGrid);
      tx.textContent = '-' + m + 'm';
    }
  }
  function buildWorld() {
    while (gWorld.firstChild) gWorld.removeChild(gWorld.firstChild);
  // 木々（遠景・世界座標）
  for (let m = -60; m < dist + 240; m += 37) {
    const tx = m * PXM, th = 26 + ((m * 7919) % 13);
    el('rect', {x: tx + 8, y: 118 - th + 18, width: 4, height: th - 12, fill: '#5a4632'}, gWorld);
    el('circle', {cx: tx + 10, cy: 118 - th + 14, r: th * 0.62, fill: '#3e6b34'}, gWorld);
  }
  // ラチ（柵）: 支柱と横棒
  for (let m = -50; m < dist + 200; m += 10) {
    el('rect', {x: m * PXM, y: 196, width: 3, height: 62, fill: '#dfe6ec'}, gWorld);
  }
  el('rect', {x: -50 * PXM, y: 196, width: (dist + 250) * PXM, height: 4, fill: '#eef3f7'}, gWorld);
  el('rect', {x: -50 * PXM, y: 226, width: (dist + 250) * PXM, height: 3, fill: '#d7dfe6'}, gWorld);
  // 距離標（200mごと）
  for (let m = 200; m < dist; m += 200) {
    const bx = m * PXM;
    el('rect', {x: bx, y: 286, width: 3, height: 30, fill: '#e8edf2'}, gWorld);
    const bt = el('text', {x: bx + 5, y: 300, fill: '#e8edf2', 'font-size': 15}, gWorld);
    bt.textContent = (dist - m) + '';
  }
  // ゴール板
  const gx = dist * PXM;
  el('rect', {x: gx - 5, y: 120, width: 10, height: 196, fill: '#2b5fc7'}, gWorld);
  el('rect', {x: gx - 34, y: 104, width: 68, height: 24, fill: '#20303e', stroke: '#e8edf2', 'stroke-width': 1.5}, gWorld);
  const gt = el('text', {x: gx, y: 121, fill: '#fff', 'font-size': 15, 'text-anchor': 'middle', 'font-weight': 'bold'}, gWorld);
  gt.textContent = 'ゴール';
  }
  buildWorld();
  drawSideGrid();
  const gBend = el('g', {}, sideSvg);
  const gSideHorses = el('g', {}, sideSvg);
  const labAttrs = {x: 10};
  const labIn = el('text', Object.assign({}, labAttrs, {y: 208, fill: '#e8edf2', 'font-size': 13, opacity: 0.85}), sideSvg);
  labIn.textContent = '内';
  const labOut = el('text', Object.assign({}, labAttrs, {y: 330, fill: '#e8edf2', 'font-size': 13, opacity: 0.85}), sideSvg);
  labOut.textContent = '外';
  // 進行方向バナー（区間ごとに更新。矢印の向きに走る）
  let bannerTx = null, bannerArrow = null;
  {
    const bg = el('g', {}, sideSvg);
    el('rect', {x: 10, y: 10, width: 352, height: 34, rx: 17, fill: '#141a21', opacity: 0.88}, bg);
    bannerTx = el('text', {x: 24, y: 33, fill: '#ffd94d', 'font-size': 16.5, 'font-weight': 'bold'}, bg);
    bannerArrow = el('polygon', {fill: '#ffd94d'}, bg);
  }
  function shade(hex, f) {
    const n = parseInt(hex.slice(1), 16);
    const r = Math.round(((n >> 16) & 255) * f), gg = Math.round(((n >> 8) & 255) * f), bb = Math.round((n & 255) * f);
    return `rgb(${r},${gg},${bb})`;
  }
  function buildSideHorse(h, hi) {
    const g = el('g', {}, gSideHorses);
    const coat = COATS[hi % COATS.length];
    const dark = shade(coat, 0.62), mid = shade(coat, 0.82);
    const silk = WAKU_COLORS[h.waku] || '#888';
    function leg(pivotX, pivotY, colr) {
      const lg = el('g', {transform: `translate(${pivotX} ${pivotY})`}, g);
      el('line', {x1: 0, y1: 0, x2: 0.8, y2: 8, stroke: colr, 'stroke-width': 6, 'stroke-linecap': 'round'}, lg);
      el('line', {x1: 0.8, y1: 8, x2: 0.2, y2: 15, stroke: colr, 'stroke-width': 4.2, 'stroke-linecap': 'round'}, lg);
      el('rect', {x: -2, y: 14.5, width: 7, height: 3.4, rx: 1.4, fill: '#241a12'}, lg);
      return lg;
    }
    el('ellipse', {cx: 0, cy: 31, rx: 27, ry: 5, fill: '#000', opacity: 0.28}, g);
    // 進行方向（右）への疾走感：尾の後ろの風切り線
    el('path', {d: 'M-34 -2 L-52 -2 M-32 7 L-46 7', stroke: '#ffffff', 'stroke-width': 2, opacity: 0.45, 'stroke-linecap': 'round'}, g);
    const legB2 = leg(-11, 14, dark), legF2 = leg(8, 14.5, dark);
    // 尾
    const tail = el('g', {transform: 'translate(-23 -4)'}, g);
    el('path', {d: 'M0 0 q-8 6 -9 16 q-0.5 7 2 11 q-4 -13 -1.5 -22 q1 -5 7.5 -5 z', fill: '#2e2119'}, tail);
    // 丸い体
    el('ellipse', {cx: -2, cy: 1, rx: 24, ry: 17.5, fill: coat, stroke: dark, 'stroke-width': 1.6}, g);
    el('ellipse', {cx: -4, cy: 8, rx: 17, ry: 9, fill: mid, opacity: 0.5}, g);
    // ゼッケン
    el('rect', {x: -9, y: -3, width: 23, height: 16, rx: 3, fill: '#f4f6f8', stroke: '#9aa4ad', 'stroke-width': 0.8}, g);
    const num = el('text', {x: 2.5, y: 10.5, 'text-anchor': 'middle', 'font-size': 13.5, 'font-weight': 'bold', fill: '#222'}, g);
    num.textContent = h.no;
    // 騎手（小さめ・ちょこんと）
    el('path', {d: 'M-6 -12 L4 -21 Q7 -23.5 9.5 -21 L8 -14 L-1 -8 Z', fill: silk}, g);
    el('path', {d: 'M7 -20 L20 -15 L21 -12.5 L8 -16 Z', fill: silk}, g);
    el('line', {x1: 20, y1: -14, x2: 30, y2: -15, stroke: '#3a2c1c', 'stroke-width': 1.5}, g);
    el('path', {d: 'M-3 -9 L3 -2 L2 6 L-0.5 6 L-0.5 -1 L-5.5 -6 Z', fill: '#e8e4da'}, g);
    el('rect', {x: -1.2, y: 5, width: 3.2, height: 5.5, rx: 1.1, fill: '#1c1c1c', transform: 'rotate(8 0.4 8)'}, g);
    el('circle', {cx: 6.5, cy: -25, r: 4.8, fill: '#e8b48c'}, g);
    el('path', {d: 'M1.5 -26.5 a5.2 5.2 0 0 1 10.5 -1 l1.6 1.6 l-12.5 0.5 z', fill: silk}, g);
    // 大きな頭（縦長にして馬らしく）
    el('path', {d: 'M8 -8 Q14 -20 20 -24 L27 -18 Q22 -6 14 0 Q8 -2 8 -8 Z', fill: coat}, g);
    el('path', {d: 'M15 -25 Q10 -14 7 -4 L3 -6 Q7 -18 12 -27 Z', fill: '#2e2119', opacity: 0.9}, g);
    el('path', {d: 'M17 -27 l-0.5 -8 l5 5 z', fill: coat}, g);
    el('path', {d: 'M24 -28.5 l1.5 -8 l4 6 z', fill: coat}, g);
    el('path', {d: 'M16 -28.5 q5 -4.5 9 -0.5 q-4.5 2.5 -9 0.5 z', fill: '#2e2119'}, g);
    el('ellipse', {cx: 31, cy: -17, rx: 15.5, ry: 8.6, fill: coat, transform: 'rotate(32 31 -17)'}, g);
    el('ellipse', {cx: 42.5, cy: -9, rx: 5.6, ry: 4.2, fill: '#c9a87f', transform: 'rotate(32 42.5 -9)'}, g);
    el('circle', {cx: 45, cy: -8, r: 1.05, fill: '#5a4632'}, g);
    el('path', {d: 'M39 -3.5 q3.5 1 6.5 -0.5', stroke: '#5a4632', 'stroke-width': 1.1, fill: 'none'}, g);
    el('path', {d: 'M22 -24.5 q7 6.5 16 8.5', stroke: '#241a12', 'stroke-width': 2.4, fill: 'none'}, g);
    el('path', {d: 'M36.5 -15.5 q1.5 4.5 0.5 8.5', stroke: '#241a12', 'stroke-width': 2, fill: 'none'}, g);
    el('ellipse', {cx: 27.5, cy: -20.5, rx: 2.1, ry: 3.1, fill: '#fff', transform: 'rotate(18 27.5 -20.5)'}, g);
    el('ellipse', {cx: 28.2, cy: -20.3, rx: 1.3, ry: 2.1, fill: '#14100c', transform: 'rotate(18 28.2 -20.3)'}, g);
    el('circle', {cx: 28.8, cy: -21.4, r: 0.62, fill: '#fff'}, g);
    // 馬番バッジ（隊列の中で誰か分かるよう頭上に枠色で表示）
    el('circle', {cx: -2, cy: -44, r: 11, fill: silk, stroke: '#ffffff', 'stroke-width': 2}, g);
    const bnum = el('text', {x: -2, y: -39.5, 'text-anchor': 'middle', 'font-size': 13, 'font-weight': 'bold', fill: WAKU_TEXT[h.waku] || '#222'}, g);
    bnum.textContent = h.no;
    const legFe = leg(15, 13.5, coat), legBe = leg(-17, 13.5, coat);
    return {g, legF: {el: legFe, x: 15, y: 13.5}, legB: {el: legBe, x: -17, y: 13.5},
            legF2: {el: legF2, x: 8, y: 14.5}, legB2: {el: legB2, x: -11, y: 14},
            tail: {el: tail}, phaseOff: hi * 0.9, num, bnum};
  }
  const sels = {};
  T.horses.forEach((h, hi) => { sels[h.no] = buildSideHorse(h, hi); });
  // 先頭馬の名前タグ
  const tagG = el('g', {}, sideSvg);
  const tagRect = el('rect', {rx: 7, fill: '#141a21', opacity: 0.88}, tagG);
  const tagTx = el('text', {fill: '#fff', 'font-size': 17, 'font-weight': 'bold', 'text-anchor': 'middle'}, tagG);
  // 高低差インセット（レースビュー左下）
  let sideElevDot = null, sideSlopeTx = null;
  if (T.elev_profile && T.elev_profile.length > 1) {
    const eg = el('g', {}, sideSvg);
    const elevX = mirrorSide ? 642 : 8;
    el('rect', {x: elevX, y: 292, width: 250, height: 60, rx: 6, fill: '#0d141b', opacity: 0.85}, eg);
    const hs = T.elev_profile.map(p => p[1]);
    const minH = Math.min(...hs), maxH = Math.max(...hs);
    const spanH = Math.max(maxH - minH, 0.5);
    const pts = T.elev_profile.map(p =>
      (elevX + 8 + p[0] / dist * 234).toFixed(1) + ',' + (342 - (p[1] - minH) / spanH * 30).toFixed(1)).join(' ');
    el('polyline', {points: pts, fill: 'none', stroke: '#7fc97f', 'stroke-width': 1.8}, eg);
    sideElevDot = el('circle', {r: 3.4, fill: '#ffd94d', stroke: '#0c0f12', 'stroke-width': 0.8}, eg);
    const et = el('text', {x: elevX + 8, y: 310, fill: '#cfe3cf', 'font-size': 13}, eg);
    et.textContent = '高低差 ' + (T.elev_diff_m || 0) + 'm';
    sideSlopeTx = el('text', {x: elevX + 100, y: 310, fill: '#ffd94d', 'font-size': 13}, eg);
  }
  // コース上の位置 q（最後の直線の始まり=0、走行方向に増加）での進行方向。
  // hx: 画面右が正 / hy: 画面下が正（コース図と同じ向き）。
  function headingAt(q) {
    const arcM = Math.PI * rM;
    q = ((q % lapM) + lapM) % lapM;
    let hx, hy, seg;
    if (q < strM) { seg = '最後の直線'; hx = flip ? -1 : 1; hy = 0; }
    else if (q < strM + arcM) {
      seg = '1・2コーナー';
      const a = (q - strM) / rM;
      if (flip) { hx = -Math.cos(a); hy = -Math.sin(a); }
      else { hx = Math.cos(a); hy = -Math.sin(a); }
    } else if (q < 2 * strM + arcM) { seg = '向正面'; hx = flip ? 1 : -1; hy = 0; }
    else {
      seg = '3・4コーナー';
      const a = (q - 2 * strM - arcM) / rM;
      if (flip) { hx = Math.cos(a); hy = Math.sin(a); }
      else { hx = -Math.cos(a); hy = Math.sin(a); }
    }
    return {hx, hy, seg};
  }
  // 内側（コース中心側）の画面方向。右回りは進行方向の右、左回りは左。
  function insideNormal(hx, hy) {
    const vx = flip ? -hy : hy, vy = flip ? hx : -hx;
    const m = Math.hypot(vx, vy) || 1;
    return {x: vx / m, y: vy / m};
  }
  // ---- 順位リスト ----
  const ordersBox = document.getElementById('sim-orders');
  ordersBox.style.gridTemplateRows = `repeat(${Math.ceil(T.horses.length / 2)}, auto)`;
  const orderInfo = window.SIM_ORDER_INFO || {};
  const simAgg = {};
  (SIM.horses || []).forEach(h => { simAgg[h.no] = h; });
  T.horses.forEach(h => {
    const d = document.createElement('div');
    d.className = 'ord'; d.id = 'sim-ord' + h.no;
    const oi = orderInfo[h.no] || orderInfo[String(h.no)] || {};
    const pop = oi.pop ? `${oi.pop}人気` : '';
    const odds = oi.odds && oi.odds !== '---' ? `(${oi.odds})` : '';
    const agg = simAgg[h.no] || {};
    const wr = agg.win_rate != null ? `sim勝率${(agg.win_rate * 100).toFixed(1)}%` : '';
    const meta = [pop + odds, wr].filter(Boolean).join(' ');
    d.innerHTML = `<span class="rk"></span><span class="chip" style="background:${WAKU_COLORS[h.waku]};color:${WAKU_TEXT[h.waku]}">${h.no}</span> <span class="oname">${h.name}</span>` +
      (meta ? ` <span class="ometa">${meta}</span>` : '');
    ordersBox.appendChild(d);
  });
  const nameOf = {};
  T.horses.forEach(h => { nameOf[h.no] = h.name; });

  // ---- 再生ロジック（試走版プレイヤーと同じ） ----
  let NF = 0, TIMES = [], STEP_T = 0.1, T_END = 0, T_PLAY_END = 0;
  function loadTraj(traj) {
    T = traj;
    NF = T.frames.length;
    TIMES = T.times.slice();
    for (let i = 1; i < TIMES.length; i++) TIMES[i] = Math.max(TIMES[i], TIMES[i - 1]);
    STEP_T = TIMES.length > 1 ? TIMES[TIMES.length - 1] - TIMES[TIMES.length - 2] : 0.1;
    T_END = timeAtFrame(T.win_frame);
    T_PLAY_END = T_END;
    document.getElementById('sim-finish-note').textContent =
      'この試行の着順（上位5頭）：' +
      T.finish_order.slice(0, 5).map(n => `${n} ${nameOf[n]}`).join(' → ');
  }
  function timeAtFrame(f) {
    if (f > TIMES.length - 1) return TIMES[TIMES.length - 1] + (f - (TIMES.length - 1)) * STEP_T;
    const i = Math.max(0, Math.min(Math.floor(f), TIMES.length - 2)), k = f - i;
    return TIMES[i] + (TIMES[i + 1] - TIMES[i]) * k;
  }
  function frameAtTime(t) {
    if (t > TIMES[TIMES.length - 1]) return (TIMES.length - 1) + (t - TIMES[TIMES.length - 1]) / STEP_T;
    let lo = 0, hi = TIMES.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (TIMES[mid] < t) lo = mid + 1; else hi = mid; }
    const i = Math.max(1, lo), t1 = TIMES[i - 1], t2 = TIMES[i];
    return (i - 1) + (t - t1) / Math.max(t2 - t1, 0.001);
  }
  const DUR = Math.min(40, Math.max(10, dist * 22 / 2400));
  let raceT = 0, ft = 0, playing = false, speed = 1, lastTs = null;
  let lap1000 = null, lapL3 = null;
  loadTraj(SIM.trajectory);
  // 勝ち馬シナリオの切り替え
  {
    const box = document.getElementById('sim-scenarios');
    const scn = (SIM.trajectory && SIM.trajectory.scenarios) || {};
    const keys = Object.keys(scn);
    if (box && keys.length) {
      const lab = document.createElement('span');
      lab.textContent = '勝ち馬シナリオ：';
      lab.style.cssText = 'font-size:13px;color:#9fb0c0;margin-right:6px;';
      box.appendChild(lab);
      const mk = (label, traj) => {
        const b = document.createElement('button');
        b.className = 'sim-scbtn' + (traj === SIM.trajectory ? ' on' : '');
        b.textContent = label;
        b.addEventListener('click', () => {
          box.querySelectorAll('.sim-scbtn').forEach(x => x.classList.remove('on'));
          b.classList.add('on');
          loadTraj(traj);
          raceT = 0; ft = 0; lap1000 = null; lapL3 = null;
          playing = false;
          document.getElementById('sim-play').textContent = '▶ 再生';
          render(0);
        });
        box.appendChild(b);
      };
      mk('代表試行', SIM.trajectory);
      keys.forEach(k => mk(`${k} ${nameOf[k]} が勝つ展開`, Object.assign(
        {horses: SIM.trajectory.horses, distance: SIM.trajectory.distance,
         surface: SIM.trajectory.surface, venue: SIM.trajectory.venue,
         direction: SIM.trajectory.direction, lap_m: SIM.trajectory.lap_m,
         final_straight_m: SIM.trajectory.final_straight_m}, scn[k])));
    }
  }
  function frameAt(f) {
    if (f > NF - 1) {
      // ゴール後の余韻：最終フレームの速度から指数減衰で流す（きゅっと止めない）
      const ex = f - (NF - 1), i0 = Math.max(0, NF - 6);
      return T.horses.map((h, hi) => {
        const last = T.frames[NF - 1][hi], prev = T.frames[i0][hi];
        const v = (last[0] - prev[0]) / Math.max(NF - 1 - i0, 1);
        const extra = v * 2.4 * (1 - Math.exp(-ex / 2.4));
        return {no: h.no, name: h.name, dist: last[0] + extra, lat: last[1]};
      });
    }
    const i = Math.max(0, Math.min(Math.floor(f), NF - 2)), k = f - i;
    return T.horses.map((h, hi) => {
      const a = T.frames[i][hi], b = T.frames[i + 1][hi];
      return {no: h.no, name: h.name,
              dist: a[0] + (b[0] - a[0]) * k, lat: a[1] + (b[1] - a[1]) * k};
    });
  }
  function render(f) {
    const fe = Math.min(f, T.win_frame);
    const st = frameAt(fe);
    let sorted;
    if (f >= T.win_frame - 0.6) {
      // ゴール後は確定着順で固定する（全頭ゴール位置に張り付くと距離順が崩れるため）
      const pos = {};
      T.finish_order.forEach((no, i) => pos[no] = i);
      sorted = [...st].sort((a, b) => pos[a.no] - pos[b.no]);
    } else {
      sorted = [...st].sort((x, y) => y.dist - x.dist);
    }
    const lead = sorted[0];
    // ズーム連動：縦のレーン間隔も表示幅に連動させる（150m時は従来通り5.2px/m）。
    // 上限9px/mで画面内に収める。足元が地面ライン（y≈357）に来るよう馬の大きさ分だけ持ち上げる。
    const latPx = Math.min(7.4 * PXM / (850 / 150), 8.2);
    const sideY = (lat, sc) => 252 + lat * latPx - (34 * sc - 24);
    st.forEach(s => {
      const sp = screenPt(pStart + s.dist, s.lat);
      els[s.no].c.setAttribute('cx', sp.x); els[s.no].c.setAttribute('cy', sp.y);
      els[s.no].t.setAttribute('x', sp.x); els[s.no].t.setAttribute('y', sp.y);
    });
    const remainM = Math.max(0, Math.round(dist - lead.dist));
    document.getElementById('sim-remain').textContent = remainM;
    {
      const arcM2 = Math.PI * rM;
      const q = (((pStart + lead.dist) % lapM) + lapM) % lapM;
      document.getElementById('sim-phase').textContent =
        q < strM ? '最後の直線'
        : q < strM + arcM2 ? '1・2コーナー'
        : q < 2 * strM + arcM2 ? '向正面'
        : '3・4コーナー';
    }
    document.getElementById('sim-leader').textContent = lead.no + ' ' + lead.name;
    // レースビュー描画（区間ごとの進行方向で投影。コーナーは回り方向に曲がる）
    {
      if (gWorld.parentNode) { gWorld.remove(); gGrid.remove(); }
      const latPx = Math.min(7.4 * PXM / (850 / 150), 8.2);
      const curvePxM = Math.min(PXM * 0.22, 1.7);  // 縦方向の圧縮（投影の奥行き）
      const camD = lead.dist - viewW * 0.30;
      const stepM = 4, leaderU = viewW * 0.30;
      const leadHead = headingAt(pStart + lead.dist);
      // バナー・注記・内/外ラベルを区間に合わせて更新
      {
        const arrow = leadHead.hx > 0.35 ? '➡' : leadHead.hx < -0.35 ? '⬅'
          : (flip ? '右カーブ ↻' : '左カーブ ↺');
        bannerTx.textContent = (flip ? '右回り' : '左回り') + '・' + leadHead.seg + ' ' + arrow;
        const bx = 318;
        bannerArrow.setAttribute('points', leadHead.hx >= 0
          ? `${bx},20 ${bx},34 ${bx+16},34 ${bx+16},41 ${bx+32},27 ${bx+16},13 ${bx+16},20`
          : `${bx+32},20 ${bx+32},34 ${bx+16},34 ${bx+16},41 ${bx},27 ${bx+16},13 ${bx+16},20`);
        const note = document.getElementById('sim-side-note');
        if (note) note.textContent = '表示幅（先頭を追跡）。' +
          (leadHead.hx > 0.35 ? '右が前' : leadHead.hx < -0.35 ? '左が前'
            : (flip ? '右に曲がっています' : '左に曲がっています')) +
          '、内・外はコースの向きに合わせて表示';
        const nLead = insideNormal(leadHead.hx, leadHead.hy);
        labIn.setAttribute('y', nLead.y <= 0 ? 208 : 330);
        labOut.setAttribute('y', nLead.y <= 0 ? 330 : 208);
      }
      const nBack = Math.ceil((leaderU + viewW * 0.78) / stepM);
      const nFwd = Math.ceil((viewW * 0.36) / stepM);
      const N = nBack + nFwd + 1, iL = nBack;
      const px = new Array(N), py = new Array(N), phx = new Array(N), phy = new Array(N);
      const qAt = i => pStart + camD + leaderU + (i - iL) * stepM;
      for (let i = 0; i < N; i++) { const h = headingAt(qAt(i)); phx[i] = h.hx; phy[i] = h.hy; }
      px[iL] = 450 + leadHead.hx * 160; py[iL] = 258;
      for (let i = iL + 1; i < N; i++) {
        const h = headingAt(qAt(i) - stepM / 2);
        px[i] = px[i - 1] + stepM * PXM * h.hx;
        py[i] = py[i - 1] + stepM * curvePxM * h.hy;
      }
      for (let i = iL - 1; i >= 0; i--) {
        const h = headingAt(qAt(i) + stepM / 2);
        px[i] = px[i + 1] - stepM * PXM * h.hx;
        py[i] = py[i + 1] - stepM * curvePxM * h.hy;
      }
      const ptU = u => {
        const fi = (u - leaderU) / stepM + iL;
        const i0 = Math.max(0, Math.min(N - 2, Math.floor(fi))), fr = Math.max(0, Math.min(1, fi - i0));
        return {x: px[i0] + (px[i0 + 1] - px[i0]) * fr,
                y: py[i0] + (py[i0 + 1] - py[i0]) * fr,
                hx: phx[i0] + (phx[i0 + 1] - phx[i0]) * fr,
                hy: phy[i0] + (phy[i0 + 1] - phy[i0]) * fr};
      };
      while (gBend.firstChild) gBend.removeChild(gBend.firstChild);
      const line = (pts, attrs) => el('polyline', Object.assign({points: pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' '), fill: 'none', 'stroke-linecap': 'round'}, attrs), gBend);
      const bandC = [], grassC = [], fenceC = [];
      for (let i = 0; i < N; i++) {
        const n = insideNormal(phx[i], phy[i]);
        bandC.push([px[i] + n.x * 34, py[i] + n.y * 34]);
        grassC.push([px[i] + n.x * 118, py[i] + n.y * 118]);
        fenceC.push([px[i] + n.x * 88, py[i] + n.y * 88]);
      }
      line(grassC, {stroke: '#5d9450', 'stroke-width': 52});
      line(bandC, {stroke: T.surface === 'ダート' ? '#c8a06a' : '#79b264', 'stroke-width': 128});
      line(fenceC, {stroke: '#eef3f7', 'stroke-width': 3});
      // レーン線（内〜外の隊列の列が分かるよう路面に薄く引く）
      [-8, -4, 0, 4, 8].forEach(lo => {
        const pts = [];
        for (let i = 0; i < N; i++) { const n = insideNormal(phx[i], phy[i]); pts.push([px[i] - n.x * lo * latPx, py[i] - n.y * lo * latPx]); }
        line(pts, {stroke: '#ffffff', 'stroke-width': 1.2, 'stroke-dasharray': '7 7', opacity: 0.28});
      });
      // 木（内側の遠景）
      [-52, -16, 22].forEach((uu, ti) => {
        if (uu < -viewW * 0.78 || uu > viewW * 0.34) return;
        const pt = ptU(uu), n = insideNormal(pt.hx, pt.hy);
        const tx = pt.x + n.x * 168, ty = pt.y + n.y * 168;
        if (tx < -30 || tx > 930 || ty < 40) return;
        el('rect', {x: tx - 2, y: ty - 6, width: 4, height: 16, fill: '#5a4632'}, gBend);
        el('circle', {cx: tx, cy: ty - 16, r: 15 + ti * 3, fill: '#3e6b34'}, gBend);
      });
      // 先頭からの距離グリッド
      const gStep = viewW >= 120 ? 20 : 10;
      for (let m = gStep; m < viewW; m += gStep) {
        const pt = ptU(leaderU - m), n = insideNormal(pt.hx, pt.hy);
        if (pt.x < 6 || pt.x > 894) continue;
        el('line', {x1: pt.x + n.x * 88, y1: pt.y + n.y * 88, x2: pt.x - n.x * 26, y2: pt.y - n.y * 26,
          stroke: '#e8edf2', 'stroke-width': 1, 'stroke-dasharray': '3 5', opacity: 0.35}, gBend);
        const tx2 = el('text', {x: pt.x, y: pt.y + 56, 'text-anchor': 'middle', fill: '#c8d4de', 'font-size': 12}, gBend);
        tx2.textContent = '-' + m + 'm';
      }
      // ゴール板
      if (dist - camD > 0 && dist - camD < viewW * 1.05) {
        const pt = ptU(dist - camD), n = insideNormal(pt.hx, pt.hy);
        el('line', {x1: pt.x + n.x * 96, y1: pt.y + n.y * 96, x2: pt.x - n.x * 28, y2: pt.y - n.y * 28,
          stroke: '#2b5fc7', 'stroke-width': 5}, gBend);
        const gt = el('text', {x: pt.x + n.x * 108, y: pt.y + n.y * 108, 'text-anchor': 'middle', fill: '#fff', 'font-size': 13, 'font-weight': 'bold'}, gBend);
        gt.textContent = 'ゴール';
      }
      // 馬の位置を先に計算し、画面の奥（上）から手前（下）へ描く
      const placed = [];
      st.forEach(s2 => {
        const u = s2.dist - camD;
        if (u < -viewW * 0.80 || u > viewW * 0.38) { sels[s2.no].g.style.display = 'none'; return; }
        const pt = ptU(u);
        const sc = PXM * 0.102 + (s2.lat + 9) * 0.006;
        const nn = insideNormal(pt.hx, pt.hy);
        placed.push({s2, pt, sc,
          hxPos: pt.x - nn.x * s2.lat * latPx,
          sy: pt.y - nn.y * s2.lat * latPx - (34 * sc - 24)});
      });
      placed.sort((a, b) => a.sy - b.sy);
      placed.forEach(({s2, pt, sc, hxPos, sy}) => {
        const se = sels[s2.no];
        se.g.style.display = '';
        gSideHorses.appendChild(se.g);
        const phase = s2.dist / 4.6 * Math.PI * 2 + se.phaseOff;
        const still = s2.dist >= dist - 0.01 && fe >= NF - 1;
        const bob = still ? 0 : Math.sin(phase) * 1.6;
        // 向き: その馬がいる区間の進行方向。コーナー中央では体が縮んで見える
        const sx = (pt.hx >= 0 ? 1 : -1) * Math.max(Math.abs(pt.hx), 0.38);
        let pitch = Math.atan2(curvePxM * pt.hy, PXM * Math.max(Math.abs(pt.hx), 0.25)) * 180 / Math.PI;
        pitch = Math.max(-28, Math.min(28, pitch)) + (still ? 0 : Math.sin(phase) * 2.2);
        se.g.setAttribute('transform', `translate(${hxPos} ${sy + bob}) scale(${sc * sx} ${sc}) rotate(${pitch})`);
        se.num.setAttribute('transform', sx < 0 ? 'translate(5 0) scale(-1 1)' : '');
        se.bnum.setAttribute('transform', sx < 0 ? 'translate(-4 0) scale(-1 1)' : '');
        const sw = still ? 0 : Math.sin(phase) * 26, sw2 = still ? 0 : Math.sin(phase + Math.PI) * 26;
        se.legF.el.setAttribute('transform', `translate(${se.legF.x} ${se.legF.y}) rotate(${sw})`);
        se.legB.el.setAttribute('transform', `translate(${se.legB.x} ${se.legB.y}) rotate(${sw2})`);
        se.legF2.el.setAttribute('transform', `translate(${se.legF2.x} ${se.legF2.y}) rotate(${sw2 * 0.85})`);
        se.legB2.el.setAttribute('transform', `translate(${se.legB2.x} ${se.legB2.y}) rotate(${sw * 0.85})`);
        se.tail.el.setAttribute('transform', `translate(-24 -6) rotate(${still ? 0 : Math.sin(phase * 0.5) * 7})`);
      });
      const leadSc = PXM * 0.102 + (lead.lat + 9) * 0.006;
      const lpt = ptU(leaderU);
      const ln = insideNormal(lpt.hx, lpt.hy);
      const lx = lpt.x - ln.x * lead.lat * latPx, ly = lpt.y - ln.y * lead.lat * latPx - (34 * leadSc - 24);
      tagTx.textContent = lead.name;
      const tw = lead.name.length * 18 + 22;
      tagRect.setAttribute('x', Math.max(4, Math.min(896 - tw, lx - tw / 2))); tagRect.setAttribute('y', ly - 52 * leadSc - 30);
      tagRect.setAttribute('width', tw); tagRect.setAttribute('height', 27);
      tagTx.setAttribute('x', Math.max(4 + tw / 2, Math.min(896 - tw / 2, lx))); tagTx.setAttribute('y', ly - 52 * leadSc - 10);
      if (sideElevDot) {
        const ex = (mirrorSide ? 650 : 16) + Math.min(lead.dist, dist) / dist * 234;
        const _hs = T.elev_profile.map(p => p[1]);
        const _minH = Math.min(..._hs), _spanH = Math.max(Math.max(..._hs) - _minH, 0.5);
        const ey = 342 - (elevAt(Math.min(lead.dist, dist)) - _minH) / _spanH * 30;
        sideElevDot.setAttribute('cx', ex); sideElevDot.setAttribute('cy', Math.max(316, ey));
        const grad = (elevAt(Math.min(lead.dist + 25, dist)) - elevAt(Math.max(lead.dist - 25, 0))) / 50 * 100;
        sideSlopeTx.textContent = Math.abs(grad) < 0.15 ? '平坦' :
          (grad > 0 ? '上り ' + grad.toFixed(1) + '%' : '下り ' + Math.abs(grad).toFixed(1) + '%');
      }
    }
    sorted.forEach((s, i) => {
      const elm = document.getElementById('sim-ord' + s.no);
      elm.querySelector('.rk').textContent = (i + 1);
      elm.style.background = i === 0 ? '#2a3644' : 'transparent';
      ordersBox.appendChild(elm);
    });
    const rt = timeAtFrame(f);
    const mm = Math.floor(rt / 60), ssv = (rt % 60).toFixed(1);
    document.getElementById('sim-clock').textContent =
      mm + ':' + (+ssv < 10 ? '0' : '') + ssv;
    if (dist > 1000 && lap1000 === null && lead.dist >= 1000) lap1000 = rt;
    if (lapL3 === null && lead.dist >= dist - 600) lapL3 = rt;
    document.getElementById('sim-lapmsg').textContent =
      lapL3 !== null ? `最後の3F開始（${dist - 600}m通過 ${lapL3.toFixed(1)}秒）`
      : (lap1000 !== null ? `1000m通過 ${lap1000.toFixed(1)}秒` : '');
    const res = document.getElementById('sim-result');
    const wno = T.finish_order[0];
    if (f >= T.win_frame - 0.6) {
      T.horses.forEach(h => {
        const win = h.no === wno;
        els[h.no].c.setAttribute('r', win ? 20 : 13.5);
        els[h.no].c.style.opacity = win ? 1 : 0.45;
        els[h.no].t.style.opacity = win ? 1 : 0.45;
      });
      const top3 = T.finish_order.slice(0, 3)
        .map((no, i) => (i + 1) + '着 ' + no + ' ' + nameOf[no]).join('／');
      const l3 = T.last3f[wno];
      const fmtT = t => t == null ? '-' : Math.floor(t / 60) + ':' + (t % 60).toFixed(1).padStart(4, '0');
      const rt2 = T.race_times || {};
      res.innerHTML = '🏆 1着 ' + wno + ' ' + nameOf[wno] +
        (l3 ? `（上がり3F 約${l3}秒）` : '') +
        `<br><span style="font-size:14px;font-weight:normal;">${top3}</span>` +
        (rt2.total ? `<br><span style="font-size:13.5px;font-weight:normal;">勝ち時計 ${fmtT(rt2.total)} ／ 1000m通過 ${fmtT(rt2.pass1000)} ／ 勝ち馬の上がり3F ${rt2.winner_last3f != null ? rt2.winner_last3f.toFixed(1) + '秒' : '-'}</span>` : '');
      res.style.display = 'block';
      els[wno].c.setAttribute('stroke', '#d4af37');
      els[wno].c.setAttribute('stroke-width', '3.5');
    } else {
      res.style.display = 'none';
      els[wno].c.setAttribute('stroke', '#0c0f12');
      els[wno].c.setAttribute('stroke-width', '1.5');
      T.horses.forEach(h => {
        els[h.no].c.setAttribute('r', 13.5);
        els[h.no].c.style.opacity = 1; els[h.no].t.style.opacity = 1;
      });
    }
  }
  function tick(ts) {
    if (!playing) return;
    if (lastTs == null) lastTs = ts;
    const leadNow = Math.max(...frameAt(ft).map(s2 => s2.dist));
    const remainNow = dist - leadNow;
    // ゴール前120mから徐々に落とす（スローの入り方を滑らかに）
    const slow = remainNow > 120 ? 1.0 : 0.45 + 0.55 * Math.max(remainNow, 0) / 120;
    raceT += (ts - lastTs) / 1000 * (T_END / DUR) * speed * slow;
    lastTs = ts;
    if (raceT >= T_PLAY_END) {
      raceT = T_PLAY_END; playing = false;
      document.getElementById('sim-play').textContent = '▶ 再生';
    }
    ft = Math.min(frameAtTime(raceT), T.win_frame);
    render(ft);
    document.getElementById('sim-scrub').value = Math.round(raceT / T_PLAY_END * 1000);
    if (playing) requestAnimationFrame(tick);
  }
  const pb = document.getElementById('sim-play');
  pb.addEventListener('click', () => {
    if (raceT >= T_PLAY_END) { raceT = 0; lap1000 = null; lapL3 = null; }
    playing = !playing; lastTs = null;
    pb.textContent = playing ? '⏸ 一時停止' : '▶ 再生';
    if (playing) requestAnimationFrame(tick);
  });
  document.getElementById('sim-spd').addEventListener('click', (e) => {
    speed = speed >= 4 ? 1 : speed * 2;
    e.target.textContent = '速度 ×' + speed;
  });
  document.getElementById('sim-rst').addEventListener('click', () => {
    raceT = 0; ft = 0; lap1000 = null; lapL3 = null;
    render(0); document.getElementById('sim-scrub').value = 0;
  });
  document.getElementById('sim-scrub').addEventListener('input', (e) => {
    playing = false; pb.textContent = '▶ 再生';
    lap1000 = null; lapL3 = null;
    raceT = e.target.value / 1000 * T_PLAY_END;
    ft = Math.min(frameAtTime(raceT), T.win_frame); render(ft);
  });
  document.querySelectorAll('.sim-sbtn').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.sim-sbtn').forEach(x => x.classList.remove('on'));
    b.classList.add('on'); viewW = +b.dataset.w; PXM = 850 / viewW;
    buildWorld(); drawSideGrid(); render(ft);
  }));
  render(0);
})();
