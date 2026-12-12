# -*- coding: utf-8 -*-
"""シミュレーション版（D版）— 並行記録専用モジュール。

公式予想（prediction）・補正後指数・変更候補版には一切影響しない。
2026-11-29 のジャパンC試走で凍結したプロトタイプ（sim_proto / sim_traj）と
同じパラメータ・同じ計算手順のまま、予想生成パイプラインに組み込めるよう
関数化したもの。パラメータの再調整はしない（検証は未来のレースで行う）。

提供するもの:
- build_simulation(): 物理シミュレーション1000回の集計（勝率・複勝率・期待着順）、
  穴フラグ（シミュ1位が他版すべての上位4頭に入っていない場合）、
  可視化用の代表試行の連続軌跡（集計1000回の中から選んだ1本）。

2026-12-12 統一・較正: 集計と軌跡が別モデルだったのを単一の物理モデルに統一し、
基準速度を距離・馬場・区間ごとに実勢時計へ較正した（較正表は CALIBRATION 参照）。
入力特徴量（ability / sharp / front_idx）とレーン物理・詰まり・坂・squeeze は従来通り。
- コース形状は course_geometry.json（同ディレクトリ）から解決する。
  ジオメトリ未収録のコースでは squeeze 係数 1.0（従来挙動）となり、
  軌跡データは付けない（集計表のみ）。
"""
import json
import os
import random
import re
import statistics

N_RUNS = 1000
SEED = 20261129
STYLE_BASE = {"逃": 0.95, "先": 0.72, "差": 0.38, "追": 0.18}
REFERENCE_S = 349.5        # 東京_芝_2400 の start_to_first_corner_m
CLIP_LO, CLIP_HI = 0.5, 2.0

_AGARI = re.compile(r"\d+:\d+\.\d+\s*[良稍重不]?\s*(\d{2}\.\d)")
_PASS = re.compile(r"(\d+)-(\d+)-(\d+)-(\d+)")
_FIELD = re.compile(r"(\d+)ト")
_PAST_KEYS = ("前走", "前々走", "3走前", "4走前", "5走前")

_HERE = os.path.dirname(os.path.abspath(__file__))
_GEOMETRY_PATH = os.path.join(_HERE, "course_geometry.json")

# レース名 → ジオメトリキー（ジオメトリに無い区分は None = 係数1.0・軌跡なし）
RACE_COURSE = {
    "ジャパンカップ": "東京_芝_2400",
    "天皇賞秋": "東京_芝_2000",
    "秋華賞": "京都_芝_2000_内回り",
    "京都2歳ステークス": "京都_芝_2000_内回り",
    "ステイヤーズステークス": "中山_芝_3600",
    "チャンピオンズカップ": "中京_ダート_1800",
    "中山記念": "中山_芝_1800",
    "有馬記念": "中山_芝_2500",
    "皐月賞": "中山_芝_2000",
    "ホープフルステークス": "中山_芝_2000",
    "大阪杯": "阪神_芝_2000",
    "桜花賞": "阪神_芝_1600",
    "阪神ジュベナイルフィリーズ": "阪神_芝_1600",
    "朝日杯フューチュリティステークス": "阪神_芝_1600",
    "金鯱賞": "中京_芝_2000",
}


def _load_geometry():
    try:
        with open(_GEOMETRY_PATH, encoding="utf-8") as f:
            return json.load(f).get("courses", {})
    except Exception:
        return {}


def _resolve_course_key(race_name, candidate_prediction):
    """候補版が解決したコースキーを最優先し、無ければレース名対応表を使う。"""
    cp_key = (candidate_prediction or {}).get("コースキー")
    if cp_key:
        key = cp_key.replace("_ダ_", "_ダート_")
        return key
    return RACE_COURSE.get(race_name)


def _squeeze_factor(course):
    if not course:
        return 1.0
    s = course.get("start_to_first_corner_m")
    if s is None or s <= 0:
        return 1.0
    return max(CLIP_LO, min(CLIP_HI, REFERENCE_S / s))


def _z(vals):
    m, s = statistics.mean(vals), (statistics.pstdev(vals) or 1.0)
    return [(v - m) / s for v in vals]


