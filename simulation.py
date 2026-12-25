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

2026-12-13 脚質再現性修正（テスト項目6-7）: 勝ち馬が1000m地点で1番手の割合が
79〜94%（実績は4コーナーで14%、パケット35レース）とスペックアウトしていたため、
(1) front_idx から目標位置（先頭からの目標距離）を決め、序盤〜中盤は目標より
前なら控え、後ろなら押し上げる位置制御、(2) 目標より前で運んだ分・競り合った分を
上がり区間の速度低下として返すエネルギーコスト、を導入した。
「前に行く＝純粋に有利」を解消し、脚質通りの位置取りと差し・追い込みの再現を狙う。

2026-12-13 脚質シェア偏り修正（演算6 Fail修正）: 13レース検証で sim 勝率シェアが
逃23.5/先19.3/差46.5/追8.8% と差しに偏った（ベンチマーク: パケット35レースの
勝ち馬脚質は不明4件を除く31件で逃11・先11・差8・追1 = 35.5/35.5/25.8/3.2%）。
主因は上がり区間の脚質関連ペナルティの三重計上と、エネルギーコストの上限張り付き
（詳細は脚質再現性パラメータのコメント）。脚質差・切れ味・fade の係数を弱め、
エネルギーコストを実効域へ再スケールし、上がり基準速度の絶対水準を再較正した。
あわせて目標位置の試行間ばらつきを広げた（トップ勝率過集中の緩和、別変更）。
勝ち馬個体へのフィッティングはしていない。判定は次の20レースで行う。

2026-12-13 脚質再現性・第2修正（テスト項目6-7残Fail対応）: 脚質シェア是正後の
再判定でも勝ち馬が4コーナーで1番手の割合は53.8%（実績14.3%、パケット35レース）と
高く、「直線入口で先頭の馬がそのまま押し切る」試行が多すぎた。原因は上がり区間の
減速が脚質ラベル（front_idx）への課金になっており、実際に先頭で風を受け・目標に
される馬の固有コスト（先頭露出）が無かったこと、および直線で初めて決まる
進路・仕掛けの不確実性が無く、4コーナー時点の順位がそのまま着順に直結していたこと。
修正は課金の再配分であり総量の追加ではない: 脚質差係数0.020→0.005、fadeの
front_idx係数0.03→0.01に弱め、代わりに先頭（先頭との差0.5m以内）の馬にだけ
残り距離に応じて最大2.5%の露出減速を課す（好位の逃げ・先行馬は課金されず、
差し馬が先頭に立った場合も課金される）。あわせて直線入口から効く直線フォーム
ノイズ（SD1.8%、直線入口で0→ゴールで最大にランプ）を加えた。脚質シェアを
壊さず4コーナー1番手割合を実績方向へ下げることが目的で、係数は物理・行動の
水準から置き、勝ち馬個体には合わせていない。判定は次の20レースで行う。

2026-12-13 ability係数再較正（演算6故障修正、ユーザー承認済み）:
今週3レース検証で、ability係数0.0025/zが構造的に小さすぎることが分かった
（class_score±2zでも速度±0.5%しか変わらず、ノイズ合計数%とsharp係数
0.025/z＝abilityの10倍に埋もれる。sim勝率とclass_scoreの順位相関は
阪神JF0.34・カペラS0.29）。保存済み13レース（主判定）＋今週3レース
（確認）で候補0.0025/0.005/0.0075/0.01/0.0125/0.015を同一シード・
各1000回で比較し、テスト項目6-1〜6-8のANDで選んだ。0.005はPass項目を
全て維持したまま相関0.512→0.609・勝ち馬sim順位平均6.23→6.08位へ改善し、
6-5も6/13を維持した。0.0075以上は6-5が5/13へ低下し6-7も悪化、
0.0125以上は6-8方向も崩れたため採用しない。sharp係数は分けて感度検証し
（0.015/0.02/0.03）、弱めると6-5・6-7が悪化、強めると集中が増すため
0.025を維持（ability:sharp比は1:10→1:5）。残Failは6-6暫定・6-7で不変。
判定は次の20レースで行う。

2026-12-20 ability・sharp中候補採用（ユーザー決定・効果が上がる方を先に）:
ability 0.0025→0.005、sharp 0.025→0.0375。根拠: 実データ38レースでMペース
16Rは勝ち馬4C後ろ1/3から0勝、後方かつsharp<=0は0/41勝。保存入力16R試算で
Fail数（6-1〜6-8）4→3（6-8がPass転じ）、切れ味なし差追の勝ちシェア
8.0%→5.4%。強候補（0.0075/0.05）はtop1最大52.4%の過集中で不採用。
ペース代理指標は記録のみ（全距離、sim接続は後回し・効果切り分けのため）。
判定は事前登録し次の20レースで継続/撤回（README参照）。

