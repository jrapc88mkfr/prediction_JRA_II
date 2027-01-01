"""
3ハロンVII - HTML生成スクリプト

DATA/races/*.json を全件読み込み、
  public/races/{stem}.html   … レース予想＋結果ページ
  public/index.html          … レース一覧ページ
  DATA/index.json            … レース一覧マニフェスト（自動生成）
  public/static/             … style.css / script.js をコピー

を出力する。パスはすべて相対参照なので、
- ローカルで public/index.html をダブルクリックして開く (file://)
- GitHub Pages で公開する
のどちらでもそのまま動作する。

実行方法:
    python3 scripts/generate_html.py
"""
import json
import os
import shutil
import sys
import datetime
import hashlib
import re
import statistics

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))
from common import build_horses, evaluate_race_bet, summarize_bets, generate_pace_forecast  # noqa: E402

try:
    from packet_review import build_review  # noqa: E402
except ImportError:  # packet_review.py が無い環境でも生成自体は止めない
    build_review = None

from jinja2 import Environment, FileSystemLoader

DATA_DIR = os.path.join(BASE, "DATA")
RACES_DIR = os.path.join(DATA_DIR, "races")
RESULTS_DIR = os.path.join(DATA_DIR, "results")
PACKETS_DIR = os.path.join(DATA_DIR, "packets")
TEMPLATES_DIR = os.path.join(BASE, "templates")
STATIC_DIR = os.path.join(BASE, "static")
PUBLIC_DIR = os.path.join(BASE, "public")

env = Environment(loader=FileSystemLoader(TEMPLATES_DIR))

# race_shape.label（日本語）→ CSSクラス名に使える英字スラッグへの変換
SHAPE_CLASS = {
    "堅い"    : "kata",
    "やや堅い" : "yaya-kata",
    "やや荒れる": "yaya-are",
    "荒れる"   : "are",
}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def result_path_for(stem):
    return os.path.join(RESULTS_DIR, f"{stem}_result.json")


# ---------------------------------------------------------------------------
# シミュレーション集計表の「なぜこの順位か」理由コメント（表示のみ）
#
# JSONに保存済みの数値だけから自動生成する。予想・シミュレーションの
# 計算には一切使わない。材料は sim集計（勝率・複勝率・期待着順・脚質・
# コーナー平均位置）、prediction（class_score・win_prob）、horse_data
# （同脚質頭数・逃げ馬頭数）、rawdataの過去上がり3F平均（simのsharp入力と
# 同じ取り方）で、調教・騎手・斤量などsim入力でない要素は理由に使わない。
# ---------------------------------------------------------------------------
_AGARI_RE = re.compile(r"\d+:\d+\.\d+\s*[良稍重不]?\s*(\d{2}\.\d)")
_PAST_KEYS = ("前走", "前々走", "3走前", "4走前", "5走前")


def _zscores(values):
    """{キー: 数値} -> {キー: zスコア}。数値が無いキーは除く。"""
    items = [(k, float(v)) for k, v in values.items()
             if isinstance(v, (int, float))]
    if len(items) < 2:
        return {k: 0.0 for k, _ in items}
    vals = [v for _, v in items]
    mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1.0
    return {k: (v - mean) / sd for k, v in items}


def build_pace_probs(race):
    """展開確率: sim試行のH/M/S内訳。pace_style_statsが無ければNone。"""
    sim = race.get("simulation") or {}
    stats = sim.get("pace_style_stats") or {}
    names = {"H": "ハイペース", "M": "ミドルペース", "S": "スローペース"}
    items = []
    total = 0
    for label in ("H", "M", "S"):
        trials = (stats.get(label) or {}).get("trials")
        if not isinstance(trials, (int, float)):
            return None
        total += int(trials)
        items.append({"label": label, "name": names[label],
                      "trials": int(trials)})
    if total <= 0:
        return None
    for it in items:
        it["pct"] = round(it["trials"] / total * 100, 1)
    ranked = sorted(items, key=lambda it: it["trials"], reverse=True)
    return {"total": total, "items": items,
            "dominant": ranked[0], "second": ranked[1]}


