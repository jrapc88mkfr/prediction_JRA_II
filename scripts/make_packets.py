# レースごとの「パケット」JSONを生成する (2026-12-08 / 2026-12-12 要素拡張)
# 1レース = 1ファイル。予想側の部品スコア読み出し（スキャンアウト結果）と
# 補正Δ、実レースパケット（将来の週次収集で埋める枠）を1つにまとめる。
#
# 2026-12-12 追加（パケット要素の検証用。演算には入れない）:
#   - horse_elements: 馬ごとの休養間隔日数・追切評価・追切スコア
#   - component_scanout に「休養間隔」「追切スコア」「追切評価点」を追加
#   - component_scanout に「補正後指数（激走なし）」を追加（激走寄与の分離検証用）
#   - prediction_assumptions に天候（金曜時点）と候補版の想定馬場・出典を追加
#   - friday_going をレースのサーフェス（芝/ダ）で選ぶよう修正
#     （従来はダート馬場状態を優先していたため、芝レースでもダートの状態が入っていた）
#   - 既存パケットがある場合は、actual_race_packet / mismatch_types を保持したまま
#     上記の検証用フィールドだけを更新する（実レース記入済み内容を守る）
#
# 2026-12-15追加（スタート〜1C記録、演算には入れない）:
#   - horse_elements に騎手・脚質・枠番と、horse_data のスタート〜1C
#     記録項目（1C位置率・1C先行率・最初通過位置率・前走最初通過位置率・
#     騎手継続・同脚質頭数・逃げ馬頭数等）を写す。scanout_report.py が
#     実績 passing_1c との相関を測る。旧JSONに無い項目は None。
#
# 2026-12-15追加（人気凡走記録、演算には入れない）:
#   - horse_elements に前走・前々走の人気・着順・頭数・乖離（着順-人気）・
#     人気凡走フラグ（人気<=3 かつ 乖離>=4 かつ 着順>=6）と、しくじり補正
#     （summary）を写す。scanout_report.py がフラグ有無×単勝・複勝率と
#     しくじり補正>0との重なりを集計する。再評価目安は人気凡走累計100頭程度。
#   - horse_data に記録が無い旧JSONは、保存済み rawdata の過去走テキストから
#     同じ定義で遡って計算する（取得不可=海外・取消・除外・空欄は None）。
#     定義は JRA_read_next.py の parse_popularity_features と同一に保つこと。
#
# 2026-12-19追加（演算1・2・5新項目、演算には入れない）:
#   - component_scanout に補正要素別Δ成分「能力+斤量のみ」
#     「能力+しくじりのみ」「能力+しくじり（休養除く）のみ」
#     「能力+休養のみ」を追加（項目2-5〜2-7。休養系は分離記録がある
#     生成分のみ）。horse_elements に分離記録値を写す。
#   - actual_race_packet の枠に finish_results（全馬着順・タイム・後3F）を追加。
#
# 2026-12-20追加（ペース代理指標記録、全距離）:
#   - prediction_assumptions に pace_proxy（前方速度代理指標・上位3頭・対象馬数・
#     sim接続有無）を写す。sim接続は後回し（記録のみ）で、記録は1800m・2000m以上も
#     含め全距離で行い、長距離で効く条件（単騎逃げ等）を後から検証できるようにする。
#   - horse_elements に front_speed_proxy（馬ごとの前方速度）を写す。
#   - simulation.pace_proxy が無い旧JSONは rawdata から同じ定義で遡って計算する。
#     定義は simulation.py の pace_proxy() と同一に保つこと。
#
# 使い方: python make_packets.py <リポジトリのクローン> <出力フォルダ>
import json, glob, os, sys, re
from datetime import date

BASE = sys.argv[1]
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

SUM_COMPS = ['能力指数', '補正後指数', '激走指数', 'クラススコア']
PRED_COMPS = ['class_score', 'model_prob', 'market_prob', 'win_prob']
PYX_COMPS = ['総合指数', '前走', '前々', '3走', '調1F']
ASC = {'調1F', '休養間隔'}  # 小さいほど上位に置く成分
GRADE_POINT = {'S': 4, 'A': 3, 'B': 2, 'C': 1, 'D': 0}
_PAST_DATE = re.compile(r'(\d{2})\.(\d{2})\.(\d{2})')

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
    return {'winner_rank': wr, 'field': len(order), 'top4_cover_of_top3': cover,
            'top1_no': order[0].get('馬番'), 'top1_name': order[0].get('馬名')}

def parse_race_date(s):
    m = re.match(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})', str(s or ''))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None

def layoff_days(raw_entry, race_day):
    """前走テキストの日付（例 "中京26.08.30"）から間隔日数。読めなければ None。"""
    if race_day is None:
        return None
    m = _PAST_DATE.search((raw_entry or {}).get('前走', '') or '')
    if not m:
        return None
    try:
        prev = date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    days = (race_day - prev).days
    return days if days >= 0 else None

