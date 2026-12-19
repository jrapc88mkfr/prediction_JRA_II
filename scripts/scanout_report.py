# スキャンアウト集計レポート (2026-12-12)
# DATA/packets のパケットだけから、成分ごとの効き方とパケット要素
# （休養間隔・追切）の成績を集計する読み取り専用スクリプト。
# 使い方: python scanout_report.py <リポジトリのクローン>
import json, glob, os, sys
from collections import defaultdict

BASE = sys.argv[1] if len(sys.argv) > 1 else '.'
packets = []
for pf in sorted(glob.glob(BASE + '/DATA/packets/*_packet.json')):
    packets.append(json.load(open(pf)))
print(f'パケット数: {len(packets)}')

# ---- 成分スキャンアウト集計 ----
comp_stats = defaultdict(lambda: {'n': 0, 'wr_sum': 0, 'wr_n': 0,
                                  'top1_win': 0, 'top1_place': 0,
                                  'cover': 0, 'cover_n': 0})
for p in packets:
    top3_nos = {t['no'] for t in p.get('result_top3') or []}
    top3_names = {t['name'] for t in p.get('result_top3') or []}
    for comp, c in (p.get('component_scanout') or {}).items():
        s = comp_stats[comp]
        s['n'] += 1
        if c.get('winner_rank'):
            s['wr_sum'] += c['winner_rank']; s['wr_n'] += 1
            if c['winner_rank'] == 1:
                s['top1_win'] += 1
        if c.get('top1_no') in top3_nos or c.get('top1_name') in top3_names:
            s['top1_place'] += 1
        if c.get('top4_cover_of_top3') is not None:
            s['cover'] += c['top4_cover_of_top3']; s['cover_n'] += 3

print('\n## 成分スキャンアウト（勝ち馬平均順位が小さいほど効いている）')
print(f"{'成分':<16} {'n':>3} {'勝ち馬平均順位':>8} {'1位の勝率':>9} {'1位の複勝率':>10} {'top4カバー':>10}")
rows = []
for comp, s in comp_stats.items():
    if not s['wr_n']:
        continue
    rows.append((s['wr_sum'] / s['wr_n'], comp, s))
for avg, comp, s in sorted(rows):
    print(f"{comp:<16} {s['n']:>3} {avg:>10.2f} "
          f"{s['top1_win']}/{s['n']} ({s['top1_win']/s['n']:.0%})".rjust(12) +
          f"{s['top1_place']}/{s['n']} ({s['top1_place']/s['n']:.0%})".rjust(13) +
          f"{s['cover']}/{s['cover_n']}".rjust(11))

# ---- 激走寄与の分離比較 ----
print('\n## 激走寄与の分離比較（補正後指数 vs 補正後指数（激走なし））')
for comp in ('補正後指数', '補正後指数（激走なし）'):
    s = comp_stats.get(comp)
    if s and s['wr_n']:
        print(f"  {comp}: n={s['n']} 勝ち馬平均順位{s['wr_sum']/s['wr_n']:.2f} "
              f"1位単勝{s['top1_win']}/{s['n']} 1位複勝{s['top1_place']}/{s['n']} "
              f"top4カバー{s['cover']}/{s['cover_n']}")
    else:
        print(f'  {comp}: パケットに成分がありません（make_packets.py の再実行が必要）')
rank_delta = {'激走ありで上昇': 0, '同じ': 0, '激走ありで下降': 0}
for p in packets:
    comps = p.get('component_scanout') or {}
    with_g = (comps.get('補正後指数') or {}).get('winner_rank')
    without_g = (comps.get('補正後指数（激走なし）') or {}).get('winner_rank')
    if with_g and without_g:
        if with_g < without_g:
            rank_delta['激走ありで上昇'] += 1
        elif with_g > without_g:
            rank_delta['激走ありで下降'] += 1
        else:
            rank_delta['同じ'] += 1
print('  勝ち馬順位の変化: ' + ' / '.join(f'{k}{v}件' for k, v in rank_delta.items()))

# ---- 休養間隔バケット ----
def bucket(days):
    if days is None: return None
    if days <= 60: return '〜60日'
    if days <= 90: return '61-90日'
    if days <= 120: return '91-120日'
    if days <= 180: return '121-180日'
    return '181日〜'

lay = defaultdict(lambda: [0, 0, 0])
grade = defaultdict(lambda: [0, 0, 0])
for p in packets:
    top3 = p.get('result_top3') or []
    if not top3:
        continue
    winner_no = top3[0]['no']
    top3_nos = {t['no'] for t in top3}
    for e in p.get('horse_elements') or []:
        b = bucket(e.get('layoff_days'))
        if b:
            lay[b][0] += 1
            if e['no'] == winner_no: lay[b][1] += 1
            if e['no'] in top3_nos: lay[b][2] += 1
        g = e.get('workout_grade')
        if g:
            grade[g][0] += 1
            if e['no'] == winner_no: grade[g][1] += 1
            if e['no'] in top3_nos: grade[g][2] += 1

