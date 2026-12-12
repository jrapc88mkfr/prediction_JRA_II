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