def _build_horses(prediction, horse_data, rawdata):
    """sim_proto と同じ手順で馬ごとの特徴量を作る（馬番順）。"""
    pred = {p["馬番"]: p for p in prediction}
    hd = {h["馬番"]: h for h in horse_data}
    horses = []
    for no, p in sorted(pred.items()):
        if no not in hd:
            return None
        h = hd[no]
        agaris, fronts = [], []
        r = rawdata.get(p["馬名"], {})
        for key in _PAST_KEYS:
            s = r.get(key)
            if not s:
                continue
            m = _AGARI.search(s)
            if m:
                agaris.append(float(m.group(1)))
            pm, fm = _PASS.search(s), _FIELD.search(s)
            if pm and fm and int(fm.group(1)) > 0:
                fronts.append(int(pm.group(1)) / int(fm.group(1)))
        horses.append({
            "no": no, "name": p["馬名"], "waku": h["枠番"], "style": h["脚質"],
            "front_rate": h.get("脚質前方率") or 0.5,
            "class_score": p["class_score"], "win_prob": p["win_prob"],
            "agari_mean": statistics.mean(agaris) if agaris else None,
            "front_pos": statistics.mean(fronts) if fronts else None,
        })
    if any(h["agari_mean"] is None and False for h in horses):
        return None
    cs = _z([h["class_score"] for h in horses])
    fill = statistics.mean([h["agari_mean"] for h in horses
                            if h["agari_mean"] is not None])
    agz = _z([h["agari_mean"] if h["agari_mean"] is not None else fill
              for h in horses])
    for i, h in enumerate(horses):
        h["ability"] = cs[i]
        h["sharp"] = -agz[i]          # 上がりが速いほど +
        # 脚質前方率は「小さいほど前で競馬をする」指標（プログラム側の定義）
        rate = h["front_rate"] if h.get("front_rate") is not None else \
            (1 - (h["front_pos"] if h["front_pos"] is not None else 0.5))
        h["front_idx"] = 0.5 * STYLE_BASE.get(h["style"], 0.5) + 0.5 * (1 - rate)
    return horses


def _hills_for_trajectory(course, dist_total):
    """ジオメトリの hill 情報から、残り距離ベースの坂区間リストを作る。
    位置が未確認の坂は最終直線に置く（中山・阪神型の直線の坂の近似）。"""
    straight = course.get("final_straight_m") or 300.0
    hills = []
    for h in (course.get("hill") or []):
        height = h.get("height_m")
        if not height:
            continue
        pos = h.get("position_remaining_m")
        if pos and len(pos) == 2:
            hi, lo = float(pos[0]), float(pos[1])
        else:
            hi, lo = straight * 0.95, straight * 0.45
        if hi > dist_total:
            hi = dist_total * 0.98
        if hi - lo < 30:
            lo = max(0.0, hi - 100.0)
        hills.append({"name": h.get("name", "坂"), "height_m": float(height),
                      "remaining": [round(hi, 1), round(lo, 1)]})
    return hills


def _elev_height(remaining, hills):
    """残り距離 remaining における標高（坂を三角型に近似）。"""
    total = 0.0
    for h in hills:
        hi, lo = h["remaining"]
        length = hi - lo
        if lo <= remaining <= hi:
            total += h["height_m"] * (hi - remaining) / length
        elif lo - length * 0.7 <= remaining < lo:
            total += h["height_m"] * (remaining - (lo - length * 0.7)) / (length * 0.7)
    return total