print('\n## 休養間隔バケット別成績（全馬）')
for b in ['〜60日', '61-90日', '91-120日', '121-180日', '181日〜']:
    n, w, t = lay[b]
    if n:
        print(f'  {b}: n={n} 勝率{w/n:.1%} 複勝率{t/n:.1%}')

print('\n## 追切評価別成績（全馬）')
for g in ['S', 'A', 'B', 'C', 'D']:
    n, w, t = grade[g]
    if n:
        print(f'  {g}: n={n} 勝率{w/n:.1%} 複勝率{t/n:.1%}')

# ---- 想定馬場 vs 金曜馬場 ----
mismatch = []
checked = 0
for p in packets:
    a = p.get('prediction_assumptions') or {}
    assumed, friday = a.get('candidate_assumed_going'), a.get('friday_going')
    if assumed and friday:
        checked += 1
        if assumed != friday:
            mismatch.append((p.get('race_name'), p.get('date'),
                             a.get('surface'), assumed, friday,
                             a.get('weather_friday')))
print(f'\n## 候補版の想定馬場 vs 金曜馬場: 照合{checked}件中 不一致{len(mismatch)}件')
for m in mismatch:
    print(f'  {m[0]} {m[1]} {m[2]}: 想定「{m[3]}」 vs 金曜「{m[4]}」（天候: {m[5]}）')

# ---- ペース連動性（テスト項目6-8） ----
# sim側: DATA/races の simulation.pace_style_stats を横断集計。
# 実績側: パケットの lap_pace（netkeiba判定）と勝ち馬脚質（race JSON horse_data）。
import re as _re
print('\n## ペース連動性（項目6-8）: ペース別・脚質別 勝ち馬シェア')
STYLES = ('逃', '先', '差', '追')
sim_agg = {p: {'trials': 0, 'wins': defaultdict(float)} for p in 'HMS'}
sim_races = 0
for rf in sorted(glob.glob(BASE + '/DATA/races/*.json')):
    try:
        race = json.load(open(rf))
    except Exception:
        continue
    pss = (race.get('simulation') or {}).get('pace_style_stats')
    if not pss:
        continue
    sim_races += 1
    for p in 'HMS':
        e = pss.get(p) or {}
        t = e.get('trials') or 0
        sim_agg[p]['trials'] += t
        for st in STYLES:
            share = (e.get('win_share') or {}).get(st)
            if share is not None:
                sim_agg[p]['wins'][st] += share * t
print(f'  sim対象レース: {sim_races}件（pace_style_stats 記録済み）')
for p in 'HMS':
    t = sim_agg[p]['trials']
    if t:
        shares = ' / '.join(f"{st} {sim_agg[p]['wins'][st]/t:.1%}" for st in STYLES)
        print(f'  sim {p}ペース: {t}試行  {shares}')
    else:
        print(f'  sim {p}ペース: 試行なし')

act_agg = {p: defaultdict(int) for p in 'HMS'}
act_n = defaultdict(int)
for p in packets:
    lp = (p.get('actual_race_packet') or {}).get('lap_pace') or ''
    m = _re.match(r'([HMS])', lp)
    top3 = p.get('result_top3') or []
    if not m or not top3:
        continue
    race_path = os.path.join(BASE, 'DATA', 'races', p.get('race_file') or '')
    style = None
    if os.path.exists(race_path):
        try:
            race = json.load(open(race_path))
            for h in race.get('horse_data') or []:
                if h.get('馬番') == top3[0]['no']:
                    style = h.get('脚質')
                    break
        except Exception:
            pass
    if style in STYLES:
        act_agg[m.group(1)][style] += 1
        act_n[m.group(1)] += 1
print(f"  実績対象レース: {sum(act_n.values())}件（lap_paceと勝ち馬脚質が取れた分）")
for p in 'HMS':
    n = act_n[p]
    if n:
        shares = ' / '.join(f"{st} {act_agg[p][st]/n:.1%}" for st in STYLES)
        print(f'  実績 {p}ペース: {n}レース  {shares}')
    else:
        print(f'  実績 {p}ペース: 対象なし')
print('  判定（項目6-8）: Hで差・追シェア上昇、Sで逃・先シェア上昇、Mは中立。')
print('  方向一致かつシェア差が実績と15pt以内がスペック。')

