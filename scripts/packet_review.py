"""
レース後検証（パケット比較＋自動総評コメント）

DATA/packets/<stem>_packet.json（予想の前提と実レース結果を記録した
パケット）と、レース予想JSON（シミュレーションの想定時計）を突き合わせ、
「想定 → 実際」の比較データと、パケットの事実だけから組み立てる
ルールベースの総評コメントを返す。

generate_html.py から build_review(race, packet) を呼ぶ。
パケットが無い／実レースデータ（win_time）が未取得のレースでは None を
返し、ページには何も表示されない。

文章は数字と判定だけから生成する（盛った言い回しは入れない）。
"""
import re

LAP_RE = re.compile(r"ラップ\s*([0-9]+(?:\.[0-9]+)?(?:-[0-9]+(?:\.[0-9]+)?)*)")


def fmt_time(sec):
    """秒数 → m:ss.s 形式。60秒未満はそのまま（例: 59.2）。"""
    if sec is None:
        return None
    sec = float(sec)
    if sec >= 60:
        m = int(sec // 60)
        s = sec - m * 60
        return f"{m}:{s:04.1f}"
    return f"{sec:.1f}"


def parse_time_str(value):
    """'1:50.0' や 110.0 → 秒数 float。変換できなければ None。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    m = re.match(r"^(?:(\d+):)?([0-9]+(?:\.[0-9]+)?)$", s)
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def disp_time(value):
    """実績時計の表示文字列。'1:50.0' のような文字列はそのまま使う。"""
    if value is None:
        return None
    if isinstance(value, str) and ":" in value:
        return value.strip()
    sec = parse_time_str(value)
    return fmt_time(sec) if sec is not None else None


def pace_letter(text):
    """'Hペース' / 'M（netkeiba判定）ラップ ...' → 先頭の H/M/S。無ければ None。"""
    if not text:
        return None
    s = str(text).strip()
    return s[0] if s and s[0] in "HMS" else None


def actual_pass1000(lap_pace):
    """ラップ文字列の先頭5区間（=1000m）の合計秒。区間が5つ未満なら None。"""
    if not lap_pace:
        return None
    m = LAP_RE.search(str(lap_pace))
    if not m:
        return None
    laps = [float(x) for x in m.group(1).split("-")]
    if len(laps) < 5:
        return None
    return round(sum(laps[:5]), 1)


def _diff_phrase(diff):
    """符号付き差分（実際−想定）→ '5.0秒速く' / '8.3秒遅く' / '同タイム'。"""
    if diff is None or abs(diff) < 0.05:
        return "同タイム"
    return f"{abs(diff):.1f}秒{'速く' if diff < 0 else '遅く'}"


def build_review(race_data, packet):
    """検証欄データ（比較表の行・4C通過順・ズレの型・総評コメント）を返す。

    パケットが無い、または実レースの勝ち時計が未取得なら None。
    """
    if not packet:
        return None
    actual = packet.get("actual_race_packet") or {}
    if not actual.get("win_time"):
        return None
    pred = packet.get("prediction_assumptions") or {}
    mismatch_types = packet.get("mismatch_types") or []

    # --- ペース ---
    pace_pred = pace_letter(pred.get("pace"))
    pace_act = pace_letter(actual.get("lap_pace"))
    pace_known = pace_pred is not None and pace_act is not None
    pace_miss = pace_known and pace_pred != pace_act

    # --- 時計類 ---
    sim_rt = ((race_data.get("simulation") or {}).get("trajectory") or {}).get("race_times") or {}
    sim_total = sim_rt.get("total")
    sim_pass = sim_rt.get("pass1000")
    sim_last3f = sim_rt.get("winner_last3f")
    has_sim = sim_total is not None

    win_act_sec = parse_time_str(actual.get("win_time"))
    win_act_disp = disp_time(actual.get("win_time"))
    pass_act = actual_pass1000(actual.get("lap_pace"))
    last3f_act = actual.get("winner_last3f")
    if isinstance(last3f_act, str):
        last3f_act = parse_time_str(last3f_act)

    diff = (win_act_sec - float(sim_total)) if (has_sim and win_act_sec is not None) else None
    clock_miss = any("時計のズレ" in str(t) for t in mismatch_types)

    # --- 比較表 ---
    rows = []
    if pace_known or pred.get("pace") or actual.get("lap_pace"):
        rows.append(dict(
            label="ペース",
            pred=f"{pace_pred}ペース" if pace_pred else "―",
            actual=f"{pace_act}ペース" if pace_act else "―",
            note=("読み違い" if pace_miss else "一致") if pace_known else "",
        ))
    rows.append(dict(
        label="勝ち時計",
        pred=fmt_time(sim_total) if has_sim else "―",
        actual=win_act_disp or "―",
        note="",
    ))
    if sim_pass is not None or pass_act is not None:
        rows.append(dict(
            label="1000m通過",
            pred=fmt_time(sim_pass) if sim_pass is not None else "―",
            actual=fmt_time(pass_act) if pass_act is not None else "―",
            note="",
        ))
    if sim_last3f is not None or last3f_act is not None:
        rows.append(dict(
            label="勝ち馬の上がり3F",
            pred=fmt_time(sim_last3f) if sim_last3f is not None else "―",
            actual=fmt_time(last3f_act) if last3f_act is not None else "―",
            note="",
        ))

    # --- 総評コメント ---
    sentences = []

    # ペース文
    if pace_known:
        if pace_miss:
            s = f"想定は{pace_pred}ペースでしたが、実際は{pace_act}ペース"
            if sim_pass is not None and pass_act is not None:
                s += f"（1000m通過は想定{fmt_time(sim_pass)}→実際{fmt_time(pass_act)}）"
            sentences.append(s + "。")
        elif has_sim:
            sentences.append(f"ペース想定は{pace_pred}ペースで実際も{pace_act}ペース、想定通りでした。")
        else:
            sentences.append(f"ペース想定は{pace_pred}ペースで実際も{pace_act}ペース。")

    # 時計文
    if has_sim and win_act_disp:
        if pace_miss:
            s = (f"勝ち時計は想定{fmt_time(sim_total)}に対し実際{win_act_disp}"
                 f"と{_diff_phrase(diff)}")
            if sim_last3f is not None and last3f_act is not None:
                s += (f"、勝ち馬の上がり3Fも想定{fmt_time(sim_last3f)}"
                      f"→実際{fmt_time(last3f_act)}と")
            if diff is not None and abs(diff) >= 0.05:
                s += f"、全体に想定より{'速い' if diff < 0 else '遅い'}流れでした。"
            else:
                s += "でした。"
            sentences.append(s)
        elif clock_miss:
            s = (f"ただし勝ち時計は想定{fmt_time(sim_total)}に対し実際{win_act_disp}"
                 f"と{_diff_phrase(diff)}")
            if sim_pass is not None and pass_act is not None:
                flow = "緩い" if pass_act > sim_pass else ("速い" if pass_act < sim_pass else "同じ")
                s += (f"、1000m通過も想定{fmt_time(sim_pass)}"
                      f"→実際{fmt_time(pass_act)}と{flow}流れ。")
            else:
                s += "。"
            sentences.append(s)
        else:
            sentences.append(
                f"勝ち時計は想定{fmt_time(sim_total)}に対し実際{win_act_disp}でした。")
    elif win_act_disp:
        parts = [f"勝ち時計{win_act_disp}"]
        if pass_act is not None:
            parts.append(f"1000m通過{fmt_time(pass_act)}")
        s = "、".join(parts)
        if last3f_act is not None:
            s += f"、勝ち馬の上がり3Fは{fmt_time(last3f_act)}"
        sentences.append(s + "。")

    # 締め
    if pace_miss:
        sentences.append("ペースの読み違いが出たレースです。")
    elif clock_miss:
        big = "大きく" if (diff is not None and abs(diff) >= 3.0) else ""
        sentences.append(f"想定した展開の中で時計の読みだけが{big}外れました。")
    elif mismatch_types:
        sentences.append("前提に一部のズレが出たレースです。")
    else:
        sentences.append("前提のズレは検出されませんでした。")

    return dict(
        rows=rows,
        passing_4c=actual.get("passing_4c"),
        mismatch_types=mismatch_types,
        comment="".join(sentences),
    )