# ---- 時計較正表（2026-12-12 統一・較正版） ----
# 基準速度プロファイルの根拠は「重賞の実勢時計」（良馬場・標準ペース）であり、
# 過去の勝ち馬に合わせるフィッティングではない。
# 各行: (距離m, 勝ち時計s, 1000m通過s[1600m未満はNone], 勝ち馬上がり3F[600m]s)
#   芝1200 1:08前後 / 芝1600 1:34前後・上がり34秒台 / 芝2000 1:59前後・上がり34秒台
#   芝2400 2:24前後 / 芝3600 3:43前後 / ダ1200 1:09前後 / ダ1800 1:50前後
# 区間は 序盤(先頭1000m、短距離では残り600m手前まで) / 中盤 / 上がり600m の3区間。
# 区間速度 = 区間距離 / 区間時間 を距離で線形補間する。
CALIBRATION = {
    "芝": [
        (1200, 68.0, None, 34.0),
        (1400, 81.5, None, 34.2),
        (1600, 93.5, 59.0, 34.5),
        (1800, 106.5, 59.5, 34.5),
        (2000, 119.0, 59.0, 34.5),
        (2200, 131.5, 59.5, 34.5),
        (2400, 144.0, 60.0, 34.5),
        (2500, 150.5, 60.5, 34.8),
        (3000, 183.0, 61.0, 35.0),
        (3200, 196.0, 61.0, 35.2),
        (3600, 223.0, 61.5, 35.5),
    ],
    "ダート": [
        (1200, 69.5, None, 36.0),
        (1400, 83.5, None, 36.5),
        (1600, 95.5, 59.0, 36.5),
        (1700, 103.0, 60.5, 36.5),
        (1800, 110.0, 60.5, 36.5),
        (1900, 116.5, 61.0, 36.8),
        (2000, 123.0, 61.0, 37.0),
        (2100, 129.5, 61.5, 37.0),
        (2400, 150.0, 62.0, 37.5),
    ],
}
# 勝ち馬は能力・切れ味ボーナスで基準より速く走るため、基準速度は実勢時計より
# わずかに遅く置く（較正係数。5レース再生成で代表試行が実勢範囲に入ることを確認済み）
PROFILE_SCALE = 0.982
DT = 0.5  # 物理シミュレーションの時間刻み（秒）


def _segment_speeds(surface, distance):
    """(序盤, 中盤, 上がり) の基準速度 m/s を較正表から補間して返す。"""
    table = CALIBRATION.get(surface) or CALIBRATION["芝"]
    d = float(distance)

    def speeds(row):
        dist, total, pass1000, last3f = row
        early_len = min(1000.0, max(dist - 600.0, 1.0))
        mid_len = max(dist - early_len - 600.0, 0.0)
        early_t = pass1000 if pass1000 is not None else total - last3f
        mid_t = total - early_t - last3f
        return (early_len / early_t,
                (mid_len / mid_t) if mid_len > 0 and mid_t > 0 else early_len / early_t,
                600.0 / last3f)

    if d <= table[0][0]:
        sp = speeds(table[0])
    elif d >= table[-1][0]:
        sp = speeds(table[-1])
    else:
        sp = None
        for a, b in zip(table, table[1:]):
            if a[0] <= d <= b[0]:
                sa, sb = speeds(a), speeds(b)
                r = (d - a[0]) / (b[0] - a[0])
                sp = tuple(sa[i] + (sb[i] - sa[i]) * r for i in range(3))
                break
    # 区間実現率補正: 序盤は先行ボーナスで基準より速く、上がりは詰まり・坂・
    # 圧力ペナルティで基準を下回るため、実現時計が実勢に合うよう区間別に補正する
    late_factor = 1.05 - max(0.0, min(1.0, (d - 1600.0) / 1400.0)) * 0.04
    factors = (0.99, 1.01, late_factor)
    return tuple(sp[i] * PROFILE_SCALE * factors[i] for i in range(3))


def _parse_course_key(course_key):
    """コースキー（例: 阪神_芝_1600 / 中山_ダート_1200）から (馬場, 距離) を得る。"""
    if not course_key:
        return None, None
    surface = "ダート" if "ダート" in course_key else ("芝" if "芝" in course_key else None)
    m = re.search(r"(\d{3,4})(?:_|$)", course_key)
    return surface, (int(m.group(1)) if m else None)