# ---- コーナー位置再現性（テスト項目6-9、2026-12-14追加） ----
# sim側: DATA/races の simulation.corner_mean_rank（1000試行平均順位）。
# 実績側: パケット actual_race_packet の passing_1c〜4c（netkeiba通過順位）。
# どちらか無いレース・コーナーは対象外（推測で埋めない）。
import math as _math
print('\n## コーナー位置再現性（項目6-9）: sim平均順位 vs 実績通過順位')

def _spearman(xs, ys):
    def _ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2.0 + 1
            i = j + 1
        return r
    rx, ry = _ranks(xs), _ranks(ys)
    mx = sum(rx) / len(rx); my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = _math.sqrt(sum((a - mx) ** 2 for a in rx) *
                     sum((b - my) ** 2 for b in ry))
    return num / den if den else float('nan')

_corner_agg = {c: {'rho': [], 'mae_norm': []} for c in ('1c', '2c', '3c', '4c')}
for p in packets:
    actual = p.get('actual_race_packet') or {}
    race_path = os.path.join(BASE, 'DATA', 'races', p.get('race_file') or '')
    if not os.path.exists(race_path):
        continue
    try:
        race = json.load(open(race_path))
    except Exception:
        continue
    cmr = (race.get('simulation') or {}).get('corner_mean_rank') or {}
    for c in ('1c', '2c', '3c', '4c'):
        passing = actual.get(f'passing_{c}')
        sim_mean = cmr.get(c)
        if not passing or not sim_mean:
            continue
        nos = [int(x) for x in _re.findall(r'\d+', passing)]
        actual_rank = {no: i + 1 for i, no in enumerate(nos)}
        pairs = [(float(sim_mean[str(no)]), actual_rank[no])
                 for no in nos if str(no) in sim_mean]
        if len(pairs) < 5:
            continue
        xs = [a for a, _ in pairs]; ys = [b for _, b in pairs]
        _corner_agg[c]['rho'].append(_spearman(xs, ys))
        _corner_agg[c]['mae_norm'].append(
            sum(abs(a - b) for a, b in pairs) / len(pairs) / len(pairs))
for c in ('1c', '2c', '3c', '4c'):
    a = _corner_agg[c]
    if a['rho']:
        print(f"  {c.upper()}: 対象{len(a['rho'])}レース "
              f"Spearman平均{sum(a['rho'])/len(a['rho']):.3f} "
              f"正規化MAE平均{sum(a['mae_norm'])/len(a['mae_norm']):.3f}")
    else:
        print(f'  {c.upper()}: 対象なし（corner_mean_rank と passing_{c} が揃うレースなし）')
print('  判定（項目6-9）: コーナーごとに Spearman平均≧0.50 かつ '
      '正規化MAE平均≦0.20、全コーナーPassで項目Pass（AND）。')
print('  正式判定は各コーナー対象20レース到達時（それ未満は暫定）。')

# ---- スタート〜1C記録項目 vs 実績1C位置（2026-12-15追加） ----
# 記録項目（horse_elements）と実績 passing_1c の順位相関をレース平均で測る。
# 位置率は小さいほど前なので、実績1C順位との相関は正が「効いている」方向。
# 先行率系は大きいほど前なので負が効いている方向。対象が無い項目は明示する。
print('\n## スタート〜1C記録項目 vs 実績1C位置（Spearmanレース平均）')
_START_ITEMS = [
    ('start_1c_rate', '1C位置率（真の1Cのみ）', '+'),
    ('first_pass_rate', '最初通過位置率_記録', '+'),
    ('prev_first_pass_rate', '前走最初通過位置率', '+'),
    ('front_rate', '脚質前方率（既存）', '+'),
    ('start_1c_front3_rate', '1C先行率（3番手以内）', '-'),
    ('first_pass_front3_rate', '最初通過先行率', '-'),
    ('passing_change_rate', '通過位置変化率', None),
    ('waku', '枠番', None),
    ('same_style_count', '同脚質頭数', None),
]
_start_agg = {k: [] for k, _, _ in _START_ITEMS}
_jockey_1c = defaultdict(list)  # 騎手 -> 実績1C位置率の蓄積（自前先行率の材料）
for p in packets:
    actual = p.get('actual_race_packet') or {}
    passing = actual.get('passing_1c')
    elems = p.get('horse_elements') or []
    if not passing or not elems:
        continue
    nos = [int(x) for x in _re.findall(r'\d+', passing)]
    if len(nos) < 5:
        continue
    actual_rank = {no: i + 1 for i, no in enumerate(nos)}
    field = len(nos)
    for e in elems:
        if e.get('no') in actual_rank and e.get('jockey'):
            _jockey_1c[e['jockey']].append(actual_rank[e['no']] / field)
    for key, _label, _sign in _START_ITEMS:
        pairs = [(float(e[key]), actual_rank[e['no']])
                 for e in elems
                 if isinstance(e.get(key), (int, float))
                 and e.get('no') in actual_rank]
        if len(pairs) >= 5 and len({a for a, _ in pairs}) > 1:
            _start_agg[key].append(
                _spearman([a for a, _ in pairs], [b for _, b in pairs]))