def build_sim_reasons(race):
    """{馬番(str): 理由コメント} を返す。simulationが無ければ空dict。"""
    sim = race.get("simulation") or {}
    sim_horses = sim.get("horses") or []
    if not sim_horses:
        return {}

    field = len(sim_horses)
    pred = {p.get("馬番"): p for p in race.get("prediction") or []}
    corner = sim.get("corner_mean_rank") or {}
    corner_4c = corner.get("4c") or {}
    pace = str(race.get("pace") or "")
    pace_label = pace[0] if pace[:1] in ("H", "M", "S") else ""
    # 理由のペース文言は展開確率バーと同じsim試行分布（pace_style_stats）
    # の最大割合に合わせる。M最大ならM、S最大ならSの文言を出す。
    # 分布が無い旧レースは従来どおり想定ペースで判定する（後方互換）。
    pace_probs = build_pace_probs(race)
    pace_pct = {}
    if pace_probs:
        pace_pct = {it["label"]: it["pct"] for it in pace_probs["items"]}
        # 最大割合のペースを想定として使う（M最大ならMとして文言を出す）
        pace_label = pace_probs["dominant"]["label"]

    styles = [h.get("style") or "" for h in sim_horses]
    escape_n = styles.count("逃")

    # 能力（class_score）と切れ味（過去上がり3F平均。速いほどsharpは+）のz
    ability_z = _zscores({no: p.get("class_score")
                          for no, p in pred.items()})
    raw = race.get("rawdata") or {}
    if isinstance(raw, list):  # 現行JSONは馬名入りのリスト形式
        raw = {r.get("馬名"): r for r in raw if isinstance(r, dict)}
    agari_mean = {}
    for h in sim_horses:
        vals = []
        rec = raw.get(h.get("name")) or {}
        for key in _PAST_KEYS:
            text = rec.get(key)
            if text:
                m = _AGARI_RE.search(str(text))
                if m:
                    vals.append(float(m.group(1)))
        if vals:
            agari_mean[h.get("no")] = statistics.mean(vals)
    sharp_z = {no: -z for no, z in _zscores(agari_mean).items()}

    reasons = {}
    for rank, h in enumerate(sim_horses, start=1):
        no = h.get("no")
        style = h.get("style") or ""
        same_n = styles.count(style) if style else 0
        win_rate = float(h.get("win_rate") or 0.0)
        place_rate = float(h.get("place_rate") or 0.0)
        exp_rank = h.get("exp_rank")
        # 勝率計算版はオッズ更新後の最新prediction.win_probを正とし、
        # 無ければ生成時点のスナップショット（win_prob_model）を使う
        win_prob = (pred.get(no) or {}).get("win_prob")
        if win_prob is None:
            win_prob = h.get("win_prob_model")
        az = ability_z.get(no)
        sz = sharp_z.get(no)
        c4 = corner_4c.get(str(no))

        phrases = []

        # 1) 位置取り（コーナー平均位置があればそれを、無ければ脚質で）
        if isinstance(c4, (int, float)):
            ratio = c4 / field if field else 0.5
            where = "前目" if ratio <= 0.35 else ("中団" if ratio <= 0.7 else "後方")
            phrases.append(f"4コーナー{int(c4)}番手・{where}（{style}）")
        elif style:
            phrases.append(f"{style}の脚質で"
                           + ("前へ行く形" if style in ("逃", "先")
                              else "後方から差す形"))

        # 2) 展開との相性（試行分布で最大のペース×脚質×逃げ馬頭数。
        #    分布が無い旧レースのみ想定ペースで判定）
        if pace_label == "H" and style in ("差", "追") and escape_n >= 3:
            phrases.append(f"Hペースで前崩れ恩恵")
        elif (pace_label == "H" and style in ("逃", "先") and escape_n >= 3
              and not (isinstance(c4, (int, float)) and field and c4 / field > 0.7)):
            if rank == 1:
                phrases.append("Hペースで前消耗だが"
                               + ("逃げ粘る" if style == "逃" else "粘り切る"))
            else:
                phrases.append("Hペースで前消耗")
        elif pace_label == "S" and style in ("逃", "先"):
            phrases.append("Sペース中心で前残り" if rank == 1 else "Sペース中心で前目有利")
        elif pace_label == "S" and style in ("差", "追"):
            phrases.append("Sペース中心で届きにくい")
        elif pace_label == "M" and style in ("逃", "先"):
            # 逃げが多くてもsimでペースが上がらない分布では「消耗」とは書かない
            if rank == 1:
                phrases.append("Mペース中心で" + ("逃げ粘る" if style == "逃" else "好位から抜け出す"))
            else:
                phrases.append("Mペース中心で好位有利")
        elif pace_label == "M" and style in ("差", "追"):
            if isinstance(c4, (int, float)) and field and c4 / field > 0.7:
                phrases.append("Mペース中心で後方からは届きにくい")
            else:
                phrases.append("Mペース中心で好位から抜け出し狙い")
        elif style in ("差", "追") and same_n <= 2 and escape_n >= 4 and pace_pct.get("H", 100) >= 30:
            phrases.append("前崩れの受け皿")
        elif style == "逃" and escape_n >= 4 and pace_pct.get("H", 100) >= 30:
            phrases.append(f"逃げ{escape_n}頭で消耗"
                           + ("だが逃げ粘る" if rank == 1 else ""))

        # 3) 切れ味と能力（sim入力の2要素。どちらか強い方を優先して両方まで）
        if sz is not None and sz >= 0.7:
            phrases.append("切れ味上位")
        elif sz is not None and sz <= -0.7:
            phrases.append("切れ味弱め")
        if az is not None and az >= 0.8:
            phrases.append("能力上位")
        elif az is not None and az <= -0.8:
            phrases.append("能力下位")

        # 4) 勝率計算版との乖離（展開評価が順位を動かした馬を明示）
        if isinstance(win_prob, (int, float)):
            diff_pt = (win_rate - float(win_prob)) * 100
            if diff_pt >= 8:
                phrases.append(f"展開評価で押し上げ（勝率計算版{float(win_prob) * 100:.1f}%）")
            elif diff_pt <= -8:
                phrases.append(f"展開評価で割り引き（勝率計算版{float(win_prob) * 100:.1f}%）")

        # 5) 安定感（材料が少ない馬の補足。最大3フレーズまで）
        if len(phrases) < 3 and isinstance(exp_rank, (int, float)):
            if exp_rank <= field / 3 and place_rate >= 0.3:
                phrases.append("着順安定")
            elif win_rate >= 0.08 and exp_rank > field * 0.45:
                phrases.append("着順ばらつき大")
            elif rank > field * 0.7:
                phrases.append("勝ち切る形少")

        # 勝率計算版との大きな乖離がある馬は、その説明を落とさないよう4文まで許す
        divergence = [ph for ph in phrases if "勝率計算版" in ph]
        chosen = phrases[:2]
        if divergence and divergence[0] not in chosen:
            chosen = phrases[:1] + divergence
        reasons[str(no)] = "。".join(chosen) + "。"
    return reasons


