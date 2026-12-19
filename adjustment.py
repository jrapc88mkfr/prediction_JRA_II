# ============================================================
# adjustment.py  指数補正テーブル
#
# ① しくじり補正: 前走コメントに含まれるキーワードで指数を加算
#    → 「しくじりがなければもっと走れていた」分を補正
#
# ② 斤量補正: レース内の最重量馬との差を指数に加算
#    → 斤量が軽いほど有利なため加算
# ============================================================

# ============================================================
# ① しくじり補正テーブル
# ============================================================
# キー   : 前走コメントに含まれるキーワード（部分一致）
# 値     : 指数加算値
# 考え方 : しくじりが大きいほど「実力より低い指数」になっているため加算
# ============================================================
MISHAP_BONUS_TABLE = {
    # ---- 大きなしくじり（+8〜+10） ----
    "出遅れ"            : 10,   # スタートで大きく出遅れ → 明らかな実力外の敗因
    "大出遅れ"          : 12,   # 特に大きな出遅れ
    "落馬"              : 0,    # 落馬は参考外（マイナスにもしない）
    "競走中止"          : 0,    # 参考外

    # ---- 中程度のしくじり（+5〜+7） ----
    "直線で進路"        : 10,    # 直線で進路が塞がれた
    "進路狭"            : 12,    # 進路が狭くなった
    "前が壁"            : 12,    # 前が壁になった
    "詰まる"            : 10,    # 直線で詰まった
    "不利"              : 10,    # 不利を受けた
    "コースロス"        : 5,    # コースロスが大きかった
    "大外"              : 5,    # 大外を回した
    "外に振"            : 5,    # 4角で外に振られた
    "かかり"            : 4,    # かかって折り合い欠いた

    # ---- 小さなしくじり（+2〜+3） ----
    "馬群"              : 5,    # 馬群に包まれた
    "後方"              : 2,    # 後方からの競馬（展開的なロス）
    "最後方"            : 3,    # 最後方からの競馬
    "道悪"              : 3,    # 道悪が合わなかった

    # ---- 休養明け補正（+3〜+5） ----
    # 「休養明けで力を出し切れなかった」分を補正
    "長期休養明け"      : -6,    # 6ヵ月以上の休養明け
    "年以上の長期休養"  : -12,    # 1年以上の長期休養明け
    "ヵ月休養明け"      : -6,    # 4〜6ヵ月の休養明け
    "ぶりの実戦"        : -4,    # 経過月数から計算した休養明け

    # ---- 距離・条件ミスマッチ（補正なし or 小さい） ----
    "距離が長"          : 0,    # 距離が合わなかった（能力差とは別）
    "距離が短"          : 0,    # 距離が短すぎた
    "初距離"            : 1,    # 初めての距離
}

# ---- 複数キーワードが一致した場合の上限 ----
MISHAP_BONUS_MAX = 15   # 1頭あたりの最大加算値


# ---- キーワードグループ（グループ内は最大値のみ採用して二重計上を防ぐ）----
MISHAP_BONUS_GROUPS = [
    # スタート系
    ["大出遅れ", "出遅れ"],
    # 進路系
    ["直線で進路", "進路狭", "前が壁", "詰まる", "不利"],
    # コースロス系
    ["コースロス", "大外", "外に振", "かかり"],
    # ポジション系
    ["最後方", "後方", "馬群"],
    # 馬場系
    ["道悪"],
    # 休養系
    ["年以上の長期休養", "長期休養明け", "ヵ月休養明け", "ぶりの実戦"],
]

def calc_mishap_bonus(comment: str) -> int:
    """
    前走コメントからしくじり補正値を計算する。
    同一グループ内は最大値のみ採用（二重計上を防ぐ）。
    異なるグループは合算。上限あり。

    例:
        "直線で進路狭くなる" → 進路系グループの最大=7
        "出遅れ後に直線で進路狭" → スタート10 + 進路7 = 17 → 上限15
        "長期休養明け" → 5
        "" → 0
    """
    mishap, layoff = calc_mishap_bonus_split(comment)
    return mishap + layoff


# 休養系キーワード（しくじり補正の中でマイナスになる唯一のグループ）
LAYOFF_KEYWORDS = {"年以上の長期休養", "長期休養明け", "ヵ月休養明け", "ぶりの実戦"}


def calc_mishap_bonus_split(comment: str):
    """しくじり補正を (休養を除くしくじり分, 休養ペナルティ分) に分けて返す。

    【2026-12-19 記録追加・項目2-7用】従来は休養ペナルティがしくじり補正に
    混ざって保存され、補正要素別Δ（項目2-5〜2-7）で分離できなかった。
    分離記録のためだけの関数で、合計は従来の calc_mishap_bonus と完全一致
    （上限15の切り捨て分はしくじり分から引く）。予想・補正値は変わらない。
    """
    if not comment:
        return 0, 0

    total = 0
    layoff = 0
    for group in MISHAP_BONUS_GROUPS:
        # グループ内でマッチしたキーワードから1つだけ採用（二重計上防止）。
        # 【v4修正】従来は group_max の初期値が 0 だったため、マイナス補正
        # (休養系: -6/-12) が max() で常に 0 に潰れ、ペナルティが一度も
        # 適用されていなかった（実績269頭で休養キーワード23頭中、適用0頭）。
        # 「絶対値が最大のキーワード」を採ることで、正の補正では従来通り
        # 最大値、休養系では最も重いペナルティが選ばれるようにした。
        matched = [
            MISHAP_BONUS_TABLE.get(keyword, 0)
            for keyword in group
            if keyword in comment
        ]
        if matched:
            picked = max(matched, key=abs)
            total += picked
            if set(group) & LAYOFF_KEYWORDS:
                layoff += picked

    # グループ未所属キーワード（距離・初距離等）
    ungrouped = set(MISHAP_BONUS_TABLE.keys())
    for group in MISHAP_BONUS_GROUPS:
        ungrouped -= set(group)
    for keyword in ungrouped:
        if keyword in comment:
            total += MISHAP_BONUS_TABLE.get(keyword, 0)

    capped = min(total, MISHAP_BONUS_MAX)
    # 上限切り捨て分はしくじり分から引く（合計は従来値と完全一致）
    return capped - layoff, layoff