2026-12-22 演算3・演算6欠陥修正（ユーザー決定・シャドウではなく本番修正）:
A 区間再配分（序盤0.99->1.01、上がり1.12->1.09）+
B 道中ドラフト/先頭風圧。あわせて想定ペースはsim分布に一本化する
（reporting.py / JRA_read_next.py）。ability0.005/sharp0.0375は不変。
判定は事前登録し、アップロード後の未来平地20Rで継続/撤回を決める。

判定基準の整理（2026-12-13、コード変更なし）:
- 6-4 先行偏り: 比較対象は13レース実績（逃げ勝ち2/13=15.4%）ではなく、
  パケット35レースの勝ち馬脚質ベンチマーク（不明4件を除く31件で逃35.5%）を
  正とする。13レース実績は二項分布の標準偏差が約13ptあり、スペック10ptでは
  完全なモデルでも約4〜6割が偶然Failするうえ、不明2件の分母の扱いも
  ベンチマーク（不明除外）と不一致だった。脚質シェアは母集団分布との比較であり、
  標本の大きいベンチマークが妥当。13レース実績は参考値として併記する。
- 6-6 穴フラグ: 定義はコード定義「シミュ1位が公式・勝率計算版・変更候補版
  いずれの上位4頭にも入っていない場合」を正とする（保存JSONの ana_flag と同一）。
  過去レポートの「勝率・候補の上位4頭外」は別定義であり混用しない。
  フラグ発生は約2割のレースのため、正式判定はフラグ累計20件到達時とし、
  それ未満は暫定判定（複勝率の信頼区間が広く、20レース判定時点では
  フラグ約4件で1件の差が25ptになるため）。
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


