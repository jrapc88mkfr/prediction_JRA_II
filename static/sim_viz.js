// シミュレーション版 可視化プレイヤー（並行記録・代表試行のアニメーション再生）
// window.SIM_DATA（simulation.py が生成し、race.html に埋め込まれる）から描画する。
// コースは course_geometry.json の 1周距離・最終直線・回り方向から組み立てる。
(function () {
  const SIM = window.SIM_DATA;
  if (!SIM || !SIM.trajectory) return;
  const T = SIM.trajectory;
  const WAKU_COLORS = {1: "#f5f5f5", 2: "#222222", 3: "#e03a3a", 4: "#2b5fc7",
                       5: "#f2c41c", 6: "#2e9e4f", 7: "#f07d1c", 8: "#ef7fa8"};
  const WAKU_TEXT = {1: "#222", 2: "#fff", 3: "#fff", 4: "#fff",
                     5: "#222", 6: "#fff", 7: "#fff", 8: "#222"};
  const NS = 'http://www.w3.org/2000/svg';
  const lapM = T.lap_m, strM = T.final_straight_m, dist = T.distance;
  const direction = T.direction || 'left';
  const flip = direction === 'right';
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
      [strM / 2, '最後の直線']];
    items.forEach(([p, label]) => {
      const pt = ptAt(p);
      let x = flip ? W - pt.x : pt.x, y = pt.y;
      const ox = x - cx, oy = y - cy, m = Math.hypot(ox, oy) || 1;
      const t = el('text', {x: Math.max(46, Math.min(854, x - ox / m * 36)), y: y - oy / m * 36 + 4, 'text-anchor': 'middle',
        fill: '#9fb0c0', 'font-size': 12.5}, svg);
      t.textContent = label;
    });
    // 進行方向の矢印（2か所）
    [[strM * 0.55], [strM + arcM + backM * 0.5]].forEach(([p]) => {
      const a = ptAt(p), b = ptAt(p + 2);
      let dx = b.x - a.x, dy = b.y - a.y; const m = Math.hypot(dx, dy) || 1; dx /= m; dy /= m;
      if (flip) dx = -dx;
      const x = flip ? W - a.x : a.x, y = a.y;
      const px = -dy, py = dx;
      const poly = el('polygon', {fill: '#e8edf2', opacity: 0.8,
        points: `${x + dx * 10},${y + dy * 10} ${x - dx * 7 + px * 5},${y - dy * 7 + py * 5} ${x - dx * 7 - px * 5},${y - dy * 7 - py * 5}`}, svg);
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
  label(strM / 2, 'ホームストレッチ（' + strM + 'm）', 42);
  label(strM + Math.PI * rM + strM / 2, '向正面', -30);
  const ctr = el('text', {x: cx, y: cy - 14, fill: '#9fb0c0', 'font-size': 13,
    'text-anchor': 'middle'}, svg);
  ctr.textContent = `${T.venue || ''} ${T.surface || ''}（1周 ${lapM}m・${flip ? '右回り' : '左回り'}）`;
  const dirT = el('text', {x: cx, y: cy + 26, fill: '#e8edf2', 'font-size': 12,
    'text-anchor': 'middle'}, svg);
  dirT.textContent = flip ? '◀ 進行方向' : '進行方向 ▶';
  const l3t = el('text', {x: cx, y: yBot + 62, fill: '#f07d1c', 'font-size': 12,
    'text-anchor': 'middle'}, svg);
  l3t.textContent = '最後の3F（残り600m〜）';
  // 進行方向の矢印（反転グループ内）
  const ag = el('g', {}, gFlip);
  [0.08, 0.33, 0.58, 0.83].forEach(fr => {
    const pt = lapPath.getPointAtLength(fr * Lpx);
    const pt2 = lapPath.getPointAtLength(fr * Lpx + 3);
    const ang = Math.atan2(pt2.y - pt.y, pt2.x - pt.x) * 180 / Math.PI;
    el('polygon', {points: '-7,-6 10,0 -7,6', fill: '#e8edf2', opacity: 0.85,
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
  const gSideHorses = el('g', {}, sideSvg);
  const labIn = el('text', {x: 10, y: 208, fill: '#e8edf2', 'font-size': 13, opacity: 0.85}, sideSvg);
  labIn.textContent = '内';
  const labOut = el('text', {x: 10, y: 330, fill: '#e8edf2', 'font-size': 13, opacity: 0.85}, sideSvg);
  labOut.textContent = '外';
  function buildSideHorse(h, hi) {
    const color = WAKU_COLORS[h.waku];
    const coat = COATS[hi % COATS.length];
    const g = el('g', {}, gSideHorses);
    const legB2 = el('path', {d: 'M -13 6 L -19 20 L -13 33', fill: 'none', stroke: '#3a2716', 'stroke-width': 3.4, 'stroke-linecap': 'round'}, g);
    const legF2 = el('path', {d: 'M 13 6 L 19 20 L 13 33', fill: 'none', stroke: '#3a2716', 'stroke-width': 3.4, 'stroke-linecap': 'round'}, g);
    const tail = el('path', {d: 'M -24 -6 q -10 4 -8 18', fill: 'none', stroke: '#2c1c0e', 'stroke-width': 4, 'stroke-linecap': 'round'}, g);
    const legB = el('path', {d: 'M -14 6 L -21 20 L -15 34', fill: 'none', stroke: coat, 'stroke-width': 4.2, 'stroke-linecap': 'round'}, g);
    const legF = el('path', {d: 'M 14 6 L 21 20 L 15 34', fill: 'none', stroke: coat, 'stroke-width': 4.2, 'stroke-linecap': 'round'}, g);
    el('ellipse', {cx: 0, cy: 0, rx: 24, ry: 10.5, fill: coat}, g);
    el('ellipse', {cx: -14, cy: -1, rx: 11, ry: 9.5, fill: coat}, g);
    el('polygon', {points: '12,-6 26,-20 31,-14 20,2', fill: coat}, g);
    el('polygon', {points: '24,-22 36,-19 34,-11 25,-13', fill: coat}, g);
    el('polygon', {points: '25,-22 27,-27 30,-21', fill: coat}, g);
    el('path', {d: 'M 14 -8 L 25 -20', stroke: '#2c1c0e', 'stroke-width': 3.6, 'stroke-linecap': 'round'}, g);
    el('circle', {cx: 31, cy: -16, r: 1.6, fill: '#14100b'}, g);
    el('path', {d: 'M 27 -12 L 35 -13', stroke: '#8a8f96', 'stroke-width': 1.6}, g);
    // ゼッケン（大きめ・騎手の手より下に番号）
    el('rect', {x: -13, y: -13, width: 25, height: 19, fill: '#f7f7f7', stroke: '#0c0f12', 'stroke-width': 1.1}, g);
    const nt = el('text', {x: -0.5, y: 2.5, 'text-anchor': 'middle', 'font-size': 15.5, 'font-weight': 'bold', fill: '#16181c'}, g);
    nt.textContent = h.no;
    // 騎手（前傾・勝負服は枠色）
    el('path', {d: 'M -6 -12 L 2 -24 L 13 -21', fill: 'none', stroke: color, 'stroke-width': 6, 'stroke-linecap': 'round'}, g);
    el('path', {d: 'M 9 -22 L 24 -14', fill: 'none', stroke: color, 'stroke-width': 3.6, 'stroke-linecap': 'round'}, g);
    el('path', {d: 'M -4 -13 L -8 0 L -2 8', fill: 'none', stroke: '#e8e4da', 'stroke-width': 3.8, 'stroke-linecap': 'round'}, g);
    el('circle', {cx: 5, cy: -28, r: 4.6, fill: color, stroke: '#0c0f12', 'stroke-width': 0.8}, g);
    el('path', {d: 'M 1 -29 L 10 -30', stroke: '#0c0f12', 'stroke-width': 1.6}, g);
    return {g, legF, legB, legF2, legB2, tail, phaseOff: hi * 0.9};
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
    el('rect', {x: 8, y: 292, width: 250, height: 60, rx: 6, fill: '#0d141b', opacity: 0.85}, eg);
    const maxH = Math.max(...T.elev_profile.map(p => p[1]), 0.5);
    const pts = T.elev_profile.map(p =>
      (16 + p[0] / dist * 234).toFixed(1) + ',' + (342 - p[1] / maxH * 30).toFixed(1)).join(' ');
    el('polyline', {points: pts, fill: 'none', stroke: '#7fc97f', 'stroke-width': 1.8}, eg);
    sideElevDot = el('circle', {r: 3.4, fill: '#ffd94d', stroke: '#0c0f12', 'stroke-width': 0.8}, eg);
    const et = el('text', {x: 16, y: 310, fill: '#cfe3cf', 'font-size': 13}, eg);
    et.textContent = '高低差 ' + (T.elev_diff_m || 0) + 'm';
    sideSlopeTx = el('text', {x: 108, y: 310, fill: '#ffd94d', 'font-size': 13}, eg);
  }
  // ---- チェイスビュー（先頭後方からの疑似3D） ----
  const chaseSvg = document.getElementById('sim-chase');
  function buildChaseHorse(h, hi) {
    const g = el('g', {}, chaseSvg);
    const coat = COATS[hi % COATS.length], silk = WAKU_COLORS[h.waku] || '#888';
    const legL = el('line', {x1: -7, y1: 16, x2: -10, y2: 30, stroke: coat, 'stroke-width': 4.4, 'stroke-linecap': 'round'}, g);
    const legR = el('line', {x1: 7, y1: 16, x2: 10, y2: 30, stroke: coat, 'stroke-width': 4.4, 'stroke-linecap': 'round'}, g);
    el('path', {d: 'M0 2 q3 10 1 20 q-1 6 -4 8 M0 2 q-3 10 -1 20 q1 6 4 8', stroke: '#2e2119', 'stroke-width': 3.4, fill: 'none', 'stroke-linecap': 'round'}, g);
    el('ellipse', {cx: 0, cy: 4, rx: 13.5, ry: 15, fill: coat}, g);
    el('ellipse', {cx: -13, cy: -4, rx: 3.4, ry: 6.5, fill: coat, transform: 'rotate(24 -13 -4)'}, g);
    el('ellipse', {cx: 13, cy: -4, rx: 3.4, ry: 6.5, fill: coat, transform: 'rotate(-24 13 -4)'}, g);
    el('rect', {x: -11, y: 2, width: 22, height: 13, rx: 2, fill: '#f4f6f8', stroke: '#9aa4ad', 'stroke-width': 0.7}, g);
    const num = el('text', {x: 0, y: 13.5, 'text-anchor': 'middle', 'font-size': 11.5, 'font-weight': 'bold', fill: '#222'}, g);
    num.textContent = h.no;
    el('path', {d: 'M-8 -6 q8 -9 16 0 l2 12 q-10 5 -20 0 z', fill: silk}, g);
    el('circle', {cx: 0, cy: -13, r: 5.6, fill: '#e8b48c'}, g);
    el('path', {d: 'M-5.8 -14.5 a6 6 0 0 1 11.6 0 z', fill: silk}, g);
    return {g, legL, legR, phaseOff: hi * 0.8};
  }
  const cels = {};
  if (chaseSvg) {
    el('rect', {x: 0, y: 0, width: 900, height: 150, fill: '#8fc3e8'}, chaseSvg);
    el('rect', {x: 0, y: 148, width: 900, height: 212, fill: T.surface === 'ダート' ? '#7d9b52' : '#69a854'}, chaseSvg);
  }
  const gRoad = chaseSvg ? el('g', {}, chaseSvg) : null;
  const gChaseHorses = chaseSvg ? el('g', {}, chaseSvg) : null;
  if (chaseSvg) T.horses.forEach((h, hi) => { const ce = buildChaseHorse(h, hi); gChaseHorses.appendChild(ce.g); cels[h.no] = ce; });
  let chaseElevDot = null, chaseSlopeTx = null;
  if (chaseSvg && T.elev_profile && T.elev_profile.length > 1) {
    const eg = el('g', {}, chaseSvg);
    el('rect', {x: 10, y: 262, width: 250, height: 56, rx: 6, fill: '#0c0f12', opacity: 0.62}, eg);
    const prof = T.elev_profile, maxH = Math.max(...prof.map(p => p[1]));
    const pts = prof.map(p => (16 + p[0] / dist * 234).toFixed(1) + ',' + (306 - p[1] / maxH * 26).toFixed(1)).join(' ');
    el('polyline', {points: pts, fill: 'none', stroke: '#7fc97f', 'stroke-width': 1.8}, eg);
    chaseElevDot = el('circle', {r: 3.4, fill: '#ffd94d', stroke: '#0c0f12', 'stroke-width': 0.8}, eg);
    const et = el('text', {x: 16, y: 296, fill: '#cfe3cf', 'font-size': 13}, eg);
    et.textContent = '高低差 ' + (T.elev_diff_m || 0) + 'm';
    chaseSlopeTx = el('text', {x: 108, y: 296, fill: '#ffd94d', 'font-size': 13}, eg);
  }
  const chaseTag = chaseSvg ? (() => {
    const r = el('rect', {rx: 7, fill: '#10151a', opacity: 0.88, height: 24}, chaseSvg);
    const t = el('text', {fill: '#fff', 'font-size': 14.5, 'text-anchor': 'middle', 'font-weight': 'bold'}, chaseSvg);
    return {r, t};
  })() : null;
  function kappaAt(q) {
    const arcM = Math.PI * rM;
    const inArc = (q >= strM && q <= strM + arcM) || (q >= 2 * strM + arcM);
    return inArc ? (flip ? 1 : -1) / rM : 0;
  }
  function centerOff(p, d) {
    let head = 0, lat = 0;
    const step = 10;
    for (let x = 0; x < d; x += step) {
      const k = kappaAt(((p + x) % lapM + lapM) % lapM);
      head += k * step; lat += Math.sin(head) * step;
    }
    return lat;
  }
  const persp = d => 1 / (1 + d / 55);
  const yGround = d => 150 + 202 * persp(d);

  // ---- 順位リスト ----
  const ordersBox = document.getElementById('sim-orders');
  ordersBox.style.gridTemplateRows = `repeat(${Math.ceil(T.horses.length / 2)}, auto)`;
  T.horses.forEach(h => {
    const d = document.createElement('div');
    d.className = 'ord'; d.id = 'sim-ord' + h.no;
    d.innerHTML = `<span class="rk"></span><span class="chip" style="background:${WAKU_COLORS[h.waku]};color:${WAKU_TEXT[h.waku]}">${h.no}</span> ${h.name}`;
    ordersBox.appendChild(d);
  });
  const nameOf = {};
  T.horses.forEach(h => { nameOf[h.no] = h.name; });
  document.getElementById('sim-finish-note').textContent =
    'この試行の着順（上位5頭）：' +
    T.finish_order.slice(0, 5).map(n => `${n} ${nameOf[n]}`).join(' → ');

  // ---- 再生ロジック（試走版プレイヤーと同じ） ----
  const NF = T.frames.length;
  const TIMES = T.times.slice();
  for (let i = 1; i < TIMES.length; i++) TIMES[i] = Math.max(TIMES[i], TIMES[i - 1]);
  const STEP_T = TIMES.length > 1 ? TIMES[TIMES.length - 1] - TIMES[TIMES.length - 2] : 0.1;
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
  const T_END = timeAtFrame(T.win_frame);
  const T_PLAY_END = T_END;  // 1着がゴールした時点で止める（最終順位の表示を乱さない）
  const DUR = Math.min(40, Math.max(10, dist * 22 / 2400));
  let raceT = 0, ft = 0, playing = false, speed = 1, lastTs = null;
  let lap1000 = null, lapL3 = null;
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
    const latPx = Math.min(5.2 * PXM / (850 / 150), 9);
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
    // レースビュー描画
    {
      const camX = Math.max(-140, Math.min(lead.dist * PXM - 610, dist * PXM - 260));
      gWorld.setAttribute('transform', `translate(${-camX} 0)`);
      const order = [...st].sort((a, b) => a.lat - b.lat);
      order.forEach(s2 => {
        const se = sels[s2.no];
        const sx = s2.dist * PXM - camX;
        const sc = PXM * 0.117 + (s2.lat + 12) * 0.004;
        const sy = sideY(s2.lat, sc);
        const phase = s2.dist / 4.6 * Math.PI * 2 + se.phaseOff;
        const still = s2.dist >= dist - 0.01 && fe >= NF - 1;
        const bob = still ? 0 : Math.sin(phase) * 1.6;
        const pitch = still ? 0 : Math.sin(phase) * 2.2;
        se.g.setAttribute('transform', `translate(${sx} ${sy + bob}) scale(${sc}) rotate(${pitch})`);
        const sw = still ? 0 : Math.sin(phase) * 26, sw2 = still ? 0 : Math.sin(phase + Math.PI) * 26;
        se.legF.setAttribute('transform', `rotate(${sw} 14 6)`);
        se.legB.setAttribute('transform', `rotate(${sw2} -14 6)`);
        se.legF2.setAttribute('transform', `rotate(${sw2 * 0.85} 13 6)`);
        se.legB2.setAttribute('transform', `rotate(${sw * 0.85} -13 6)`);
        se.tail.setAttribute('transform', `rotate(${still ? 0 : Math.sin(phase * 0.5) * 7} -24 -6)`);
        se.g.style.display = (sx > -220 && sx < 1120) ? '' : 'none';
      });
      const leadSc = PXM * 0.117 + (lead.lat + 12) * 0.004;
      const lx = lead.dist * PXM - camX, ly = sideY(lead.lat, leadSc);
      tagTx.textContent = lead.name;
      const tw = lead.name.length * 18 + 22;
      tagRect.setAttribute('x', lx - tw / 2); tagRect.setAttribute('y', ly - 128);
      tagRect.setAttribute('width', tw); tagRect.setAttribute('height', 27);
      tagTx.setAttribute('x', lx); tagTx.setAttribute('y', ly - 108);
      if (sideElevDot) {
        const ex = 16 + Math.min(lead.dist, dist) / dist * 234;
        const ey = 342 - elevAt(Math.min(lead.dist, dist)) / Math.max(T.elev_diff_m || 0, 0.5) * 30;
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
    // チェイスビュー描画
    if (chaseSvg) {
      while (gRoad.firstChild) gRoad.removeChild(gRoad.firstChild);
      const camPos = Math.max(lead.dist - 100, -8);
      const camP = pStart + camPos;
      const ptsL = [], ptsR = [], railIn = [], railOut = [];
      for (let d = 0; d <= 115; d += 9.2) {
        const off = centerOff(camP, d) * 16 * persp(d);
        const cxp = 450 + off, hw = 15 * 16 * persp(d), y = yGround(d);
        ptsL.push(`${cxp - hw},${y}`); ptsR.unshift(`${cxp + hw},${y}`);
        railIn.push(`${cxp + (flip ? hw : -hw)},${y}`); railOut.push(`${cxp + (flip ? -hw : hw)},${y}`);
      }
      el('polygon', {points: ptsL.concat(ptsR).join(' '),
        fill: T.surface === 'ダート' ? '#c8a06a' : '#79b264'}, gRoad);
      el('polyline', {points: railIn.join(' '), fill: 'none', stroke: '#eef3f7', 'stroke-width': 2.4}, gRoad);
      el('polyline', {points: railOut.join(' '), fill: 'none', stroke: '#d7dfe6', 'stroke-width': 1.6}, gRoad);
      const remainC = dist - camPos;
      if (remainC < 118) {
        const d = remainC, off = centerOff(camP, d) * 16 * persp(d);
        const gx = 450 + off, gy = yGround(d), gs = persp(d);
        el('rect', {x: gx - 4 * gs, y: gy - 120 * gs, width: 8 * gs, height: 120 * gs, fill: '#2b5fc7'}, gRoad);
        const gt = el('text', {x: gx, y: gy - 126 * gs, 'text-anchor': 'middle', fill: '#fff',
          'font-size': Math.max(9, 30 * gs), 'font-weight': 'bold'}, gRoad);
        gt.textContent = 'ゴール';
      }
      if (chaseElevDot) {
        const e0 = elevAt(lead.dist), e1 = elevAt(Math.min(dist, lead.dist + 50));
        const grad = (e1 - e0) / 50 * 100;
        const lx2 = 16 + lead.dist / dist * 234;
        chaseElevDot.setAttribute('cx', lx2);
        chaseElevDot.setAttribute('cy', 306 - e0 / Math.max(0.5, T.elev_diff_m || 1) * 26);
        chaseSlopeTx.textContent = Math.abs(grad) < 0.3 ? '平坦' : (grad > 0 ? '上り ' : '下り ') + Math.abs(grad).toFixed(1) + '%';
      }
      const sortedC = [...st].sort((a, b) => b.dist - a.dist);
      sortedC.forEach(s2 => {
        const ce = cels[s2.no];
        const d = s2.dist - camPos;
        if (d < 2 || d > 118) { ce.g.style.display = 'none'; return; }
        ce.g.style.display = '';
        const p = persp(d);
        const sx = 450 + (centerOff(camP, d) + s2.lat * 1.05) * 16 * p;
        const sy = yGround(d);
        const sc2 = 2.7 * p;
        const ph = ft * 9 + ce.phaseOff;
        const sw = Math.sin(ph) * 5;
        ce.legL.setAttribute('x2', -10 + sw); ce.legR.setAttribute('x2', 10 - sw);
        ce.g.setAttribute('transform', `translate(${sx} ${sy - 30 * sc2 - Math.abs(Math.sin(ph)) * 2}) scale(${sc2})`);
        if (s2.no === lead.no && chaseTag) {
          const tw = lead.name.length * 16 + 22;
          chaseTag.r.setAttribute('x', sx - tw / 2); chaseTag.r.setAttribute('y', sy - 92 * sc2 - 28);
          chaseTag.r.setAttribute('width', tw);
          chaseTag.t.setAttribute('x', sx); chaseTag.t.setAttribute('y', sy - 92 * sc2 - 10);
          chaseTag.t.textContent = lead.name;
        }
      });
    }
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
      res.innerHTML = '🏆 1着 ' + wno + ' ' + nameOf[wno] +
        (l3 ? `（上がり3F 約${l3}秒）` : '') +
        `<br><span style="font-size:14px;font-weight:normal;">${top3}</span>`;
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