for key, label, sign in _START_ITEMS:
    vals = _start_agg[key]
    if vals:
        print(f"  {label}: 対象{len(vals)}レース "
              f"Spearman平均{sum(vals)/len(vals):+.3f}"
              + (f"（効く方向は{sign}）" if sign else ""))
    else:
        print(f'  {label}: 対象なし（記録項目と passing_1c が揃うレースなし）')
print('  目標: 1C相関0.7。項目単独で届かなくても、sim入力への上積みを')
print('  scan-outで確認できた項目だけを導入する（パケット方式の順序）。')

# 騎手別1C位置率の蓄積（生成時点では騎手先行率が取れないための自前蓄積。
# 騎手名は出馬表の短縮表記。nが小さい間は参考値として読む）
print('\n## 騎手別 実績1C位置率の蓄積（小さいほど前。n>=5のみ）')
_jockey_rows = [(sum(v) / len(v), len(v), jk)
                for jk, v in _jockey_1c.items() if len(v) >= 5]
if _jockey_rows:
    for avg, n, jk in sorted(_jockey_rows):
        print(f'  {jk}: n={n} 1C位置率平均{avg:.3f}')
else:
    print('  対象なし（passing_1c と騎手記録が揃う蓄積がまだ無い）')

# ---- ラップ形状再現性（テスト項目6-10、2026-12-15追加） ----
# sim側: DATA/races の simulation.lap_profile.median_laps
#        （1000試行・先頭馬200m区間ラップの中央値列）。
# 実績側: パケット actual_race_packet の lap_pace 内ラップ列。
# 区間MAE＝|sim中央値ラップ−実績ラップ|の平均。
# 形状MAE＝総時計差（区間差の平均）を除いた形だけのずれの平均。
# 平坦基準＝実績ラップをその平均で置き換えた場合の形状MAE（形を
# 全く予測しない場合の水準）。どちらか無いレースは対象外。
print('\n## ラップ形状再現性（項目6-10）: sim中央値ラップ vs 実績ラップ')
_lap_rows = []
for p in packets:
    actual = p.get('actual_race_packet') or {}
    lp = actual.get('lap_pace') or ''
    if 'ラップ' not in lp:
        continue
    act = [float(x) for x in _re.findall(r'\d+\.\d+', lp.split('ラップ')[-1])]
    race_path = os.path.join(BASE, 'DATA', 'races', p.get('race_file') or '')
    if not act or not os.path.exists(race_path):
        continue
    try:
        race = json.load(open(race_path))
    except Exception:
        continue
    prof = (race.get('simulation') or {}).get('lap_profile') or {}
    sim_laps = prof.get('median_laps') or []
    if len(sim_laps) != len(act):
        continue
    diffs = [s - a for s, a in zip(sim_laps, act)]
    bias = sum(diffs) / len(diffs)
    flat = sum(act) / len(act)
    _lap_rows.append({
        'race': p.get('race_name') or p.get('race_file'),
        'mae': sum(abs(x) for x in diffs) / len(diffs),
        'shape': sum(abs(x - bias) for x in diffs) / len(diffs),
        'flat': sum(abs(a - flat) for a in act) / len(act),
        'total': sum(diffs),
    })
if _lap_rows:
    for r in _lap_rows:
        print(f"  {r['race']}: 区間MAE{r['mae']:.2f}秒 形状MAE{r['shape']:.2f}秒 "
              f"平坦基準{r['flat']:.2f}秒 総差{r['total']:+.1f}秒")
    _n = len(_lap_rows)
    print(f"  平均（{_n}レース）: 区間MAE{sum(r['mae'] for r in _lap_rows)/_n:.3f}秒 "
          f"形状MAE{sum(r['shape'] for r in _lap_rows)/_n:.3f}秒 "
          f"平坦基準{sum(r['flat'] for r in _lap_rows)/_n:.3f}秒")
else:
    print('  対象なし（lap_profile と実績ラップが揃うレースなし）')
print('  判定（項目6-10）: 区間MAE平均≦0.60秒 かつ 形状MAE平均≦0.50秒 '
      'かつ 形状MAEが平坦基準平均を下回ること（AND）。')
print('  正式判定は対象20レース到達時（それ未満は暫定）。')

