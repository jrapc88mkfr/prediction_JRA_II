import re

# =====================================
# ① 予想ペース
# =====================================

def pace_probs_from_sim(simulation):
    """【2026-12-22 演算3欠陥修正】sim試行分布からH/M/S確率を返す。

    旧 predict_pace（脚質頭数の二値判定）はH想定23件に対し実H5件
    （パケット39R、一致14/39）とHに寄せすぎ、sim分布（S寄り）と
    二重基準になっていた。想定ペースの正はsim分布とし、表示・
    パケット・展開ボーナスをすべて同じ分布から出す。
    simulation が無い/試行数が取れない場合は None（呼び出し側は
    中立M・ボーナス0に落とし、旧ルールへは戻さない）。
    """
    stats = (simulation or {}).get("pace_style_stats") or {}
    trials = {}
    for label in ("H", "M", "S"):
        t = (stats.get(label) or {}).get("trials")
        if not isinstance(t, (int, float)):
            return None
        trials[label] = int(t)
    total = sum(trials.values())
    if total <= 0:
        return None
    return {label: trials[label] / total for label in ("H", "M", "S")}


def pace_label_from_probs(probs):
    """sim分布の最大割合ペースを想定ラベル（Hペース等）にする。"""
    if not probs:
        return "Mペース"
    return max(("H", "M", "S"), key=lambda k: probs.get(k, 0.0)) + "ペース"


def pace_fit_expected(style, probs):
    """展開ボーナスの確率加重期待値。probsが無ければ0（中立）。"""
    if not probs:
        return 0.0
    return sum(probs.get(k, 0.0) * pace_fit_score(style, k + "ペース")
               for k in ("H", "M", "S"))


def predict_pace(df, distance=None):
    """
    脚質分布から展開予想

    【2026-12-09 改訂】パケット診断（35レース）で旧ルールの主分岐
    「逃>=3 → H」が 17回発動・一致3回 とほぼ無情報なのに、
    展開ボーナス（pace_fit_score）経由で順位を歪めていたため適正化。
    設計は過去データへの当てはめではなく仕組みから決めた:
      - H は「逃げ馬が複数いて先手争いが起きる」かつ「短距離〜マイル戦
        (1600m以下: 位置取り争いがそのまま前半の速さになる距離帯)」
        のときだけ出す。1800m以上では逃げ馬が複数いても序盤は
        折り合いが優先され、競り合いがラップに直結しにくい。
      - 先行馬の頭数だけでは先手争いは起きない（競り合うのは逃げ馬
        同士）ので、旧「逃>=1 & 先>=7 → H」は廃止。
      - S は従来条件（逃<=1 & 差追>=8）に「差追 > 逃+先」を追加。
        S の前提は「前に行く馬が少ない」ことであり、先行勢が
        後方勢を上回る構成で S を出すのは前提と矛盾するため。
        (旧H分岐の廃止で競合が消え、このケースが S に落ちる
        ようになったことへの定義の整合。しきい値自体は不変)
      - 情報が弱いケースはすべて中立の M に落とす。M は
        pace_fit_score で補正ゼロ ＝ 歪みを入れない。
      - distance が不明 (None) のときは H を出さない（安全側）。
    再検証（保存済み35レース）: 一致 11/35 → 16/35、
    H想定 21件・精度4/21 → 8件・精度3/8。【2026-12-22】本関数は想定ペースの正ではなくなった（sim分布に一本化）。
    互換のため残すが、予想生成では使わない。判定は今後20レースの
    パケットで行い、効かなければ戻す（検証台帳 2026-12-09 参照）。
    """

    counts = df["脚質"].value_counts()

    lead = counts.get("逃", 0)
    front = counts.get("先", 0)
    late = counts.get("差", 0) + counts.get("追", 0)

    try:
        dist = int(distance) if distance is not None else None
    except (TypeError, ValueError):
        dist = None

    if lead >= 3 and dist is not None and dist <= 1600:
        return "Hペース"
    elif lead <= 1 and late >= 8 and late > lead + front:
        return "Sペース"
    else:
        return "Mペース"

# =====================================
# 展開ボーナス(2026/09/21)
# =====================================
def pace_fit_score(style, pace):

    style = str(style).strip()

    if pace == "Sペース":
        if style in ["逃", "先"]:
            return 3
        elif style == "差":
            return 0
        elif style == "追":
            return -1

    elif pace == "Hペース":
        if style in ["差", "追"]:
            return 3
        elif style == "逃":
            return -2
        elif style == "先":
            return 0

    # Mペース
    return 0
