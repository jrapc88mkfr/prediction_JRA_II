# -*- coding: utf-8 -*-
"""シミュレーション版（D版）— 並行記録専用モジュール。

公式予想（prediction）・補正後指数・変更候補版には一切影響しない。
2026-11-29 のジャパンC試走で凍結したプロトタイプ（sim_proto / sim_traj）と
同じパラメータ・同じ計算手順のまま、予想生成パイプラインに組み込めるよう
関数化したもの。パラメータの再調整はしない（検証は未来のレースで行う）。

提供するもの:
- build_simulation(): 1000回モンテカルロの集計（勝率・複勝率・期待着順）、
  穴フラグ（シミュ1位が他版すべての上位4頭に入っていない場合）、
  可視化用の代表試行の連続軌跡（10m刻み・代表1本）。
- コース形状は course_geometry.json（同ディレクトリ）から解決する。
  ジオメトリ未収録のコースでは squeeze 係数 1.0（従来挙動）となり、
  軌跡データは付けない（集計表のみ）。
"""
import json
import os
import random
import re
import statistics

# ---- 凍結パラメータ（2026-11-29 試走版のまま変更しない） ----
N_RUNS = 1000
SEED = 20261129
TRAJ_SEEDS = 40            # 代表試行の候補本数（sim_traj と同じ）
STEP_M = 10.0              # 軌跡の刻み
BASE_SPEED = 16.55         # 軌跡の時計換算（m/s、試走版のまま）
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


def _aggregate(horses, squeeze):
    """1000回モンテカルロ（sim_proto の集計と同一手順・同一シード）。"""
    rng = random.Random(SEED)
    wins = {h["no"]: 0 for h in horses}
    top3 = {h["no"]: 0 for h in horses}
    rank_sum = {h["no"]: 0.0 for h in horses}
    for _ in range(N_RUNS):
        state = {}
        for h in horses:
            want = h["front_idx"] + rng.gauss(0, 0.10)
            loss = 0.0
            if h["waku"] >= 6 and want > 0.55:
                if rng.random() < 0.55:
                    loss += (h["waku"] - 5) * 0.30 * squeeze * rng.uniform(0.6, 1.4)
                else:
                    want -= 0.18 * squeeze * rng.uniform(0.5, 1.5)
            state[h["no"]] = {"want": want, "loss": loss, "h": h}
        order1 = sorted(state.values(), key=lambda s: -s["want"])
        pos = {s["h"]["no"]: i + 1 for i, s in enumerate(order1)}
        front_n = sum(1 for h in horses if h["front_idx"] > 0.6)
        pressure = max(0.0, (front_n - 2)) * 0.10 + rng.gauss(0, 0.05)
        scored = []
        for h in horses:
            s = state[h["no"]]
            frontness = 1 - (pos[h["no"]] - 1) / max(1, len(horses) - 1)
            pace_dmg = pressure * frontness * rng.uniform(0.7, 1.3)
            score = (h["ability"] * 0.50
                     + h["sharp"] * 0.45 * (1 - pace_dmg * 0.4)
                     - s["loss"] * 0.35
                     - pace_dmg * 0.9
                     + rng.gauss(0, 0.85))
            scored.append((score, h["no"]))
        scored.sort(reverse=True)
        finish = [no for _, no in scored]
        for i, no in enumerate(finish):
            rank_sum[no] += i + 1
        wins[finish[0]] += 1
        for no in finish[:3]:
            top3[no] += 1
    exp_rank = {h["no"]: rank_sum[h["no"]] / N_RUNS for h in horses}
    return wins, top3, exp_rank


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