# ---- 人気凡走記録の集計（2026-12-15追加、記録のみ） ----
# 定義: 人気<=3 かつ 乖離(着順-人気)>=4 かつ 着順>=6。
# 2026-12-15検証では巻き返しは支持されず（前走人気凡走34頭の複勝
# 11.8% vs 対照26.9%）、しくじり補正への加算はしない。再評価目安は
# 人気凡走の累計100頭程度。取得不可（海外・取消・除外・空欄）は
# 分母に入れず件数だけ明示する。
print('\n## 人気凡走記録（フラグ有無×単勝・複勝率、しくじり補正との重なり）')
_pop_elems = []
for p in packets:
    top3 = p.get('result_top3') or []
    if not top3:
        continue
    winner_no = top3[0]['no']
    top3_nos = {t['no'] for t in top3}
    for e in p.get('horse_elements') or []:
        _pop_elems.append((e, e.get('no') == winner_no,
                           e.get('no') in top3_nos))
if not any('prev_pop_flop' in e for e, _, _ in _pop_elems):
    print('  対象なし（人気凡走記録がパケットにありません。'
          'make_packets.py の再実行で旧JSONからも遡って入ります）')
else:
    def _pop_line(label, rows):
        n = len(rows)
        if not n:
            print(f'  {label}: n=0')
            return
        w = sum(1 for _, win, _ in rows if win)
        t = sum(1 for _, _, place in rows if place)
        print(f'  {label}: n={n} 単勝{w}/{n} ({w/n:.1%}) '
              f'複勝{t}/{n} ({t/n:.1%})')

    for _key, _pop_key, _label in (
            ('prev_pop_flop', 'prev_popularity', '前走'),
            ('prev2_pop_flop', 'prev2_popularity', '前々走')):
        _avail = [r for r in _pop_elems if r[0].get(_key) is not None]
        _flop = [r for r in _avail if r[0].get(_key) is True]
        _noflop = [r for r in _avail if r[0].get(_key) is False]
        _control = [r for r in _noflop
                    if isinstance(r[0].get(_pop_key), (int, float))
                    and r[0][_pop_key] <= 3]
        print(f'  [{_label}] 取得可能{len(_avail)}頭 / '
              f'取得不可{len(_pop_elems) - len(_avail)}頭')
        _pop_line(f'{_label}人気凡走', _flop)
        _pop_line(f'{_label}凡走でない（取得可能全馬）', _noflop)
        _pop_line(f'{_label}対照（人気3以内で凡走でない）', _control)
    _any_flop = [r for r in _pop_elems if r[0].get('pop_flop_any') is True]
    _any_no = [r for r in _pop_elems if r[0].get('pop_flop_any') is False]
    _any_na = [r for r in _pop_elems if r[0].get('pop_flop_any') is None]
    print(f'  [どちらか] 取得不可（片方以上）{len(_any_na)}頭')
    _pop_line('前走・前々走どちらか人気凡走', _any_flop)
    _pop_line('どちらも人気凡走でない', _any_no)
    # しくじり補正との重なり（人気凡走のうち補正が付いているか）
    for _rows, _label in ((_any_flop, 'どちらか人気凡走'),
                          ([r for r in _pop_elems
                            if r[0].get('prev_pop_flop') is True],
                           '前走人気凡走')):
        for _cond, _clabel in (
                (lambda v: isinstance(v, (int, float)) and v > 0, '補正>0'),
                (lambda v: v == 0, '補正=0'),
                (lambda v: isinstance(v, (int, float)) and v < 0, '補正<0')):
            _pop_line(f'{_label} × しくじり{_clabel}',
                      [r for r in _rows
                       if _cond(r[0].get('shikujiri_correction'))])
    _prev_n = sum(1 for e, _, _ in _pop_elems
                  if e.get('prev_pop_flop') is True)
    print(f'  累計: 前走人気凡走{_prev_n}頭 / どちらか{len(_any_flop)}頭'
          f'（再評価目安は人気凡走累計100頭程度。それまでは記録のみ、'
          f'しくじり補正への加算はしない）')