# =====================================
# ② 激走指数
# =====================================
def calc_gekisou_index(row):

    try:
        # =========================
        # 基本データ
        # =========================
        ratings = [
            float(row.get("前走指数", 0) or 0),
            float(row.get("前々走指数", 0) or 0),
            float(row.get("3走前指数", 0) or 0)
        ]

        rating = max(ratings)

        # 【v4修正】従来は row["前走"] (数値の指数) に正規表現をかけていたため
        # 人気・着順・上がりが取れず bad_run と kick が常に 0 だった
        # (実績269頭すべてで再現確認済み)。kichiuma形式の前走テキストが
        # "前走テキスト" で渡された場合はそちらを解析する。
        last = str(row.get("前走テキスト", "") or "")
        if last:
            m = re.search(r"(\d+)人", last)
            pop = int(m.group(1)) if m else 10
            m = re.search(r"\d{2}\.\d{2}\.\d{2}\s+(\d+)\s+", last)
            rank = int(m.group(1)) if m else 10
            m = re.search(r"\d+:\d+\.\d+[良稍重不]\s+([\d.]+)\s+", last)
            last3f = float(m.group(1)) if m else 36.0
        else:
            last = str(row.get("前走", ""))
            pop_m = re.search(r"(\d+)番人気", last)
            pop = int(pop_m.group(1)) if pop_m else 10
            rank_m = re.search(r"(\d+)着", last)
            rank = int(rank_m.group(1)) if rank_m else 10
            l3_m = re.search(r"3F\s+(\d+\.\d+)", last)
            last3f = float(l3_m.group(1)) if l3_m else 36.0

        # =========================
        # ① 人気×着順ギャップ
        # =========================
        bad_run = pop - rank  # 人気より負けたほどプラス

        # =========================
        # ② 能力ベース
        # =========================
        ability = rating / 10  # スケール調整

        # =========================
        # ③ 切れ味ボーナス（重要）
        # =========================
        if last3f <= 33.0:
            kick = 20
        elif last3f <= 33.5:
            kick = 15
        elif last3f <= 34.0:
            kick = 10
        elif last3f <= 34.5:
            kick = 2
        else:
            kick = 0

        # =========================
        # ④ 展開適性（ここが追加）
        # =========================

        style = str(row.get("脚質", ""))   # 先に作っておく必要あり
        pace = str(row.get("展開予想", "")) # summary側で付与

        fit = pace_fit_score(style, pace)

        # =========================
        # ⑤ 総合
        # =========================
        score = (
            bad_run * 2.0 +
            ability * 2.0 +
            kick * 2.0 +
            fit * 5.0   # ←展開はかなり重要なので重め
        )

        return round(score, 2)

    except:
        return 0

# =====================================
# ③ 競馬新聞コメント
# =====================================

def make_comment(row):

    rating = float(row.get("能力指数", 0))
    workout = str(row.get("追切評価", ""))
    pace = str(row.get("脚質", ""))

    comment = ""

    # 能力評価
    if rating >= 80:
        comment += "能力上位。"
    elif rating >= 70:
        comment += "安定勢力。"
    else:
        comment += "評価は中位。"

    # 追い切り
    if "S" in workout or "A" in workout:  # v4: S評価も「抜群」扱い (従来はSが素通りして「やや割引」になっていた)
        comment += "追い切り抜群。"
    elif "B" in workout:
        comment += "仕上がり良好。"
    else:
        comment += "やや割引。"

    #2026/09/21 変更
    if pace == "逃":
        comment += "単騎逃げなら粘り込み注意。"
    elif pace == "先":
        comment += "好位抜け出し警戒。"
    elif pace == "差":
        comment += "展開ハマれば一発。"
    elif pace == "追":
        comment += "展開待ちだが末脚は確実。"

    return comment


# =====================================
# ④ 一括生成（便利関数）
# =====================================

def build_report(df, pace_module):

    # ① 脚質を決定
    df["脚質"] = df.apply(pace_module.get_running_style,axis=1)

    # ② レース全体の展開を予測
    # 2026-12-09: predict_pace の第2引数は distance に変更されたため修正
    # (本関数は現在未使用だが、旧シグネチャのまま残すと壊れるので揃える)
    pace = predict_pace(df)

    # ③ 各馬に展開予想をセット
    df["展開予想"] = pace

    # ④ 展開を含めて激走指数を計算
    df["激走指数"] = df.apply(calc_gekisou_index,axis=1)

    # ⑤ 新聞コメント
    df["新聞コメント"] = df.apply(make_comment,axis=1)

    return df, pace