class _Sim:
    """単一の物理モデル。集計1000回も代表試行・シナリオもこの one_run を使う。

    10m刻み相当（DT=0.5秒）の連続シミュレーション:
    レーン物理（内志向・直線での進路探し）・詰まり・坂・squeeze・脚質・切れ味を維持。
    速度 = 区間基準速度（較正表）× 馬ごとの係数。
    """

    def __init__(self, horses, distance, surface, first_corner_m, squeeze,
                 hills=None, straight_m=None):
        self.horses = horses
        self.n = len(horses)
        self.dist_total = float(distance)
        self.first_corner = first_corner_m if first_corner_m else 350.0
        self.squeeze = squeeze
        self.hills = hills or []
        self.straight = straight_m if straight_m else distance * 0.25
        self.seg = _segment_speeds(surface, distance)
        front_n = sum(1 for h in horses if h["front_idx"] > 0.6)
        self.pressure = max(0.0, front_n - 2) * 0.003
        self.ability = [h["ability"] for h in horses]
        self.sharp = [h["sharp"] for h in horses]
        self.front = [h["front_idx"] for h in horses]
        self.waku = [h["waku"] for h in horses]

    def one_run(self, rng, record=False):
        n, total = self.n, self.dist_total
        seg_early, seg_mid, seg_late = self.seg
        pressure = self.pressure
        base = [1.0 + self.ability[i] * 0.0035 + rng.gauss(0, 0.011)
                for i in range(n)]
        dist = [0.0] * n
        lat = [(self.waku[i] - 4.5) * 2.0 + rng.uniform(-1, 1) for i in range(n)]
        lat_jit = [rng.uniform(-1.5, 1.5) for i in range(n)]
        evade = [0.0] * n
        spd = [seg_early] * n
        blocked = [0] * n
        finished = {}        # index -> ゴール時刻（補間済み）
        finish_step = {}     # index -> ゴールしたステップ（小数）
        t_last3f = [None] * n
        last3f_start = total - 600.0
        t1000 = None
        frames, frame_times = [], []
        t = 0.0
        step = 0
        max_steps = int(total / (10.0 * DT)) + 400
        while len(finished) < n and step < max_steps:
            # 距離順（先頭から）。詰まり判定は近傍のみ見る
            order = sorted(range(n), key=lambda i: -dist[i])
            pos_in_order = {idx: k for k, idx in enumerate(order)}
            new_spd = list(spd)
            for i in range(n):
                if i in finished:
                    continue
                d = dist[i]
                rem = total - d
                if rem <= 600.0:
                    v = seg_late * base[i] * (
                        1.0 + self.sharp[i] * 0.010 - pressure * self.front[i])
                elif d < 1000.0:
                    w = 1.0 - (d / 1000.0) * 0.5
                    v = seg_early * base[i] * (
                        1.0 + (self.front[i] - 0.5) * 0.055 * w)
                    if d < self.first_corner and self.waku[i] >= 6 \
                            and self.front[i] > 0.55:
                        v *= 1.0 - 0.005 * self.squeeze
                else:
                    v = seg_mid * base[i] * (1.0 - pressure * self.front[i] * 0.5)
                if self.hills:
                    grad = (_elev_height(max(0.0, rem - 10.0), self.hills)
                            - _elev_height(rem, self.hills)) / 10.0
                    v *= 1.0 - 2.5 * grad  # 坂係数（較正時に見直し: 旧6.0は2%勾配で12%減速と過大だった）
                # 前の馬に詰まったら減速（壁）。詰まりが続くと内/外へ進路を探す
                front = None
                k = pos_in_order[i]
                for j in order[max(0, k - 6):k]:
                    gap = dist[j] - d
                    if 0 < gap < 7.0 and abs(lat[j] - lat[i]) < 3.5:
                        if front is None or gap < front[0]:
                            front = (gap, j)
                if front is not None:
                    v = min(v, spd[front[1]])
                    blocked[i] += 1
                    if blocked[i] >= 3:
                        inward_free = True
                        for j in order[max(0, k - 6):k + 7]:
                            if j != i and 0 < dist[j] - d < 9.0 and \
                                    abs((lat[i] - 4.5) - lat[j]) < 3.5:
                                inward_free = False
                                break
                        evade[i] = -4.5 if inward_free else 4.5
                        blocked[i] = 0
                else:
                    blocked[i] = 0
                    evade[i] *= 0.97
                v *= 1.0 + rng.gauss(0, 0.004)
                new_spd[i] = v
            spd = new_spd
            for i in range(n):
                if i in finished:
                    continue
                prev = dist[i]
                dist[i] += spd[i] * DT
                if dist[i] < total - self.straight:
                    base_want = -8.0 + (1.0 - self.front[i]) * 2.0 + lat_jit[i]
                elif self.front[i] > 0.55:
                    base_want = -6.5 + lat_jit[i]
                else:
                    base_want = -1.0 + (1.0 - self.front[i]) * 6.0 + lat_jit[i]
                want = max(-9.0, min(9.0, base_want + evade[i]))
                dl = want - lat[i]
                lat[i] += max(-0.35, min(0.35, dl))
                if t_last3f[i] is None and dist[i] >= last3f_start:
                    frac = (last3f_start - prev) / max(dist[i] - prev, 1e-9)
                    t_last3f[i] = t + DT * min(max(frac, 0.0), 1.0)
                if dist[i] >= total:
                    frac = (total - prev) / max(dist[i] - prev, 1e-9)
                    finished[i] = t + DT * frac
                    finish_step[i] = step + frac
            if t1000 is None:
                lead = max(range(n), key=lambda i: dist[i])
                if dist[lead] >= 1000.0:
                    over = dist[lead] - 1000.0
                    t1000 = t + DT - over / max(spd[lead], 1e-9)
            t += DT
            step += 1
            if record and (step % 2 == 0 or len(finished) == n):
                frames.append([[round(min(dist[i], total), 1), round(lat[i], 1)]
                               for i in range(n)])
                frame_times.append(round(t, 2))
        order_idx = sorted(finished, key=lambda i: finished[i])
        finish_order = [self.horses[i]["no"] for i in order_idx]
        last3f = {self.horses[i]["no"]: round(finished[i] - t_last3f[i], 1)
                  for i in order_idx if t_last3f[i] is not None}
        race_times = {
            "total": round(finished[order_idx[0]], 1),
            "pass1000": round(t1000, 1) if t1000 is not None else None,
            "winner_last3f": last3f.get(finish_order[0]),
        }
        win_frame = finish_step[order_idx[0]] / 2.0
        return {
            "finish_order": finish_order, "last3f": last3f,
            "race_times": race_times, "win_frame": win_frame,
            "frames": frames, "times": frame_times,
        }