def _load_geometry_doc():
    try:
        with open(_GEOMETRY_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _load_geometry():
    return _load_geometry_doc().get("courses", {})


# 内回り/外回りの既定対応（JRA公式発走距離。両方ある距離は重賞の通常使用側。
# 既存の距離別ジオメトリ courses に course 指定がある場合はそちらを優先する）
_LOOP_DEFAULT = {
    ("中山", "芝"): {1200: "外回り", 1600: "外回り", 1800: "内回り",
                     2000: "内回り", 2200: "外回り", 2500: "内回り",
                     2600: "外回り", 3200: "外回り", 3600: "内回り",
                     4000: "外回り"},
    ("新潟", "芝"): {1000: "内回り", 1200: "内回り", 1400: "外回り",
                     1600: "外回り", 1800: "内回り", 2000: "外回り",
                     2200: "内回り", 2400: "外回り"},
    ("京都", "芝"): {1100: "内回り", 1200: "内回り", 1400: "外回り",
                     1600: "外回り", 1800: "外回り", 2000: "内回り",
                     2200: "外回り", 2400: "外回り", 3000: "外回り",
                     3200: "外回り"},
    ("阪神", "芝"): {1200: "内回り", 1400: "外回り", 1600: "外回り",
                     1800: "外回り", 2000: "内回り", 2200: "内回り",
                     2400: "外回り", 2600: "外回り", 3000: "内回り",
                     3200: "外回り"},
}
# レース名で内/外が確定するもの（既定と異なる場合のみ）
_LOOP_BY_RACE = {
    "秋華賞": "内回り", "京都2歳ステークス": "内回り",
    "マイルチャンピオンシップ": "外回り", "スワンステークス": "外回り",
    "阪神カップ": "外回り", "セントウルステークス": "内回り",
    "有馬記念": "内回り", "ホープフルステークス": "内回り",
    "ターコイズステークス": "外回り", "新潟記念": "外回り",
}


def _parse_venue_surface_distance(course_key):
    if not course_key:
        return None, None, None
    parts = course_key.split("_")
    venue = parts[0] if parts else None
    surface, distance = _parse_course_key(course_key)
    return venue, surface, distance


def _loop_profile_for(doc, course_key, race_name, exact_course=None):
    """全10場×芝/ダート（内/外別）の1周標高プロファイルを解決する。"""
    profiles = doc.get("loop_profiles", {})
    venue, surface, distance = _parse_venue_surface_distance(course_key)
    if not venue or not surface:
        return None, None
    loop = None
    if exact_course and exact_course.get("course"):
        loop = exact_course["course"]
    elif race_name in _LOOP_BY_RACE:
        loop = _LOOP_BY_RACE[race_name]
    else:
        loop = _LOOP_DEFAULT.get((venue, surface), {}).get(distance)
    candidates = []
    if loop:
        candidates.append(f"{venue}_{surface}_{loop}")
    candidates.append(f"{venue}_{surface}")
    for key in candidates:
        if key in profiles:
            return key, profiles[key]
    return None, None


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


def _hills_for_trajectory(course, dist_total, loop_profile=None,
                          loop_key=None):
    """1周標高プロファイルから坂情報を作る（2026-12-25 全コース修正）。

    旧方式は距離別ジオメトリの hill 1件を三角型に近似し、山頂後に
    標高ゼロへ下る実在しない下りを作っていた（例: 中山残り60mで
    「下り1.4%」表示、実際はゴール後も上り）。新方式は
    course_geometry.json の loop_profiles（JRA公式の全体高低差・
    坂区間・最高/最低地点をアンカーにした1周プロファイル）を
    残り距離の周期関数として使う。loop_profile が無い場合は
    従来の三角型近似へフォールバックする。
    """
    if loop_profile and loop_profile.get("profile_remaining_m"):
        return [{
            "name": loop_key or "コース高低",
            "profile_remaining_m": loop_profile["profile_remaining_m"],
            "lap_m": float(loop_profile["lap_m"]),
            "elev_diff_m": float(loop_profile["elev_diff_m"]),
            "note": loop_profile.get("note", ""),
        }]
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


def _profile_height(remaining, profile, lap_m):
    """残り距離 remaining の標高。1周で周期化し、区間内は線形補間する。"""
    if not profile or not lap_m:
        return 0.0
    r = remaining % lap_m
    pts = profile
    if r <= pts[0][0]:
        return float(pts[0][1])
    for i in range(1, len(pts)):
        if r <= pts[i][0]:
            x0, y0 = float(pts[i - 1][0]), float(pts[i - 1][1])
            x1, y1 = float(pts[i][0]), float(pts[i][1])
            if x1 <= x0:
                return y1
            # 線形補間: 区間勾配=高低差/区間長となり、公式の最大勾配
            # （中山2.24%等）を超えない。滑らかな補間は最大勾配を
            # 平均の1.5倍に膨らませるため使わない。
            t = (r - x0) / (x1 - x0)
            return y0 + (y1 - y0) * t
    return float(pts[-1][1])


def _elev_height(remaining, hills):
    """残り距離 remaining における標高（最低点基準）。"""
    total = 0.0
    for h in hills or []:
        if h.get("profile_remaining_m"):
            total += _profile_height(remaining, h["profile_remaining_m"],
                                     h.get("lap_m"))
            continue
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
PROFILE_SCALE = 1.002
DT = 0.5  # 物理シミュレーションの時間刻み（秒）

# ---- 脚質再現性パラメータ（2026-12-13、テスト項目6-7） ----
# 根拠は行動・物理であり、勝ち馬へのフィッティングではない:
# - 隊列の縦の広がりは重賞で概ね25〜40m（10〜16馬身）。目標位置は
#   front_idx=1（純逃げ）で先頭、0（純追込）で隊列最後方付近になるよう線形に置く。
#   先行（front_idx~0.65）は先頭から約12m（約5馬身）、差し（~0.35）は約22m後方。
# - 位置制御ゲイン: 目標から10mずれたら速度を約6%補正する。巡航速度の個体差で
#   隊列が40m以上に伸びるのを防ぎ、騎手が位置を整える行動を再現する強さ（上限±10%）。
# - エネルギーコスト: 目標より前で運ぶほど・競り合うほど・序盤に速く運ぶほど消耗し、
#   上がり区間で速度が落ちる。直線では前で運んだ馬ほど残り距離に応じて失速する。
#   逃げ馬同士が並んで競り合う場合も消耗が増える。
#
# 2026-12-13 脚質シェア偏り修正の根拠（物理・行動較正。勝ち馬個体には合わせない）:
# - ベンチマークはパケット35レースの勝ち馬脚質分布（不明4件を除く31件:
#   逃11・先11・差8・追1 = 35.5/35.5/25.8/3.2%）。修正前の sim シェア
#   （13レース平均 逃23.5/先19.3/差46.5/追8.8%）は差しが実績分布の約1.8倍だった。
# - 過去走上がり3Fの平均は脚質別に 逃35.55・先35.42・差35.00・追34.94秒
#   （horse_data のある13レース）。逃−差の差は0.55秒＝速度換算約1.6%にすぎないのに、
#   修正前モデルは上がり区間で逃−差に約7.8%の速度差を課していた
#   （脚質差係数3.6%＋切れ味1.9%＋fade2.3%）。切れ味（sharp）は過去上がりそのもので
#   脚質の上がり差を既に含むため、脚質差・fade との三重計上になっていた。
#   よって脚質差係数 0.070→0.020、fade 係数 0.09→0.03、切れ味 0.035→0.025 に弱めた。
#   修正後の逃−差の上がり速度差は脚質差1.0%＋切れ味1.4%＋fade0.7%＋エネルギー約1.6%
#   ＝約4.7%で、目標位置の優位（逃−差で約19m、600m換算約3%）と釣り合う水準。
#   切れ味0.025は、上がり平均のレース内SD約0.92秒（速度換算約2.6%/1z）に近い値。
# - エネルギーコストは上限張り付きで差別化できていなかった: exert の実測平均は
#   脚質別39〜66（マイルCS）なのに上限到達は exert=15（0.09/0.006）で、
#   全馬が一律−9%の定数になっていた。ENERGY_K を 0.006→0.0007 に再スケールし、
#   exert~50で約3.5%、脚質差（逃・先~62〜66 vs 差~39）で約1.6%の速度差が付く
#   実効域にした。上限 ENERGY_MAX は 0.09→0.06（安全弁。実効域では通常到達しない）。
# - 上がり基準速度の絶対水準（_segment_speeds の late_factor 1.21→1.12）は、
#   エネルギー定数−9%→約−3.5%と fade 減で上がりが速くなる分を相殺し、
#   勝ち時計・上がり3Fの時計較正（項目6-1/6-2）を保つための再較正。
FIELD_SPREAD_M = 44.0     # 隊列の縦の広がりの上限（距離でスケール、目標位置の換算）
CONTROL_GAIN = 0.0060     # 位置制御ゲイン（/m）
CONTROL_MAX = 0.10        # 位置制御の速度補正上限（±10%）
ENERGY_K = 0.0007         # 消耗1単位あたりの上がり速度低下率（2026-12-13再スケール）
# ペース判定（テスト項目6-8）: 先頭馬の後半3F−前半3Fの差で判定する。
# 閾値の根拠: パケット35レースのnetkeiba判定とラップ差の対応
# （H判定5件は差+1.3〜+2.8、S判定14件は大半が差-1.2以下、M判定はその中間）。
PACE_H_DIFF = 1.2   # 後半3F−前半3F がこれ以上ならH（前が速く後半失速）
PACE_S_DIFF = -1.0  # これ以下ならS（前が遅く後半加速）
ENERGY_MAX = 0.06         # 上がり速度低下の上限（6%、安全弁）
ABILITY_K = 0.005         # ability（z(class_score)）1zあたりの速度係数
                          # （2026-12-20中候補採用: 0.0025→0.005。判定は次の20レース）
SHARP_K = 0.0375          # sharp（z(過去上がり3F)反転）1zあたりの直線速度係数
                          # （2026-12-20中候補採用: 0.025→0.0375）

# ---- ペース代理指標（2026-12-20、記録のみ・全距離） ----
# 前方速度代理指標を記録するだけで sim には接続しない（接続は後回し。
# ability・sharp変更と同時に入れると効果の切り分けができないため）。
# 定義: 各馬の前走〜3走前で最初の通過順位1〜2番手だった走の
# (距離-600)÷(走破時計-上がり3F) の最大値。レース指標は上位3頭平均。
_PAST_RUN = re.compile(r"(\d{3,4})m\s+(\d+):(\d+\.\d)[良稍重不]?\s+(\d{2}\.\d)")
_PAST_PASS = re.compile(r"(\d+)(?:-\d+){1,3}\s")


def pace_proxy(rawdata):
    if isinstance(rawdata, list):
        entries = [(r.get("馬名"), r) for r in rawdata if isinstance(r, dict)]
    elif isinstance(rawdata, dict):
        entries = list(rawdata.items())
    else:
        entries = []
    per_horse = {}
    for name, r in entries:
        if not name or not isinstance(r, dict):
            continue
        speeds = []
        for key in ("前走", "前々走", "3走前"):
            v = r.get(key)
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
        if speeds:
            per_horse[name] = round(max(speeds), 3)
    vals = sorted(per_horse.values(), reverse=True)
    value = round(statistics.mean(vals[:3]), 3) if len(vals) >= 3 else None
    return {"value": value, "top3": vals[:3], "n_horses": len(vals),
            "per_horse": per_horse, "applied": False,
            "pace_mu": 0.0, "pace_sd": 0.0, "center": 17.5}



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
    # 圧力ペナルティで基準を下回るため、実現時計が実勢に合うよう区間別に補正する。
    # late_factor は2026-12-13に 1.21→1.12 へ再較正（エネルギーコスト再スケールと
    # fade 減で上がりの絶対速度が上がる分を相殺し、時計較正を保つため）。
    # 【2026-12-22 演算6欠陥修正A: 区間形状の総量保存再配分】
    # 旧 序盤0.99・上がり1.12 は総時計が合っても「序盤が遅く上がりが速い」
    # 形になり、simの後半3F-前半3F中央値-1.86秒（実績+0.3秒）・S寄り分布
    # （6-10暫定Failと同根）を作っていた。序盤1.01・上がり1.09へ速度を
    # 前半へ移す。保存入力平地18R試算: H/M/S 6.1/25.8/68.1 ->
    # A単独19.9/39.0/41.1、ペースBrier0.641->0.537、上がり誤差1.10->0.50s。
    # 強すぎる再配分（1.015/1.075）はBrier悪化のため採用しない。
    # 判定は事前登録し、アップロード後の未来平地20Rで行う（設計18Rは除外）。
    late_factor = 1.09 - max(0.0, min(1.0, (d - 1600.0) / 1400.0)) * 0.04
    factors = (1.01, 1.01, late_factor)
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
        self.pressure = max(0.0, front_n - 2) * 0.006
        self.ability = [h["ability"] for h in horses]
        self.sharp = [h["sharp"] for h in horses]
        self.front = [h["front_idx"] for h in horses]
        self.waku = [h["waku"] for h in horses]

    def one_run(self, rng, record=False):
        n, total = self.n, self.dist_total
        seg_early, seg_mid, seg_late = self.seg
        pressure = self.pressure
        base = [1.0 + self.ability[i] * ABILITY_K + rng.gauss(0, 0.011)
                for i in range(n)]
        # 目標位置（先頭からの目標距離m）: 脚質は傾向であり当日の位置取りは
        # ばらつく（逃げ馬がハナを切れない・差し馬が好位を取る等）ため、
        # 試行ごとに揺らす。2026-12-13に SD 0.07→0.15 へ拡大（別変更:
        # 脚質ラベルと位置の結び付きを緩め、トップ勝率の過集中も緩和する）。
        spread = min(FIELD_SPREAD_M, max(26.0, total * 0.02))
        desired_gap = []
        for i in range(n):
            want = min(1.0, max(0.0, self.front[i] + rng.gauss(0, 0.15)))
            desired_gap.append((1.0 - want) * spread)
        exert = [0.0] * n   # 目標より前で運んだ分の消耗（エネルギーコスト用）
        late_form = [rng.gauss(0, 0.012) for _ in range(n)]  # 上がりの出来のばらつき
        # 直線フォーム: 進路取り・仕掛けの巧拙・直線の馬場の不確実性は直線で
        # 初めて決まるため、直線入口からゴールへランプして効かせる（SD1.8%）。
        # 4コーナー時点の順位がそのまま着順に直結するのを防ぐ（項目6-7）。
        straight_form = [rng.gauss(0, 0.018) for _ in range(n)]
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
        t_lead = {}   # 先頭馬の600m・残り600m地点通過時刻（ペース判定用）
        # ラップ形状記録（項目6-10、2026-12-15追加、記録のみ）:
        # 先頭馬の200m区間通過時刻。区切りはゴールから200m刻みで合わせる
        # （距離が200の倍数でない場合は最初の区間が短くなる。実ラップ表記と同じ）。
        _first_seg = total - 200.0 * int((total - 1) // 200)
        lap_targets = []
        _x = _first_seg
        while _x < total - 1e-9:
            lap_targets.append(_x)
            _x += 200.0
        lap_pass = []   # lap_targets 各地点の先頭馬通過時刻（補間済み）
        pos_at = {}   # 検証用: 1000m地点・4コーナー相当地点の通過順位（テスト項目6-7）
        frames, frame_times = [], []
        t = 0.0
        step = 0
        max_steps = int(total / (10.0 * DT)) + 400
        while len(finished) < n and step < max_steps:
            # 距離順（先頭から）。詰まり判定は近傍のみ見る
            order = sorted(range(n), key=lambda i: -dist[i])
            pos_in_order = {idx: k for k, idx in enumerate(order)}
            lead_d = dist[order[0]] if order else 0.0
            new_spd = list(spd)
            for i in range(n):
                if i in finished:
                    continue
                d = dist[i]
                rem = total - d
                gap = lead_d - d   # 先頭からの距離（m）
                if rem <= 600.0:
                    # 上がり区間: 切れ味 − 圧力 − 前で運んだ分の消耗（エネルギーコスト）
                    energy = min(ENERGY_MAX, ENERGY_K * exert[i])
                    # 直線の失速: 前で運んだ馬ほど残り距離が減るにつれて脚が鈍る
                    # （2026-12-13: fade係数 0.09→0.03、脚質差 0.070→0.020、
                    #   切れ味 0.035→0.025。三重計上の是正。根拠はパラメータ部コメント）
                    # 2026-12-13 第2修正（項目6-7）: 減速の課金を脚質ラベルから
                    # 実際の先頭位置へ再配分する。脚質差 0.020→0.005、fadeの
                    # front_idx係数 0.03→0.01 とし、代わりに先頭の馬にだけ
                    # 先頭露出（風圧を単独で受け、他馬の目標になるコスト）を
                    # 残り距離に応じて最大2.5%課す。好位の逃げ・先行馬は
                    # 課金されず、差し馬が先頭に立っても課金されるため、
                    # 脚質シェアを保ったまま「4C先頭の押し切り」だけを抑える。
                    fade = (0.005 + 0.01 * self.front[i]) * (1.0 - rem / 600.0)
                    exposure = 0.025 * (1.0 - rem / 600.0) if gap <= 0.5 else 0.0
                    straight_w = max(0.0, min(1.0,
                                              (self.straight - rem)
                                              / max(self.straight, 1.0)))
                    v = seg_late * base[i] * (
                        1.0 + self.sharp[i] * SHARP_K + (0.5 - self.front[i]) * 0.005 - pressure * self.front[i] + late_form[i]
                        - energy - fade - exposure + straight_form[i] * straight_w)
                elif d < 1000.0:
                    w = 1.0 - (d / 1000.0) * 0.5
                    v = seg_early * base[i] * (
                        1.0 + (self.front[i] - 0.5) * 0.020 * w)
                    if d < self.first_corner and self.waku[i] >= 6 \
                            and self.front[i] > 0.55:
                        v *= 1.0 - 0.005 * self.squeeze
                else:
                    v = seg_mid * base[i] * (1.0 - pressure * self.front[i] * 0.5)
                if rem > 600.0:
                    # 位置制御: 目標より前なら控え、後ろなら押し上げる。
                    # 上がり区間に近づくにつれて制御を弱め、仕掛けを妨げない。
                    cw = min(1.0, max(0.0, (rem - 600.0) / 400.0))
                    err = gap - desired_gap[i] * (rem / total) ** 1.2
                    adj = max(-CONTROL_MAX, min(CONTROL_MAX, err * CONTROL_GAIN))
                    v *= 1.0 + adj * cw
                    # 消耗の蓄積: 目標より前で運ぶほど、また先頭付近で
                    # 競り合う（3m以内に他馬）ほど消耗が増える
                    over = max(0.0, desired_gap[i] - gap) / spread
                    duel = 0.0
                    if gap <= 4.0:
                        rivals = sum(1 for j in range(n)
                                     if j != i and abs(dist[j] - d) <= 3.0)
                        if rivals:
                            duel = 0.50 * rivals
                    # 序盤に基準速度を超えて運んだ分も消耗になる（ペース負荷）
                    seg_base = seg_early if d < 1000.0 else seg_mid
                    pace_load = max(0.0, v / seg_base - 1.0) * 6.0
                    # 【2026-12-22 演算6欠陥修正B: 道中の先頭風圧+ドラフティング】
                    # 旧モデルは先頭露出が残り600m以内だけで、道中で先頭が
                    # 風を切り後続が風除けで節約する物理が無く、4C先頭が
                    # 勝ちすぎた（6-7: 52.9%、スペック34.3%以下、実績14.3%）。
                    # 課金対象は脚質ラベルではなく実際の位置: 先頭
                    # （gap<=0.5m）は道中から消耗し、2〜14m後方で風除けに
                    # 入った馬は消耗を節約する（exertは0未満にしない）。
                    # 保存入力平地18R試算: B単独で6-7 52.9->42.4%、
                    # A+Bで40.8%、逃げ勝ちシェア36.1->28.2%、top1過集中なし。
                    wind = 0.60 if gap <= 0.5 else 0.0
                    draft = 0.30 if 2.0 <= gap <= 14.0 else 0.0
                    exert[i] = max(0.0, exert[i] +
                                   (over + duel + pace_load + wind - draft) * DT)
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
            lead_d = max(dist)
            for _lbl, _tgt in (("1000", 1000.0), ("4c", total - self.straight)) + tuple(getattr(self, "extra_pos", ())):
                if _lbl not in pos_at and lead_d >= _tgt:
                    _ord = sorted(range(n), key=lambda i: -dist[i])
                    pos_at[_lbl] = {self.horses[i]["no"]: k + 1
                                    for k, i in enumerate(_ord)}
            if t1000 is None:
                lead = max(range(n), key=lambda i: dist[i])
                if dist[lead] >= 1000.0:
                    over = dist[lead] - 1000.0
                    t1000 = t + DT - over / max(spd[lead], 1e-9)
            lead = max(range(n), key=lambda i: dist[i])
            for _lbl, _tgt in (("first3f", 600.0), ("last3f_start", total - 600.0)):
                if _lbl not in t_lead and dist[lead] >= _tgt:
                    over = dist[lead] - _tgt
                    t_lead[_lbl] = t + DT - over / max(spd[lead], 1e-9)
            while len(lap_pass) < len(lap_targets) and \
                    dist[lead] >= lap_targets[len(lap_pass)]:
                _tgt = lap_targets[len(lap_pass)]
                over = dist[lead] - _tgt
                lap_pass.append(t + DT - over / max(spd[lead], 1e-9))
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
        pace_label, pace_diff = None, None
        if "first3f" in t_lead and "last3f_start" in t_lead:
            first3f = t_lead["first3f"]
            last3f_race = finished[order_idx[0]] - t_lead["last3f_start"]
            pace_diff = round(last3f_race - first3f, 2)
            pace_label = ("H" if pace_diff >= PACE_H_DIFF
                          else "S" if pace_diff <= PACE_S_DIFF else "M")
        # 区間ラップ列（先頭馬基準、最後の区間は勝ち時計で閉じる）
        _cum = lap_pass + [finished[order_idx[0]]]
        lap_segments = [round(_cum[i] - (_cum[i - 1] if i else 0.0), 3)
                        for i in range(len(_cum))]
        return {
            "finish_order": finish_order, "last3f": last3f,
            "race_times": race_times, "win_frame": win_frame,
            "frames": frames, "times": frame_times, "pos_at": pos_at,
            "pace": pace_label, "pace_diff": pace_diff,
            "lap_segments": lap_segments,
            "lap_checkpoints_m": [round(x, 1) for x in lap_targets]
                                 + [round(total, 1)],
        }


def _corner_checkpoints(distance, straight, first_corner, lap):
    """コーナー相当地点（スタートからの距離m）の近似定義（項目6-9）。

    ジオメトリにコーナー位置が無い（positions_remaining_m は全コース
    null）ため、次の近似で固定する:
    4C = 直線入口（total-straight、項目6-7と同じ）
    3C = 4Cの300m手前（最終コーナー区間の入口近似）
    1C = start_to_first_corner_m（無ければ既定350m）。
         2周以上のレースは最終周の1Cに合わせる（distance-lap を加算）
    2C = 1Cの250m先
    """
    c1 = first_corner if first_corner else 350.0
    if lap and distance - lap > 400:
        c1 = c1 + (distance - lap)
    return {"1c": c1, "2c": c1 + 250.0,
            "3c": distance - straight - 300.0, "4c": distance - straight}


def _run_all(sim):
    """集計1000回。着順・勝率・複勝率・期待着順を同一物理モデルから出す。

    代表試行・シナリオはこの1000回の中から選び、同シード再実行でフレームを得る。
    """
    wins = {h["no"]: 0 for h in sim.horses}
    top3 = {h["no"]: 0 for h in sim.horses}
    rank_sum = {h["no"]: 0.0 for h in sim.horses}
    trials = []  # (seed, finish_order)
    style_of = {h["no"]: h["style"] for h in sim.horses}
    pace_stats = {p: {"trials": 0, "wins": {}} for p in ("H", "M", "S")}
    corner_labels = ("1c", "2c", "3c", "4c")
    corner_sum = {lbl: {h["no"]: 0.0 for h in sim.horses}
                  for lbl in corner_labels}
    corner_n = {lbl: 0 for lbl in corner_labels}
    lap_trials = []       # 項目6-10: 試行ごとの区間ラップ列（記録のみ）
    lap_checkpoints = None
    for s in range(N_RUNS):
        seed = SEED + s
        res = sim.one_run(random.Random(seed))
        fo = res["finish_order"]
        trials.append((seed, fo))
        for i, no in enumerate(fo):
            rank_sum[no] += i + 1
        wins[fo[0]] += 1
        if res.get("pace") in pace_stats:
            ps = pace_stats[res["pace"]]
            ps["trials"] += 1
            st = style_of.get(fo[0])
            ps["wins"][st] = ps["wins"].get(st, 0) + 1
        for no in fo[:3]:
            top3[no] += 1
        for lbl in corner_labels:
            pos = res.get("pos_at", {}).get(lbl)
            if pos:
                corner_n[lbl] += 1
                for no, rk in pos.items():
                    corner_sum[lbl][no] += rk
        if res.get("lap_segments"):
            lap_trials.append(res["lap_segments"])
            lap_checkpoints = res.get("lap_checkpoints_m")
    exp_rank = {h["no"]: rank_sum[h["no"]] / N_RUNS for h in sim.horses}
    pace_style_stats = {}
    for p in ("H", "M", "S"):
        ps = pace_stats[p]
        pace_style_stats[p] = {
            "trials": ps["trials"],
            "win_share": {st: round(ps["wins"].get(st, 0) / ps["trials"], 4)
                          if ps["trials"] else None
                          for st in ("逃", "先", "差", "追")},
        }
    corner_mean_rank = {
        lbl: ({str(no): round(v / corner_n[lbl], 2)
               for no, v in corner_sum[lbl].items()}
              if corner_n[lbl] else None)
        for lbl in corner_labels}
    # ラップ形状プロファイル（項目6-10）: 区間ごとの中央値・平均・四分位。
    # 実績ラップ（パケット lap_pace）との照合は scanout_report.py 側で行う。
    lap_profile = None
    if lap_trials:
        nseg = len(lap_trials[0])
        cols = [[tr[i] for tr in lap_trials if len(tr) == nseg]
                for i in range(nseg)]

        def _q(vals, q):
            sv = sorted(vals)
            return sv[min(len(sv) - 1, max(0, int(q * len(sv))))]
        lap_profile = {
            "checkpoints_m": lap_checkpoints,
            "median_laps": [round(statistics.median(c), 3) for c in cols],
            "mean_laps": [round(statistics.mean(c), 3) for c in cols],
            "q25_laps": [round(_q(c, 0.25), 3) for c in cols],
            "q75_laps": [round(_q(c, 0.75), 3) for c in cols],
            "n_trials": len(lap_trials),
        }
    return (wins, top3, exp_rank, trials, pace_style_stats,
            corner_mean_rank, lap_profile)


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
    while d < sim.dist_total:
        elev_profile.append([round(d, 1),
                             round(_elev_height(sim.dist_total - d, hills), 2)])
        d += 10.0
    elev_profile.append([sim.dist_total,
                         round(_elev_height(0.0, hills), 2)])
    heights = [p[1] for p in elev_profile]
    race_elev_diff = round(max(heights) - min(heights), 1) if heights else 0.0
    # 表示する「高低差」はコース全体の公式値（旧: サンプル最大-最小で
    # 中山5.3mが2.1mと表示されていた）。プロファイルが無い場合のみ実測幅。
    course_diff = None
    for h in hills or []:
        if h.get("elev_diff_m") is not None:
            course_diff = float(h["elev_diff_m"])
            break
    elev_diff = course_diff if course_diff is not None else race_elev_diff
    for sc in scenarios.values():
        sc["elev_profile"] = elev_profile
        sc["elev_diff_m"] = elev_diff
        sc["race_elev_diff_m"] = race_elev_diff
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
        "race_elev_diff_m": race_elev_diff,
    }


def _ana_flag(sim_top1_no, prediction, summary_rows, candidate_prediction,
              name_to_no):
    """穴フラグ（正定義）: シミュ1位が公式・勝率計算版・変更候補版いずれの
    上位4頭にも入っていない場合に立つ。保存JSONの ana_flag はこの定義であり、
    検証（項目6-6）もこの定義で数える。過去レポートの「勝率・候補の上位4頭外」
    は別定義のため混用しない。正式判定はフラグ累計20件到達時（それ未満は暫定）。"""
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
        doc = _load_geometry_doc()
        courses = doc.get("courses", {})
        course_key = _resolve_course_key(race_name, candidate_prediction)
        course = courses.get(course_key) if course_key else None
        loop_key, loop_profile = _loop_profile_for(
            doc, course_key, race_name, exact_course=course)
        surface_key, dist_key = _parse_course_key(course_key)
        distance = (course or {}).get("distance_m") or dist_key or 2000
        surface = (course or {}).get("surface") or surface_key or "芝"
        if course is None and loop_profile:
            # 距離別ジオメトリ未収録でも、1周プロファイルから
            # lap/直線/高低を解決する（旧: 坂なし・軌跡なしだった。
            # 例: 阪神芝1400・京都芝1600・福島芝2000）。
            # start_to_first_corner_m は未確認のため squeeze は1.0のまま。
            venue, _, _ = _parse_venue_surface_distance(course_key)
            course = {
                "venue": venue, "surface": surface,
                "course": loop_profile.get("course"),
                "distance_m": distance,
                "lap_m": loop_profile.get("lap_m"),
                "final_straight_m": loop_profile.get("final_straight_m"),
                "direction": loop_profile.get("direction", "right"),
                "start_to_first_corner_m": None,
            }
        squeeze = _squeeze_factor(course)
        has_geometry = bool(course and course.get("lap_m")
                            and course.get("final_straight_m")
                            and course.get("distance_m"))
        sim = _Sim(
            horses, distance, surface,
            (course or {}).get("start_to_first_corner_m"), squeeze,
            hills=(_hills_for_trajectory(course, distance,
                                         loop_profile=loop_profile,
                                         loop_key=loop_key)
                   if has_geometry else []),
            straight_m=(course or {}).get("final_straight_m"))
        checkpoints = _corner_checkpoints(
            distance, sim.straight, sim.first_corner,
            (course or {}).get("lap_m"))
        sim.extra_pos = [(lbl, checkpoints[lbl])
                         for lbl in ("1c", "2c", "3c")
                         if 0 < checkpoints[lbl] < distance]
        (wins, top3, exp_rank, trials, pace_style_stats,
         corner_mean_rank, lap_profile) = _run_all(sim)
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
            "loop_profile_key": loop_key,
            "squeeze_factor": round(squeeze, 3),
            "horses": sim_rows,
            "ana_flag": ({"no": top1["no"], "name": top1["name"]}
                         if ana else None),
            "trajectory": trajectory,
            "pace_style_stats": pace_style_stats,
            "pace_proxy": pace_proxy(rawdata),
            "corner_checkpoints_m": {k: round(v, 1)
                                     for k, v in checkpoints.items()},
            "corner_mean_rank": corner_mean_rank,
            "lap_profile": lap_profile,
        }
    except Exception:
        return None