# ---- 演算7 前方隊列再現（2026-12-16追加・事前登録） ----
# 演算7は演算6の corner_mean_rank['1c']（1000試行平均順位）から
# ハナ候補（平均順位1位）と前3頭（上位3頭）を抽出する演算。
# 項目6-9（全頭の隊列相関）とは別軸で、「誰が前にいるか」の特定を測る。
# 実績はパケット actual_race_packet.passing_1c の上位3頭。
# どちらか無いレースは対象外（推測で埋めない）。係数変更はしない。
# 外れた実績前3頭は脚質・騎手・sim順位を記録し、補正材料として蓄積する。
print('\n## 演算7 前方隊列再現（ハナ・前3頭の特定、項目7-1〜7-4）')
_front_rows = []
_front_miss_style = defaultdict(int)
_front_miss_total = 0
for p in packets:
    actual = p.get('actual_race_packet') or {}
    passing = actual.get('passing_1c')
    race_path = os.path.join(BASE, 'DATA', 'races', p.get('race_file') or '')
    if not passing or not os.path.exists(race_path):
        continue
    try:
        race = json.load(open(race_path))
    except Exception:
        continue
    sim_mean = ((race.get('simulation') or {}).get('corner_mean_rank')
                or {}).get('1c') or {}
    nos = [int(x) for x in _re.findall(r'\d+', passing)]
    nos = [no for no in nos if str(no) in sim_mean]
    if len(nos) < 5:
        continue
    sim_order = sorted(nos, key=lambda no: float(sim_mean[str(no)]))
    sim_rank = {no: i + 1 for i, no in enumerate(sim_order)}
    sim_front3 = sim_order[:3]
    act_front3 = nos[:3]
    overlap = len(set(sim_front3) & set(act_front3))
    elems = {e.get('no'): e for e in (p.get('horse_elements') or [])}
    misses = []
    for no in act_front3:
        if no not in sim_front3:
            e = elems.get(no) or {}
            misses.append((no, e.get('style'), e.get('jockey'),
                           sim_rank.get(no)))
            _front_miss_style[e.get('style') or '不明'] += 1
            _front_miss_total += 1
    _front_rows.append({
        'race': p.get('race_name') or p.get('race_file'),
        'n': len(nos),
        'sim_front3': sim_front3,
        'act_front3': act_front3,
        'overlap': overlap,
        'hana_hit': sim_front3[0] == act_front3[0],
        'leader_in_top3': act_front3[0] in sim_front3,
        'leader_sim_rank': sim_rank.get(act_front3[0]),
        'misses': misses,
    })
if _front_rows:
    for r in _front_rows:
        miss_s = '、'.join(
            f"{no}番(脚質{st or '不明'}・騎手{jk or '不明'}・sim{rk}位)"
            for no, st, jk, rk in r['misses']) or 'なし'
        print(f"  {r['race']}: sim前3頭{r['sim_front3']} "
              f"実績前3頭{r['act_front3']} 重なり{r['overlap']}/3 "
              f"ハナ{'的中' if r['hana_hit'] else '外れ'} "
              f"(実績ハナ馬sim{r['leader_sim_rank']}位) "
              f"外れた実績前馬: {miss_s}")
    _fn = len(_front_rows)
    _ov = sum(r['overlap'] for r in _front_rows)
    _hana = sum(1 for r in _front_rows if r['hana_hit'])
    _lead = sum(1 for r in _front_rows if r['leader_in_top3'])
    # 偶然水準: 重なり期待値=9/頭数、ハナ的中=1/頭数、包含=3/頭数
    _ov_chance = sum(9.0 / r['n'] for r in _front_rows)
    _hana_chance = sum(1.0 / r['n'] for r in _front_rows) / _fn
    _lead_chance = sum(3.0 / r['n'] for r in _front_rows) / _fn
    print(f"  平均（{_fn}レース）: 前3頭重なり{_ov}/{3 * _fn} "
          f"(1レース平均{_ov / _fn:.2f}頭、偶然期待{_ov_chance:.1f}頭) "
          f"ハナ的中{_hana}/{_fn} ({_hana / _fn:.1%}、偶然{_hana_chance:.1%}) "
          f"実績ハナ馬のsim上位3頭包含{_lead}/{_fn} "
          f"({_lead / _fn:.1%}、偶然{_lead_chance:.1%})")
    if _front_miss_total:
        print('  外れた実績前3頭の脚質内訳: ' + ' / '.join(
            f'{st}{c}頭' for st, c in sorted(_front_miss_style.items()))
            + f'（計{_front_miss_total}頭。補正は蓄積後の判断）')
else:
    print('  対象なし（corner_mean_rank 1c と passing_1c が揃うレースなし）')
print('  判定（演算7、項目AND）: 7-1 前3頭重なり平均≧1.50頭/レース、')
print('  7-2 実績ハナ馬のsim上位3頭包含率≧50%、7-3 ハナ的中率≧25%、')
print('  7-4 外れた実績前3頭の記録率100%（脚質・騎手・sim順位）。')
print('  正式判定は対象20レース到達時（それ未満は暫定）。項目6-9の')
print('  スペックは変えず、演算7で置き換えない。')

# ---- 演算1・2・5 新項目（2026-12-19追加・事前登録） ----
# 演算1: 能力評価を着順だけでなく実走（着順相関・着差・4C位置・上がり）で測る。
# 演算2: 補正要素ごとに「能力+その補正のみ vs 能力のみ」のΔで判定する。
# 演算5: 候補=候補順位上位6頭と定義し、1〜3着捕捉と絞り込み効率を測る。
# 取得できない量は対象外として件数を明示し、推測で埋めない。
print('\n## 演算1・2・5 新項目（1-4〜1-7 / 2-5〜2-7 / 5-4〜5-6）')