# ============================================================
# ② 斤量補正テーブル
# ============================================================
# レース内で最も重い斤量との差に対して指数を加算する。
# 参考: 競馬の慣例では斤量1kg差 ≒ タイム約0.2秒差
#       タイム指数への換算は コース・距離によるが概算で 1kg ≈ 2点
# ============================================================
KG_BONUS_PER_KG = 2.0   # 1kg差あたりの加算値
FEMALE_BASE_DIFF = 2.0  # 牝馬の基本斤量差

def calc_weight_bonus(weight_str: str, max_weight: float, sex_age: str, max_sex_age: str) -> float:
    """
    斤量補正値を計算する。
    sex_age      : この馬の性齢 ("牝4", "牡5", "セ6")
    max_sex_age  : 最重量馬の性齢
    """

    try:
        # 斤量を float に変換
        w = float(str(weight_str).replace("kg", "").strip())
        diff = max_weight - w

        # 性別判定
        sex = str(sex_age).strip()[0]
        max_sex = str(max_sex_age).strip()[0]

        # 牝馬補正は「最重量が牡馬のときだけ」適用
        if sex == "牝" and max_sex == "牡":
            diff -= FEMALE_BASE_DIFF

        # 差分が正ならボーナス加算
        return round(diff * KG_BONUS_PER_KG, 1) if diff > 0 else 0.0

    except (ValueError, TypeError):
        return 0.0

def get_max_weight(rows: list):
    """
    全馬の斤量と性齢から
    ・最重量斤量
    ・最重量馬の性齢
    を返す。
    """
    max_weight = 0.0
    max_sex_age = None

    for r in rows:
        try:
            w = float(str(r.get("斤量", "")).replace("kg", "").strip())
            sex_age = r.get("性齢", "")

            if w > max_weight:
                max_weight = w
                max_sex_age = sex_age

        except (ValueError, TypeError):
            continue

    return max_weight, max_sex_age



# ============================================================
# ③ 総合指数の計算
# ============================================================
def calc_adjusted_index(base_index: int,
                        mishap_comment: str,
                        weight_str: str,
                        max_weight: float , sex_age: str, max_sex_age: str , gekisou_bonus:float) -> int:
    """
    しくじり補正 + 斤量補正を加えた補正後総合指数を返す。

    base_index    : 元の総合指数（過去3走平均）
    mishap_comment: 前走コメント文字列
    weight_str    : この馬の斤量 ("57.0" or "57.0kg")
    max_weight    : レース内最大斤量
    gekisou_bonus : 激走ボーナス

    例:
        base=85, しくじり"出遅れ"(+10), 斤量差1kg(+2) → 97
    """
    mishap  = calc_mishap_bonus(mishap_comment)
    weight  = calc_weight_bonus(weight_str, max_weight,sex_age,max_sex_age)
    # 【2026-12-13 演算2 Fail修正】激走指数の加算を廃止した。
    # テスト仕様2-1（補正Δ方向: 上10/下10で上>下を満たさない）と
    # 2-2（激走分離カバー: あり32/105 < なし35/105）がスペックアウト。
    # 激走指数はレース内最大値を10点に正規化するため、絶対水準が低い
    # レースでも必ず誰かに+10が乗り、順位を歪める構造だった。
    # 半減（×0.5）でもΔ上8/下9で依然Fail、廃止で上7/下6・カバー35/105。
    # 激走指数自体は記録・表示・スキャンアウト成分として残し、検証を続ける。
    # 判定は次の20レース（検証台帳 2026-12-13 参照）。
    adjusted = base_index + mishap + weight
    return round(adjusted)


# ============================================================
# ④ 印付けルーチン
# ============================================================
MARKS = ["◎", "○", "▲", "△", "☆", "☆"]

def assign_marks(rows: list) -> list:
    """
    補正後総合指数（adjusted_index）で降順ソートして印を付ける。
    同点の場合は元の総合指数を優先、それも同点なら激走指数を優先。

    rows: build_json内の行リスト（adjusted_indexが設定済みであること）
    戻り値: 印が設定されたrows（同じリストを変更して返す）
    """
    # 全馬の印をリセット
    for r in rows:
        r["印"] = ""

    # 補正後指数 → 元指数 → 激走指数 の優先順でソート
    ranked = sorted(
        rows,
        key=lambda r: (
            r.get("adjusted_index", r.get("総合指数", 0)),
            r.get("総合指数", 0),
            r.get("激走指数", 0),
        ),
        reverse=True,
    )

    for i, r in enumerate(ranked[:len(MARKS)]):
        r["印"] = MARKS[i]

    return rows