_PAST_RUN = re.compile(r'(\d{3,4})m\s+(\d+):(\d+\.\d)[良稍重不]?\s+(\d{2}\.\d)')
_PAST_PASS = re.compile(r'(\d+)(?:-\d+){1,3}\s')

def front_speed_proxy(raw_entry):
    """馬ごとの前方速度代理（simulation.pace_proxy と同一定義）。
    前走〜3走前で最初の通過順位1〜2番手だった走の
    (距離-600)÷(走破時計-上がり3F) の最大値。対象走なしは None。"""
    speeds = []
    for key in ('前走', '前々走', '3走前'):
        v = (raw_entry or {}).get(key)
        if not isinstance(v, str):
            continue
        m, pm = _PAST_RUN.search(v), _PAST_PASS.search(v)
        if not m or not pm or int(pm.group(1)) > 2:
            continue
        dist = int(m.group(1))
        t = int(m.group(2)) * 60 + float(m.group(3))
        agari = float(m.group(4))
        if dist > 600 and t > agari:
            speeds.append((dist - 600) / (t - agari))
    return round(max(speeds), 3) if speeds else None

def surface_of(d):
    """候補版コースキー／シミュコースキーからサーフェス（芝/ダ）を解決する。"""
    for key in ((d.get('candidate_prediction') or {}).get('コースキー'),
                (d.get('simulation') or {}).get('course_key')):
        if key:
            parts = str(key).split('_')
            if len(parts) >= 2 and parts[1] in ('芝', 'ダ', 'ダート'):
                return '芝' if parts[1] == '芝' else 'ダ'
    return None

_POP_FINISH = re.compile(r'\d{2}\.\d{2}\.\d{2}\s+(\d{1,2})\s')
_POP_POPULARITY = re.compile(r'(\d+)人')
_POP_FIELD = re.compile(r'(\d+)ト\s*\d+ワク')

def popularity_record(hd, raw_entry, label):
    """(人気, 着順, 頭数, 乖離, 人気凡走) を返す。取得不可は全て None。

    horse_data に記録項目があればそれを使い、無い旧JSONは rawdata の
    過去走テキストから同じ定義で計算する（着順・人気・頭数の3点が
    読める場合のみ取得可能。海外・取消・除外・空欄は None）。"""
    if hd and f'{label}人気' in hd:
        return (hd.get(f'{label}人気'), hd.get(f'{label}着順'),
                hd.get(f'{label}頭数'), hd.get(f'{label}人気乖離'),
                hd.get(f'{label}人気凡走'))
    text = (raw_entry or {}).get(label, '') or ''
    m_fin = _POP_FINISH.search(text)
    m_pop = _POP_POPULARITY.search(text)
    m_fld = _POP_FIELD.search(text)
    if not (m_fin and m_pop and m_fld):
        return (None, None, None, None, None)
    finish = int(m_fin.group(1))
    popularity = int(m_pop.group(1))
    field = int(m_fld.group(1))
    gap = finish - popularity
    flop = (popularity <= 3 and gap >= 4 and finish >= 6)
    return (popularity, finish, field, gap, flop)