def _run_all(sim):
    """集計1000回。着順・勝率・複勝率・期待着順を同一物理モデルから出す。

    代表試行・シナリオはこの1000回の中から選び、同シード再実行でフレームを得る。
    """
    wins = {h["no"]: 0 for h in sim.horses}
    top3 = {h["no"]: 0 for h in sim.horses}
    rank_sum = {h["no"]: 0.0 for h in sim.horses}
    trials = []  # (seed, finish_order)
    for s in range(N_RUNS):
        seed = SEED + s
        res = sim.one_run(random.Random(seed))
        fo = res["finish_order"]
        trials.append((seed, fo))
        for i, no in enumerate(fo):
            rank_sum[no] += i + 1
        wins[fo[0]] += 1
        for no in fo[:3]:
            top3[no] += 1
    exp_rank = {h["no"]: rank_sum[h["no"]] / N_RUNS for h in sim.horses}
    return wins, top3, exp_rank, trials


def _pick_trial(trials, exp_rank, target_no=None):
    """期待着順に最も近い試行のシードを返す。target_no 指定時はその馬が勝った試行から。"""
    best_seed, best_score = None, None
    for seed, fo in trials:
        if target_no is not None and fo[0] != target_no:
            continue
        score = sum(abs((i + 1) - exp_rank[no]) for i, no in enumerate(fo))
        if best_score is None or score < best_score:
            best_seed, best_score = seed, score
    return best_seed


def _trajectory(sim, trials, exp_rank, win_rates):
    """集計1000回から代表試行と勝ち馬シナリオを選び、フレーム付きで再実行する。"""
    rep_seed = _pick_trial(trials, exp_rank)
    rep = sim.one_run(random.Random(rep_seed), record=True)
    scenarios = {}
    cands = sorted((no for no, r in win_rates.items() if r >= 0.05),
                   key=lambda no: -win_rates[no])
    for target in cands:
        if target == rep["finish_order"][0] or len(scenarios) >= 4:
            continue
        seed = _pick_trial(trials, exp_rank, target_no=target)
        if seed is None:
            continue
        sc = sim.one_run(random.Random(seed), record=True)
        scenarios[target] = {
            "frames": sc["frames"], "times": sc["times"],
            "win_frame": sc["win_frame"], "finish_order": sc["finish_order"],
            "last3f": sc["last3f"], "race_times": sc["race_times"],
        }
    hills = sim.hills
    elev_profile = []
    d = 0.0
    while d <= sim.dist_total:
        elev_profile.append([round(d, 1),
                             round(_elev_height(sim.dist_total - d, hills), 2)])
        d += 25.0
    if elev_profile[-1][0] < sim.dist_total:
        elev_profile.append([sim.dist_total,
                             round(_elev_height(0.0, hills), 2)])
    heights = [p[1] for p in elev_profile]
    elev_diff = round(max(heights) - min(heights), 1) if heights else 0.0
    for sc in scenarios.values():
        sc["elev_profile"] = elev_profile
        sc["elev_diff_m"] = elev_diff
        sc["hills"] = hills
    return {
        "distance": sim.dist_total,
        "horses": [{"no": h["no"], "name": h["name"], "waku": h["waku"]}
                   for h in sim.horses],
        "frames": rep["frames"],
        "times": rep["times"],
        "win_frame": rep["win_frame"],
        "finish_order": rep["finish_order"],
        "last3f": rep["last3f"],
        "race_times": rep["race_times"],
        "scenarios": scenarios,
        "frame_step_m": round(2 * DT * sim.seg[1], 1),
        "hills": hills,
        "elev_profile": elev_profile,
        "elev_diff_m": elev_diff,
    }