def _trajectory(horses, exp_rank, distance, first_corner_m, squeeze, hills=None,
                straight_m=None, win_rates=None):
    """代表試行の連続軌跡（sim_traj の一般化）。
    first_corner_m までは外枠ロス、残り600mからは切れ味勝負。"""
    dist_total = float(distance)
    nstep = int(dist_total / STEP_M)
    first_corner = first_corner_m if first_corner_m else 350.0

    def one_run(rng):
        base = {}
        for h in horses:
            base[h["no"]] = 1.0 + (h["ability"] * 0.5) * 0.012 + rng.gauss(0, 0.006)
        front_n = sum(1 for h in horses if h["front_idx"] > 0.6)
        pressure = max(0.0, front_n - 2) * 0.010
        dist = {h["no"]: 0.0 for h in horses}
        # レーン（横位置）: スタートは枠順の位置（外枠ほど外）から。
        # 逃げ・先行馬は内へ切れ込んでコースロスを避け、後方馬は外めを回る。
        lat = {h["no"]: (h["waku"] - 4.5) * 2.0 + rng.uniform(-1, 1)
               for h in horses}
        # 希望レーンの考え方（競馬の原則）:
        #  4コーナーまでは内がコースロスなし → 全馬が内志向（先行馬ほど内寄り）。
        #  直線に入ると、差し馬は荒れた内を避けて外へ進路を求める（先行馬は内をキープ）。
        lat_jit = {h["no"]: rng.uniform(-1.5, 1.5) for h in horses}
        lat_want = {h["no"]: 0.0 for h in horses}
        evade = {h["no"]: 0.0 for h in horses}
        straight = straight_m if straight_m else distance * 0.25
        spd = {h["no"]: 1.0 for h in horses}
        blocked = {h["no"]: 0 for h in horses}
        frames, frame_times = [], []
        finished = {}
        finish_elapsed = {}
        t1000 = None
        elapsed = {h["no"]: 0.0 for h in horses}
        t_last3f = {}
        last3f_start = dist_total - 600
        for t in range(nstep + 60):
            frac = {no: dist[no] / dist_total for no in dist}
            for h in horses:
                no = h["no"]
                if no in finished:
                    continue
                f = frac[no]
                v = base[no]
                if f < 1000 / dist_total:
                    w = 1.0 - (f / (1000 / dist_total)) * 0.5
                    v *= 1.0 + (h["front_idx"] - 0.5) * 0.10 * w
                    if dist[no] < first_corner and h["waku"] >= 6 \
                            and h["front_idx"] > 0.55:
                        v *= 1.0 - 0.005 * squeeze
                elif f > last3f_start / dist_total:
                    v *= 1.0 + h["sharp"] * 0.016 - pressure * h["front_idx"]
                else:
                    v *= 1.0 - pressure * h["front_idx"] * 0.5
                if hills:
                    rem = dist_total - dist[no]
                    h_here = _elev_height(rem, hills)
                    h_next = _elev_height(max(0.0, rem - STEP_M), hills)
                    grad = (h_next - h_here) / STEP_M  # 上りが正
                    v *= 1.0 - 6.0 * grad  # 坂係数（事前登録値・変更しない）
                # 前の馬に詰まったら減速（壁）。詰まりが続くと内/外へ進路を探す
                front = None
                for o in horses:
                    if o["no"] == no or o["no"] in finished:
                        continue
                    gap = dist[o["no"]] - dist[no]
                    if 0 < gap < 7.0 and abs(lat[o["no"]] - lat[no]) < 3.5:
                        if front is None or gap < front[0]:
                            front = (gap, o["no"])
                if front is not None:
                    v = min(v, spd[front[1]])
                    blocked[no] += 1
                    if blocked[no] >= 3:
                        inward_free = all(
                            not (0 < dist[o["no"]] - dist[no] < 9.0
                                 and abs((lat[no] - 4.5) - lat[o["no"]]) < 3.5)
                            for o in horses if o["no"] != no)
                        evade[no] = (-4.5 if inward_free else 4.5)
                        blocked[no] = 0
                else:
                    blocked[no] = 0
                    evade[no] *= 0.97  # 詰まりが解ければ元の希望レーンへ戻る
                if dist[no] < dist_total - straight:
                    base_want = -8.0 + (1.0 - h["front_idx"]) * 2.0 + lat_jit[no]
                elif h["front_idx"] > 0.55:
                    base_want = -6.5 + lat_jit[no]
                else:
                    base_want = -1.0 + (1.0 - h["front_idx"]) * 6.0 + lat_jit[no]
                lat_want[no] = max(-9.0, min(9.0, base_want + evade[no]))
                v *= 1.0 + rng.gauss(0, 0.004)
                spd[no] = v
                prev_dist = dist[no]
                dist[no] += STEP_M * v
                # レーンは少しずつ希望位置へ寄る（切れ込み・進路変更の表現）
                dl = lat_want[no] - lat[no]
                lat[no] += max(-0.35, min(0.35, dl))
                elapsed[no] += (STEP_M / BASE_SPEED) / v
                if no not in t_last3f and dist[no] >= last3f_start:
                    t_last3f[no] = elapsed[no]
                if dist[no] >= dist_total and no not in finished:
                    xfrac = (dist_total - prev_dist) / (STEP_M * v)
                    finished[no] = t + xfrac
                    finish_elapsed[no] = elapsed[no] - max(
                        0.0, dist[no] - dist_total) / (BASE_SPEED * v)
                    if no not in t_last3f:
                        t_last3f[no] = elapsed[no]
            if t1000 is None:
                lead_no = max(dist, key=lambda no: dist[no])
                if dist[lead_no] >= 1000.0:
                    t1000 = elapsed[lead_no] - max(
                        0.0, dist[lead_no] - 1000.0) / (BASE_SPEED * spd[lead_no])
            if t % 2 == 0 or len(finished) == len(horses):
                order = sorted(dist, key=lambda no: -dist[no])
                rank = {no: i for i, no in enumerate(order)}
                frames.append([[round(min(dist[h["no"]], dist_total), 1),
                                round(lat[h["no"]], 1)]
                               for h in horses])
                frame_times.append(round(elapsed[order[0]], 2))
            if len(finished) == len(horses):
                break
        finish_order = [no for no, _ in
                        sorted(finished.items(), key=lambda kv: kv[1])]
        dist_score = sum(abs((i + 1) - exp_rank[no])
                         for i, no in enumerate(finish_order))
        last3f = {no: round(elapsed[no] - t_last3f[no], 1)
                  for no in finish_order if no in t_last3f}
        win_frame = finished[finish_order[0]] / 2.0
        race_times = {
            "total": round(finish_elapsed[finish_order[0]], 1),
            "pass1000": round(t1000, 1) if t1000 is not None else None,
            "winner_last3f": last3f.get(finish_order[0]),
        }
        return (dist_score, frames, finish_order, last3f, frame_times,
                win_frame, race_times)

    best = None
    for seed in range(TRAJ_SEEDS):
        rng = random.Random(1000 + seed)
        res = one_run(rng)
        if best is None or res[0] < best[0]:
            best = res
    (_, frames, finish_order, last3f, frame_times, win_frame,
     race_times) = best

    # 勝ち馬シナリオ: 集計勝率5%以上の馬について、その馬が勝つ試行も探す
    scenarios = {}
    if win_rates:
        cands = sorted((no for no, r in win_rates.items() if r >= 0.05),
                       key=lambda no: -win_rates[no])
        for ci, target in enumerate(cands):
            if target == finish_order[0] or len(scenarios) >= 4:
                continue
            sbest = None
            for i in range(150):
                rng = random.Random(5000 + ci * 1000 + i)
                res = one_run(rng)
                if res[2][0] == target and (sbest is None or res[0] < sbest[0]):
                    sbest = res
            if sbest is not None:
                scenarios[target] = {
                    "frames": sbest[1], "times": sbest[4],
                    "win_frame": sbest[5], "finish_order": sbest[2],
                    "last3f": sbest[3], "race_times": sbest[6],
                }
    hills = hills or []
    step = 25.0
    elev_profile = []
    d = 0.0
    while d <= dist_total:
        elev_profile.append([round(d, 1),
                             round(_elev_height(dist_total - d, hills), 2)])
        d += step
    if elev_profile[-1][0] < dist_total:
        elev_profile.append([dist_total,
                             round(_elev_height(0.0, hills), 2)])
    heights = [p[1] for p in elev_profile]
    for sc in scenarios.values():
        sc["elev_profile"] = elev_profile
        sc["elev_diff_m"] = round(max(heights) - min(heights), 1) if heights else 0.0
        sc["hills"] = hills
    return {
        "distance": dist_total,
        "horses": [{"no": h["no"], "name": h["name"], "waku": h["waku"]}
                   for h in horses],
        "frames": frames,
        "times": frame_times,
        "win_frame": win_frame,
        "finish_order": finish_order,
        "last3f": last3f,
        "race_times": race_times,
        "scenarios": scenarios,
        "frame_step_m": STEP_M * 2,
        "hills": hills,
        "elev_profile": elev_profile,
        "elev_diff_m": round(max(heights) - min(heights), 1) if heights else 0.0,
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

        wins, top3, exp_rank = _aggregate(horses, squeeze)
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
        if course and course.get("lap_m") and course.get("final_straight_m") \
                and course.get("distance_m"):
            trajectory = _trajectory(
                horses, exp_rank, course["distance_m"],
                course.get("start_to_first_corner_m"), squeeze,
                hills=_hills_for_trajectory(course, course["distance_m"]),
                straight_m=course.get("final_straight_m"),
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
