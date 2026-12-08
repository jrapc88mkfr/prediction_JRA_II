# レースごとの「パケット」JSONを生成する (2026-12-08)
# 1レース = 1ファイル。予想側の部品スコア読み出し（スキャンアウト結果）と
# 補正Δ、実レースパケット（将来の週次収集で埋める枠）を1つにまとめる。
# 使い方: python make_packets.py <リポジトリのクローン> <出力フォルダ>
import json, glob, os, sys

BASE = sys.argv[1]
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

SUM_COMPS = ['能力指数', '補正後指数', '激走指数', 'クラススコア']
PRED_COMPS = ['class_score', 'model_prob', 'market_prob', 'win_prob']
PYX_COMPS = ['総合指数', '前走', '前々', '3走', '調1F']
ASC = {'調1F'}

def ranking(rows, key, asc=False):
    vals = [(r.get(key), r) for r in rows if isinstance(r.get(key), (int, float))]
    vals.sort(key=lambda t: t[0] if asc else -t[0])
    return vals

def comp_packet(rows, key, winner_name=None, winner_no=None, top3_names=None, top3_nos=None, asc=False):
    vals = ranking(rows, key, asc)
    if not vals:
        return None
    order = [r for _, r in vals]
    wr = None
    for i, r in enumerate(order, 1):
        if winner_name is not None and r.get('馬名') == winner_name: wr = i
        if winner_no is not None and r.get('馬番') == winner_no: wr = i
    top4 = order[:4]
    if winner_name is not None:
        cover = sum(1 for n in (top3_names or []) if any(r.get('馬名') == n for r in top4))
    else:
        cover = sum(1 for n in (top3_nos or []) if any(r.get('馬番') == n for r in top4))
    return {'winner_rank': wr, 'field': len(order), 'top4_cover_of_top3': cover}

made = []
for rf in sorted(glob.glob(BASE + '/DATA/races/*.json')):
    base = os.path.basename(rf)
    res_f = BASE + '/DATA/results/' + base.replace('.json', '_result.json')
    if not os.path.exists(res_f):
        continue
    d = json.load(open(rf))
    rn = d.get('race_name', '')
    if 'ジャンプ' in rn or '障害' in rn:
        continue
    res = json.load(open(res_f))
    top3 = res.get('top3') or []
    if len(top3) < 3:
        continue
    wn, wno = top3[0]['name'], top3[0]['no']
    t3n = [t['name'] for t in top3]; t3no = [t['no'] for t in top3]
    summ, pred, pyx = d.get('summary') or [], d.get('prediction') or [], d.get('pyxel') or []

    comps = {}
    for c in SUM_COMPS:
        p = comp_packet(summ, c, winner_name=wn, top3_names=t3n)
        if p: comps[c] = p
    for c in PRED_COMPS:
        p = comp_packet(pred, c, winner_no=wno, top3_nos=t3no)
        if p: comps[c] = p
    for c in PYX_COMPS:
        p = comp_packet(pyx, c, winner_no=wno, top3_nos=t3no, asc=c in ASC)
        if p: comps[c] = p

    delta = None
    rb = comp_packet(summ, '能力指数', winner_name=wn)
    ra = comp_packet(summ, '補正後指数', winner_name=wn)
    if rb and ra and rb['winner_rank'] and ra['winner_rank']:
        dirn = 'up' if ra['winner_rank'] < rb['winner_rank'] else ('down' if ra['winner_rank'] > rb['winner_rank'] else 'same')
        delta = {'base_rank': rb['winner_rank'], 'adjusted_rank': ra['winner_rank'], 'direction': dirn}

    sim = d.get('simulation') or {}
    packet = {
        'race_file': base,
        'race_name': rn,
        'date': d.get('date'),
        'course': d.get('course'),
        'distance': d.get('distance'),
        'result_top3': [{'no': t['no'], 'name': t['name']} for t in top3],
        'prediction_assumptions': {
            'pace': d.get('pace'),
            'race_shape': d.get('race_shape'),
            'friday_going': (d.get('course_info') or {}).get('ダート馬場状態') if (d.get('course_info') or {}).get('ダート馬場状態') else (d.get('course_info') or {}).get('芝馬場状態'),
            'sim_expected_win_time': ((sim.get('trajectory') or {}).get('race_times') or {}).get('total') if isinstance(sim, dict) else None,
        },
        'component_scanout': comps,
        'correction_delta': delta,
        'actual_race_packet': {
            'lap_pace': None, 'passing_4c': None, 'winner_last3f': None,
            'win_time': None, 'race_day_going': None,
            'note': '未取得（週次収集で公開情報から取得して埋める）',
        },
        'mismatch_types': [],
    }
    out_name = base.replace('.json', '_packet.json')
    out_path = os.path.join(OUT, out_name)
    if os.path.exists(out_path):
        continue  # 既存パケットは上書きしない（実レースパケット記入済みの内容を守る）
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(packet, f, ensure_ascii=False, indent=1)
    made.append(out_name)

print(f'{len(made)} packets written to {OUT}')