made, updated = [], []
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
    horse_data = d.get('horse_data') or []
    raw_list = d.get('rawdata') or []
    raw_by_name = {r.get('馬名'): r for r in raw_list if isinstance(r, dict)}
    race_day = parse_race_date(d.get('date'))

    # ---- パケット要素（馬ごと）: 休養間隔・追切評価・追切スコア ----
    name_to_no = {}
    for r in pred + pyx:
        if r.get('馬名') is not None and r.get('馬番') is not None:
            name_to_no[r['馬名']] = r['馬番']
    grade_by_name = {r.get('馬名'): r.get('追切評価') for r in summ}
    shikujiri_by_name = {r.get('馬名'): r.get('しくじり補正') for r in summ}
    # 休養分離記録（2026-12-19追加・項目2-7用。旧JSONでは None＝未記録）
    mishap_ex_by_name = {r.get('馬名'): r.get('しくじり補正（休養除く）') for r in summ}
    layoff_corr_by_name = {r.get('馬名'): r.get('休養補正') for r in summ}
    score_by_name = {h.get('馬名'): h.get('追切スコア') for h in horse_data}
    hd_by_name = {h.get('馬名'): h for h in horse_data}
    horse_elements = []
    for name, no in sorted(name_to_no.items(), key=lambda kv: kv[1]):
        grade = grade_by_name.get(name)
        hd = hd_by_name.get(name) or {}
        _raw_entry = raw_by_name.get(name)
        (_p_pop, _p_fin, _p_fld, _p_gap, _p_flop) = popularity_record(
            hd, _raw_entry, '前走')
        (_p2_pop, _p2_fin, _p2_fld, _p2_gap, _p2_flop) = popularity_record(
            hd, _raw_entry, '前々走')
        if '人気凡走あり' in hd:
            _flop_any = hd.get('人気凡走あり')
        elif _p_flop is True or _p2_flop is True:
            _flop_any = True
        elif _p_flop is False and _p2_flop is False:
            _flop_any = False
        else:
            _flop_any = None
        horse_elements.append({
            'no': no,
            'name': name,
            'layoff_days': layoff_days(raw_by_name.get(name), race_day),
            'workout_grade': grade,
            'workout_grade_point': GRADE_POINT.get(grade),
            'workout_score': score_by_name.get(name),
            # スタート〜1C記録（2026-12-15追加。旧JSONでは None）
            'jockey': hd.get('騎手'),
            'style': hd.get('脚質'),
            'waku': hd.get('枠番'),
            'front_rate': hd.get('脚質前方率'),
            'start_1c_rate': hd.get('1C位置率'),
            'start_1c_n': hd.get('1C対象走数'),
            'start_1c_lead_rate': hd.get('1Cハナ率'),
            'start_1c_front3_rate': hd.get('1C先行率'),
            'first_pass_rate': hd.get('最初通過位置率_記録'),
            'first_pass_n': hd.get('最初通過対象走数'),
            'first_pass_front3_rate': hd.get('最初通過先行率'),
            'prev_first_pass_rate': hd.get('前走最初通過位置率'),
            'passing_change_rate': hd.get('通過位置変化率'),
            'jockey_same_as_prev': hd.get('騎手継続'),
            'same_style_count': hd.get('同脚質頭数'),
            'nige_count': hd.get('逃げ馬頭数'),
            # 人気凡走記録（2026-12-15追加。取得不可は None）
            'prev_popularity': _p_pop,
            'prev_finish': _p_fin,
            'prev_field': _p_fld,
            'prev_pop_gap': _p_gap,
            'prev_pop_flop': _p_flop,
            'prev2_popularity': _p2_pop,
            'prev2_finish': _p2_fin,
            'prev2_field': _p2_fld,
            'prev2_pop_gap': _p2_gap,
            'prev2_pop_flop': _p2_flop,
            'pop_flop_any': _flop_any,
            'shikujiri_correction': shikujiri_by_name.get(name),
            'mishap_ex_layoff_correction': mishap_ex_by_name.get(name),
            'layoff_correction': layoff_corr_by_name.get(name),
            'front_speed_proxy': front_speed_proxy(_raw_entry),
        })

    comps = {}
    for c in SUM_COMPS:
        p = comp_packet(summ, c, winner_name=wn, top3_names=t3n)
        if p: comps[c] = p
    # 激走寄与の分離成分（2026-12-12 追加。公式順位は変更せず、検証だけに使う）
    nogeki_rows = []
    for r in summ:
        adjusted = r.get('補正後指数')
        gekisou = r.get('激走指数')
        if isinstance(adjusted, (int, float)) and isinstance(gekisou, (int, float)):
            nogeki_rows.append({
                '馬番': name_to_no.get(r.get('馬名')),
                '馬名': r.get('馬名'),
                '補正後指数（激走なし）': adjusted - gekisou,
            })
    p = comp_packet(nogeki_rows, '補正後指数（激走なし）',
                    winner_name=wn, top3_names=t3n)
    if p: comps['補正後指数（激走なし）'] = p
    # 補正要素別Δの分離成分（2026-12-19 追加・項目2-5〜2-7。公式順位は
    # 変更せず検証だけに使う）。能力指数に各補正だけを加えた順位を作り、
    # 能力指数単体との勝ち馬順位Δ・カバー差で要素ごとに判定する。
    # 休養のみは分離記録（休養補正）がある生成分だけ作る（旧JSONは対象外）。
    _variant_defs = [
        ('能力+斤量のみ', '斤量補正'),
        ('能力+しくじりのみ', 'しくじり補正'),
        ('能力+しくじり（休養除く）のみ', 'しくじり補正（休養除く）'),
        ('能力+休養のみ', '休養補正'),
    ]
    for _vname, _vkey in _variant_defs:
        _vrows = []
        for r in summ:
            _base = r.get('能力指数')
            _corr = r.get(_vkey)
            if isinstance(_base, (int, float)) and isinstance(_corr, (int, float)):
                _vrows.append({'馬番': name_to_no.get(r.get('馬名')),
                               '馬名': r.get('馬名'),
                               _vname: round(_base + _corr)})
        if len(_vrows) == len(summ) and _vrows:
            p = comp_packet(_vrows, _vname, winner_name=wn, top3_names=t3n)
            if p: comps[_vname] = p
    for c in PRED_COMPS:
        p = comp_packet(pred, c, winner_no=wno, top3_nos=t3no)
        if p: comps[c] = p
    for c in PYX_COMPS:
        p = comp_packet(pyx, c, winner_no=wno, top3_nos=t3no, asc=c in ASC)
        if p: comps[c] = p
    # 要素成分（2026-12-12 追加。演算には入れず、効き方を検証する）
    elem_rows = [{'馬番': e['no'], '馬名': e['name'],
                  '休養間隔': e['layoff_days'],
                  '追切スコア': e['workout_score'],
                  '追切評価点': e['workout_grade_point']}
                 for e in horse_elements]
    for c in ('休養間隔', '追切スコア', '追切評価点'):
        p = comp_packet(elem_rows, c, winner_no=wno, top3_nos=t3no, asc=c in ASC)
        if p: comps[c] = p

    delta = None
    rb = comp_packet(summ, '能力指数', winner_name=wn)
    ra = comp_packet(summ, '補正後指数', winner_name=wn)
    if rb and ra and rb['winner_rank'] and ra['winner_rank']:
        dirn = 'up' if ra['winner_rank'] < rb['winner_rank'] else ('down' if ra['winner_rank'] > rb['winner_rank'] else 'same')
        delta = {'base_rank': rb['winner_rank'], 'adjusted_rank': ra['winner_rank'], 'direction': dirn}

    sim = d.get('simulation') or {}
    ci = d.get('course_info') or {}
    surface = surface_of(d)
    friday_going = None
    if surface == '芝':
        friday_going = ci.get('芝馬場状態')
    elif surface == 'ダ':
        friday_going = ci.get('ダート馬場状態')
    cand = d.get('candidate_prediction') or {}
    assumptions = {
        'pace': d.get('pace'),
        'race_shape': d.get('race_shape'),
        'surface': surface,
        'friday_going': friday_going,
        'weather_friday': ci.get('天候'),
        'candidate_assumed_going': cand.get('想定馬場'),
        'candidate_going_source': cand.get('想定馬場出典'),
        'sim_expected_win_time': ((sim.get('trajectory') or {}).get('race_times') or {}).get('total') if isinstance(sim, dict) else None,
    }
    # ペース代理指標（2026-12-20、全距離記録）。sim記録があればそれを正とし、
    # 無い旧JSONは horse_elements の馬別値から同じ定義で組み立てる。
    _pp = (sim.get('pace_proxy') if isinstance(sim, dict) else None)
    if _pp:
        assumptions['pace_proxy'] = {k: _pp.get(k) for k in
            ('value', 'top3', 'n_horses', 'applied', 'pace_mu', 'pace_sd', 'center')}
    else:
        _vals = sorted((e['front_speed_proxy'] for e in horse_elements
                        if e.get('front_speed_proxy') is not None), reverse=True)
        assumptions['pace_proxy'] = {
            'value': round(sum(_vals[:3]) / 3, 3) if len(_vals) >= 3 else None,
            'top3': _vals[:3], 'n_horses': len(_vals),
            'applied': False, 'pace_mu': 0.0, 'pace_sd': 0.0, 'center': 17.5,
            'source': 'rawdata遡及計算（旧JSON）',
        }

    out_name = base.replace('.json', '_packet.json')
    out_path = os.path.join(OUT, out_name)
    if os.path.exists(out_path):
        # 既存パケット: 実レース記入済み内容を保持し、検証用フィールドだけ更新
        packet = json.load(open(out_path))
        packet['prediction_assumptions'] = assumptions
        packet['component_scanout'] = comps
        packet['correction_delta'] = delta
        packet['horse_elements'] = horse_elements
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(packet, f, ensure_ascii=False, indent=1)
        updated.append(out_name)
        continue

    packet = {
        'race_file': base,
        'race_name': rn,
        'date': d.get('date'),
        'course': d.get('course'),
        'distance': d.get('distance'),
        'result_top3': [{'no': t['no'], 'name': t['name']} for t in top3],
        'prediction_assumptions': assumptions,
        'component_scanout': comps,
        'correction_delta': delta,
        'horse_elements': horse_elements,
        'actual_race_packet': {
            'lap_pace': None, 'passing_1c': None, 'passing_2c': None,
            'passing_3c': None, 'passing_4c': None, 'winner_last3f': None,
            'win_time': None, 'race_day_going': None, 'finish_results': None,
            'note': '未取得（週次収集で公開情報から取得して埋める）',
        },
        'mismatch_types': [],
    }
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(packet, f, ensure_ascii=False, indent=1)
    made.append(out_name)

print(f'{len(made)} packets written, {len(updated)} updated in {OUT}')