def _op_load_race(packet):
    path = os.path.join(BASE, 'DATA', 'races', packet.get('race_file') or '')
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path))
    except Exception:
        return None


def _op_rank_order(rows, key):
    vals = [r for r in rows if isinstance(r.get(key), (int, float))]
    return sorted(vals, key=lambda r: -r[key])


def _op_winner_rank(order, winner_name):
    for i, r in enumerate(order, 1):
        if r.get('馬名') == winner_name:
            return i
    return None


def _op_cover(order, top3_names, k=4):
    top = {r.get('馬名') for r in order[:k]}
    return sum(1 for n in top3_names if n in top)


# --- 演算1 ---
_rhos, _margin_ratios, _pos4_rates, _last3f_rates = [], [], [], []
_n_finish = 0
for p in packets:
    race = _op_load_race(p)
    if not race:
        continue
    summ = race.get('summary') or []
    ability = {r.get('馬名'): r.get('能力指数') for r in summ
               if isinstance(r.get('能力指数'), (int, float))}
    if not ability:
        continue
    top4_names = [r.get('馬名') for r in _op_rank_order(summ, '能力指数')[:4]]
    actual = p.get('actual_race_packet') or {}
    fr = actual.get('finish_results') or []
    fr = [r for r in fr if r.get('name') in ability]
    if len(fr) >= 5:
        _n_finish += 1
        # 1-4: 能力指数順位 vs 実着順の Spearman（大きいほど能力評価が実走と一致）
        _ab_rank = {name: i + 1 for i, name in enumerate(
            sorted(ability, key=lambda n: -ability[n]))}
        rho = _spearman([_ab_rank[r['name']] for r in fr],
                        [r['finish'] for r in fr])
        if rho is not None:
            _rhos.append(rho)
        # 1-5: 能力上位4頭の平均タイム差（勝ち馬比）/ 全馬平均
        timed = [r for r in fr if isinstance(r.get('time_sec'), (int, float))]
        if timed:
            win_t = min(r['time_sec'] for r in timed)
            all_gap = [r['time_sec'] - win_t for r in timed]
            top_gap = [r['time_sec'] - win_t for r in timed
                       if r['name'] in top4_names]
            if top_gap and sum(all_gap) > 0:
                _margin_ratios.append(
                    (sum(top_gap) / len(top_gap)) / (sum(all_gap) / len(all_gap)))
        # 1-7: 能力上位4頭の後3F順位率（速い順/頭数、小さいほど末脚が速い）
        l3 = [r for r in fr if isinstance(r.get('last3f'), (int, float))]
        if l3:
            l3_sorted = sorted(l3, key=lambda r: r['last3f'])
            l3_rank = {r['name']: i + 1 for i, r in enumerate(l3_sorted)}
            rates = [l3_rank[n] / len(l3) for n in top4_names if n in l3_rank]
            if rates:
                _last3f_rates.append(sum(rates) / len(rates))
    # 1-6: 能力上位4頭の4C平均位置率（passing_4c。finish_results不要）
    passing4 = actual.get('passing_4c')
    if passing4:
        nums = [int(x) for x in _re.findall(r'\d+', passing4)]
        pos = {no: i + 1 for i, no in enumerate(nums)}
        name2no = {}
        for r in (race.get('pyxel') or []) + (race.get('prediction') or []):
            if r.get('馬名') and r.get('馬番'):
                name2no[r['馬名']] = r['馬番']
        rates = [pos[name2no[n]] / len(nums) for n in top4_names
                 if name2no.get(n) in pos]
        if rates:
            _pos4_rates.append(sum(rates) / len(rates))


def _op_mean(xs):
    return sum(xs) / len(xs) if xs else None


print('  [演算1] 能力評価の実走照合（正式判定は登録後20レース、それ未満は暫定）')
if _rhos:
    print(f'  1-4 着順相関: Spearman平均{_op_mean(_rhos):.3f}（{_n_finish}レース、スペック≧0.30）')
else:
    print('  1-4 着順相関: 対象なし（finish_results 未取得。取得後に測定）')
if _margin_ratios:
    print(f'  1-5 着差: 能力上位4頭の平均タイム差は全馬平均の{_op_mean(_margin_ratios):.1%}'
          f'（{len(_margin_ratios)}レース、スペック≦75%）')
else:
    print('  1-5 着差: 対象なし（finish_results 未取得。取得後に測定）')