def _ana_flag(sim_top1_no, prediction, summary_rows, candidate_prediction,
              name_to_no):
    """穴フラグ: シミュ1位が公式・勝率・候補いずれの上位4頭にも入っていない。"""
    top4_sets = []
    top4_sets.append({p["馬番"] for p in
                      sorted(prediction, key=lambda p: -p["win_prob"])[:4]})
    if summary_rows:
        top = sorted(summary_rows,
                     key=lambda r: -(r.get("補正後指数") or 0))[:4]
        top4_sets.append({name_to_no[r["馬名"]] for r in top
                          if r["馬名"] in name_to_no})
    cand_horses = (candidate_prediction or {}).get("horses") or []
    if cand_horses:
        top4_sets.append({h["馬番"] for h in cand_horses
                          if h.get("候補順位", 99) <= 4})
    if all(sim_top1_no not in s for s in top4_sets):
        return True
    return False


def build_simulation(prediction, horse_data, rawdata, race_name,
                     summary_rows=None, candidate_prediction=None):
    """シミュレーション版の記録ブロックを返す。入力不足・失敗時は None。

    prediction: [{馬番, 馬名, class_score, win_prob, ...}]
    horse_data: [{馬番, 馬名, 枠番, 脚質, 脚質前方率, ...}]
    rawdata:    {馬名: {前走: str, 前々走: str, ...}}（過去走テキスト）
    """
    try:
        if not prediction or not horse_data:
            return None
        horses = _build_horses(prediction, horse_data, rawdata or {})
        if not horses:
            return None
        courses = _load_geometry()
        course_key = _resolve_course_key(race_name, candidate_prediction)
        course = courses.get(course_key) if course_key else None
        squeeze = _squeeze_factor(course)

        surface_key, dist_key = _parse_course_key(course_key)
        distance = (course or {}).get("distance_m") or dist_key or 2000
        surface = (course or {}).get("surface") or surface_key or "芝"
        has_geometry = bool(course and course.get("lap_m")
                            and course.get("final_straight_m")
                            and course.get("distance_m"))
        sim = _Sim(
            horses, distance, surface,
            (course or {}).get("start_to_first_corner_m"), squeeze,
            hills=_hills_for_trajectory(course, distance) if has_geometry else [],
            straight_m=(course or {}).get("final_straight_m"))
        wins, top3, exp_rank, trials = _run_all(sim)
        table = sorted(horses, key=lambda h: -wins[h["no"]])
        sim_rows = [{
            "no": h["no"], "name": h["name"], "waku": h["waku"],
            "style": h["style"],
            "win_rate": round(wins[h["no"]] / N_RUNS, 4),
            "place_rate": round(top3[h["no"]] / N_RUNS, 4),
            "exp_rank": round(exp_rank[h["no"]], 2),
            "win_prob_model": h["win_prob"],
        } for h in table]

        name_to_no = {p["馬名"]: p["馬番"] for p in prediction}
        top1 = sim_rows[0]
        ana = _ana_flag(top1["no"], prediction, summary_rows,
                        candidate_prediction, name_to_no)

        trajectory = None
        if has_geometry:
            trajectory = _trajectory(
                sim, trials, exp_rank,
                win_rates={no: wins[no] / N_RUNS for no in wins})
            trajectory["lap_m"] = course["lap_m"]
            trajectory["final_straight_m"] = course["final_straight_m"]
            trajectory["direction"] = course.get("direction", "left")
            trajectory["venue"] = course.get("venue", "")
            trajectory["surface"] = course.get("surface", "")

        return {
            "n_runs": N_RUNS,
            "course_key": course_key,
            "squeeze_factor": round(squeeze, 3),
            "horses": sim_rows,
            "ana_flag": ({"no": top1["no"], "name": top1["name"]}
                         if ana else None),
            "trajectory": trajectory,
        }
    except Exception:
        return None