def sim_win_prob_display(race):
    """集計表の勝率計算版列に出す値 {馬番(str): win_prob}。

    オッズ更新でprediction.win_probが再計算されるため最新値を表示し、
    predictionが無い旧レースでは生成時点のwin_prob_modelに落とす。
    """
    sim = race.get("simulation") or {}
    pred = {p.get("馬番"): p for p in race.get("prediction") or []}
    out = {}
    for h in sim.get("horses") or []:
        value = (pred.get(h.get("no")) or {}).get("win_prob")
        if value is None:
            value = h.get("win_prob_model")
        out[str(h.get("no"))] = value
    return out


def sim_order_info(race):
    """隊列順位表に出す人気・オッズ {馬番(str): {pop, odds}}（表示のみ）。

    人気は単勝オッズの小さい順。オッズが無い馬は pop=None。
    """
    horses = build_horses(race)
    ranked = sorted([h for h in horses if h.get("odds_val") is not None],
                    key=lambda h: h["odds_val"])
    pop = {h["no"]: i + 1 for i, h in enumerate(ranked)}
    return {str(h["no"]): {"pop": pop.get(h["no"]), "odds": h.get("odds_disp")}
            for h in horses if h.get("no") is not None}


def build_all():
    if not os.path.isdir(RACES_DIR):
        print(f"[警告] {RACES_DIR} が見つかりません。DATA/races/ に予想JSONを配置してください。")
        return

    race_files = sorted(
        f for f in os.listdir(RACES_DIR) if f.endswith(".json")
    )
    if not race_files:
        print(f"[警告] {RACES_DIR} にレースJSONがありません。")

    os.makedirs(os.path.join(PUBLIC_DIR, "races"), exist_ok=True)

    # 枠有利度表（コース・距離別）と、コースキー解決用の schedule マップ
    waku_data = {}
    waku_path = os.path.join(BASE, "waku_advantage.json")
    if os.path.exists(waku_path):
        waku_data = (load_json(waku_path) or {}).get("data", {})
    schedule_map = {}
    sched_path = os.path.join(BASE, "schedule.json")
    if os.path.exists(sched_path):
        for r in (load_json(sched_path) or {}).get("races", []):
            if r.get("surface") and r.get("distance"):
                schedule_map[r.get("race_name", "")] = \
                    f"{r.get('venue', '')}_{r['surface']}_{r['distance']}"

    # static資産のハッシュをバージョンとして付け、ブラウザキャッシュの旧JS/CSSを避ける。
    # script.js は小さいのでHTMLへ埋め込み、キャッシュの影響を完全に無くす。
    _h = hashlib.md5()
    for _name in ("style.css", "script.js", "sim_viz.js"):
        _path = os.path.join(STATIC_DIR, _name)
        if os.path.exists(_path):
            with open(_path, "rb") as _f:
                _h.update(_f.read())
    asset_version = _h.hexdigest()[:10]
    inline_js = ""
    _script_path = os.path.join(STATIC_DIR, "script.js")
    if os.path.exists(_script_path):
        with open(_script_path, encoding="utf-8") as _f:
            inline_js = _f.read()

    race_tmpl = env.get_template("race.html")
    manifest = []
    bet_rows = []

    for fname in race_files:
        stem = fname[:-5]  # ".json" を除去
        race = load_json(os.path.join(RACES_DIR, fname))

        result = None
        rpath = result_path_for(stem)
        if os.path.exists(rpath):
            result = load_json(rpath)

        # レース後検証: パケットがあり実レースデータが入っている場合だけ作る
        review = None
        if build_review is not None:
            ppath = os.path.join(PACKETS_DIR, f"{stem}_packet.json")
            if os.path.exists(ppath):
                review = build_review(race, load_json(ppath))

        horses = build_horses(race)
        # 展開予想の「想定ペース」は脚質頭数ベースの旧想定ではなく、
        # sim試行分布の最大割合に合わせる（表示のみ、JSONのpaceは不変）。
        _pp = build_pace_probs(race)
        if _pp:
            _race_disp = dict(race)
            _race_disp["pace"] = f"{_pp['dominant']['label']}ペース"
            _race_disp["_sim_pace"] = _pp
            pace_forecast = generate_pace_forecast(horses, _race_disp)
        else:
            pace_forecast = generate_pace_forecast(horses, race)

        # 枠順の有利不利: 候補のコースキーを優先し、無ければ schedule から引く
        # 障害レースは平地の枠統計の対象外（候補キーの残留値も使わない）
        waku_key = (race.get("candidate_prediction") or {}).get("コースキー") \
            or schedule_map.get(race.get("race_name", ""))
        if "ジャンプ" in race.get("race_name", ""):
            waku_key = None
        waku = waku_data.get(waku_key) if waku_key else None
        waku_total = sum(int(v.get("出走", 0)) for v in waku.values()) if waku else 0

        bet = evaluate_race_bet(horses, result, race)
        html = race_tmpl.render(
            race=race,
            horses=horses,
            result=result,
            bet=bet,
            review=review,
            pace_forecast=pace_forecast,
            sim_reasons=build_sim_reasons(race),
            pace_probs=build_pace_probs(race),
            sim_win_prob=sim_win_prob_display(race),
            sim_order_info=sim_order_info(race),
            waku=waku,
            waku_key=waku_key,
            waku_total=waku_total,
            static_prefix="../static/",
            asset_version=asset_version,
            inline_js=inline_js,
            index_href="../index.html",
        )
        out_path = os.path.join(PUBLIC_DIR, "races", f"{stem}.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)

        manifest.append(dict(
            file=f"races/{stem}.html",
            stem=stem,
            date=race.get("date", ""),
            venue=race.get("course", ""),
            race_name=race.get("race_name", ""),
            race_no=race.get("race_no"),
            has_result=bool(result and result.get("confirmed")),
            bet=None,
            betting_basis_type=(race.get("betting_basis") or {}).get("type"),
            race_shape=race.get("race_shape"),
            race_shape_class=SHAPE_CLASS.get((race.get("race_shape") or {}).get("label"), ""),
            betting_estimate=race.get("betting_estimate"),
        ))
        status = "確定" if manifest[-1]["has_result"] else "予想"
        print(f"  - {stem}.html ({status})")

        if bet:
            manifest[-1]["bet"] = bet
            bet_rows.append(dict(
                stem=stem, date=race.get("date", ""),
                race_name=race.get("race_name", ""), **bet,
            ))

    # 新しい日付のレースが上に来るよう、ファイル名(先頭が日付)の降順に並べる
    manifest.sort(key=lambda r: r["stem"], reverse=True)

    index_json_path = os.path.join(DATA_DIR, "index.json")
    with open(index_json_path, "w", encoding="utf-8") as f:
        json.dump(dict(
            generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
            races=manifest,
        ), f, ensure_ascii=False, indent=2)
    print(f"  - index.json を更新 ({len(manifest)}件)")

    # 新しい日付順に並べる（bet_rowsも同じ順に）
    bet_rows.sort(key=lambda r: r["stem"], reverse=True)
    bet_summary = summarize_bets(bet_rows)

    # トップ表示用グループ化（表示のみ。予想・集計は不変）
    def _parse_date(value):
        try:
            return datetime.datetime.strptime(str(value), "%Y/%m/%d").date()
        except Exception:
            return None
    for r in manifest:
        d=_parse_date(r.get("date"))
        r["_date_obj"]=d
        r["year"]=d.year if d else 0
        r["month"]=d.month if d else 0
    years=sorted({r["year"] for r in manifest if r["year"]}, reverse=True)
    latest_date=max((r["_date_obj"] for r in manifest if r["_date_obj"]), default=None)
    latest_week=[]
    if latest_date:
        monday=latest_date-datetime.timedelta(days=latest_date.weekday())
        sunday=monday+datetime.timedelta(days=6)
        latest_week=[r for r in manifest if r["_date_obj"] and monday<=r["_date_obj"]<=sunday]
    latest_stems={r["stem"] for r in latest_week}
    recent_results=[r for r in manifest if r.get("has_result") and r["stem"] not in latest_stems][:6]
    recent_stems={r["stem"] for r in recent_results}
    year_groups=[]
    for y in years:
        months=[]
        for m in sorted({r["month"] for r in manifest if r["year"]==y}, reverse=True):
            # 月別アーカイブは月全体を対象にする（今週・直近結果と重複しても
            # アーカイブとしては欠けを作らず、見出しの勝敗・回収率を月全体で出す）
            races=[r for r in manifest if r["year"]==y and r["month"]==m]
            if races:
                month_bets=[r["bet"] for r in races if r.get("bet")]
                months.append(dict(year=y, month=m, races=races, count=len(races),
                                   summary=summarize_bets(month_bets) if month_bets else None))
        year_groups.append(dict(year=y, months=months, is_latest=(y==years[0] if years else False)))
    for r in manifest:
        r.pop("_date_obj", None)

    index_tmpl = env.get_template("index.html")
    index_html = index_tmpl.render(
        races=manifest,
        years=years,
        year_groups=year_groups,
        latest_week=latest_week,
        recent_results=recent_results,
        bet_rows=bet_rows,
        bet_summary=bet_summary,
        static_prefix="static/",
        asset_version=asset_version,
        generated_at=datetime.datetime.now().strftime("%Y/%m/%d %H:%M"),
    )
    with open(os.path.join(PUBLIC_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_html)
    print("  - index.html を出力")

    # static/ を public/static/ にコピー（毎回作り直す）
    public_static = os.path.join(PUBLIC_DIR, "static")
    if os.path.isdir(public_static):
        shutil.rmtree(public_static)
    shutil.copytree(STATIC_DIR, public_static)
    print("  - static/ を public/static/ にコピー")


if __name__ == "__main__":
    print("=== 3ハロンVII: HTML生成 ===")
    build_all()
    print("=== 完了 ===")