if _pos4_rates:
    print(f'  1-6 4C位置: 能力上位4頭の平均位置率{_op_mean(_pos4_rates):.3f}'
          f'（{len(_pos4_rates)}レース、スペック≦0.45）')
else:
    print('  1-6 4C位置: 対象なし（passing_4c 未取得）')
if _last3f_rates:
    print(f'  1-7 上がり: 能力上位4頭の後3F平均順位率{_op_mean(_last3f_rates):.3f}'
          f'（{len(_last3f_rates)}レース、スペック≦0.45）')
else:
    print('  1-7 上がり: 対象なし（finish_results 未取得。取得後に測定）')

# --- 演算2 ---
print('  [演算2] 補正要素別Δ（能力+その補正のみ vs 能力のみ。正式判定は登録後20レース）')
for _label, _key, _item in (
        ('斤量補正', '斤量補正', '2-5'),
        ('しくじり補正（休養含む）', 'しくじり補正', '2-6'),
        ('しくじり補正（休養除く）', 'しくじり補正（休養除く）', '2-6分離後'),
        ('休養補正', '休養補正', '2-7')):
    up = down = same = cov = base_cov = n = 0
    for p in packets:
        race = _op_load_race(p)
        top3 = p.get('result_top3') or []
        if not race or len(top3) < 3:
            continue
        summ = race.get('summary') or []
        rows = []
        for r in summ:
            if isinstance(r.get('能力指数'), (int, float)) \
                    and isinstance(r.get(_key), (int, float)):
                rows.append({'馬名': r.get('馬名'), 'v': round(r['能力指数'] + r[_key]),
                             'base': r['能力指数']})
        if len(rows) != len(summ) or not rows:
            continue  # 分離記録が無い生成分は対象外（推測で分離しない）
        t3n = [t['name'] for t in top3]
        w1 = _op_winner_rank(_op_rank_order(rows, 'v'), t3n[0])
        w0 = _op_winner_rank(_op_rank_order(rows, 'base'), t3n[0])
        if w1 is None or w0 is None:
            continue
        n += 1
        cov += _op_cover(_op_rank_order(rows, 'v'), t3n)
        base_cov += _op_cover(_op_rank_order(rows, 'base'), t3n)
        if w1 < w0:
            up += 1
        elif w1 > w0:
            down += 1
        else:
            same += 1
    if n:
        print(f'  {_item} {_label}: n={n} 勝ち馬順位Δ 上{up}/同{same}/下{down} '
              f'top4カバー{cov}/{3 * n}（能力のみ{base_cov}）'
              f'（スペック: 上>下 かつ カバー悪化なし）')
    else:
        print(f'  {_item} {_label}: 対象なし（分離記録のある生成分がまだ無い）')

# --- 演算5 ---
print('  [演算5] 候補捕捉（候補=候補順位上位6頭。正式判定は登録後30レース）')
_cand_n = _cand_win = _cand_cap = 0
_cand_rand = _cand_share = 0.0
for p in packets:
    race = _op_load_race(p)
    top3 = p.get('result_top3') or []
    if not race or len(top3) < 3:
        continue
    hs = (race.get('candidate_prediction') or {}).get('horses') or []
    if not hs:
        continue
    hs = sorted(hs, key=lambda h: h.get('候補順位', 99))
    cand = {h.get('馬番') for h in hs[:6]}
    _cand_n += 1
    _cand_win += top3[0]['no'] in cand
    _cand_cap += sum(1 for t in top3 if t['no'] in cand)
    _cand_rand += 6 / len(hs)
    _cand_share += min(6, len(hs)) / len(hs)
if _cand_n:
    _rand_rate = _cand_rand / _cand_n
    _cap_rate = _cand_cap / (3 * _cand_n)
    print(f'  5-4 勝ち馬捕捉: {_cand_win}/{_cand_n}（{_cand_win / _cand_n:.1%}、スペック≧65%）')
    print(f'  5-5 1〜3着捕捉: {_cand_cap}/{3 * _cand_n}（{_cap_rate:.1%}、スペック≧55%）')
    print(f'  5-6 絞り込み効率: 捕捉率/ランダム期待（{_rand_rate:.1%}）='
          f'{_cap_rate / _rand_rate:.2f}倍、候補割合平均{_cand_share / _cand_n:.1%}'
          f'（スペック: 1.4倍以上 かつ 候補割合≦40%）')
else:
    print('  5-4〜5-6: 対象なし（候補版のあるレースがパケットに無い）')
print('  判定（新項目AND）: 正式判定までは警告Fail（暫定）として記録し、')
print('  正式判定でFailなら確定Failとして原因切り分け→最小修正→次の20レース')
print('  （候補版30レース）で継続/撤回を判定する。既存項目のスペックは不変。')
