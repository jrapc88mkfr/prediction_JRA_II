# 実レースパケットの自動取得（下書き・2026-12-08）
#
# 目的：パケットの actual_race_packet（ラップのペース判定・1〜4角通過順位・
# 勝ち馬の上がり3F・勝ち時計・当日馬場）を、netkeibaの結果ページから
# Pythonで自動取得して埋める。make_packets.py が作るパケットの
# 「未取得」枠を埋めるための後段スクリプト。
#
# 使い方（想定）:
#   python fetch_actual_packet.py <リポジトリのクローン> <packetsフォルダ> [--backfill] [--dry-run]
#   python fetch_actual_packet.py --self-test        # 内蔵フィクスチャでパーサだけ検証
#   python fetch_actual_packet.py --html-file <保存済みHTML>  # 生HTML1件でパーサを検証
#
# 【未検証の点：正直に書く】
# - このVMからの netkeiba への直接アクセス（requests/curl）は CloudFront に
#   403 で弾かれることを 2026-12-08 に確認済み。同じ requests+BeautifulSoup の
#   fetch_result.py が GitHub Actions 上では毎週動いて結果を取れている実績が
#   あるので、実行場所は GitHub Actions（fetch_result.yml と同じ workflow）
#   かユーザーのPCを想定する。このVMでのライブ動作確認はできていない。
# - パーサはクラス名に依存しない方針（見出しテキスト「後3F」「ラップタイム」
#   「4コーナー」で表を探す）で書いた。生HTMLでの動作確認は初回実行時に行うこと。
# - 当日馬場は結果ページのヘッダ部（天候・馬場の表示）にあるはずだが、今回の
#   ブラウザ抽出テキストでは確認できなかった。取れなければ None のまま残し、
#   note に「馬場未取得」と書く（推測で埋めない）。
# - 「隊列の崩れ」は自動判定しない。想定隊列（予想側の期待する4角順位）が
#   prediction_assumptions に保存されていないため。将来、horse_data の脚質・
#   前方率から期待先行集団を作れれば追加できる。
#
# 実証済みの前提（2026-12-08、チャンピオンズCで確認）:
# - netkeiba結果ページ https://race.netkeiba.com/race/result.html?race_id=202607040211
#   に、勝ち時計 1:50.0・勝ち馬の後3F 35.8・4角通過順 (*4,10)(16,13,7)11(5,8)
#   (12,15)(2,3)(6,1,14)9・ラップ「ペース:M 12.6-10.7-12.4-12.6-12.7-12.9-
#   12.3-11.4-12.4」が載っている（ブラウザ経由で生ページを確認）。
#   この1件は既に手作業でパケットに記入済みで、ペース読み違い（想定H→実際M）と
#   時計のズレ（シミュ想定115.0秒→実際110.0秒）が検出されている。
# - netkeibaの race_id = kaisai_id（10桁）+ レース番号（2桁）。
#   kaisai_id は fetch_result.py の _find_kaisai_id が既に解決できる
#   （チャンピオンズC：2026070402 + 11 = 202607040211 で一致を確認）。
# - 予想JSONの race_id（例：202612061177）は別体系（日付+レース番号+venue_id）
#   なので、netkeibaの race_id には使えない。
import json
import os
import re
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import requests
    from bs4 import BeautifulSoup
    from fetch_result import (
        _http_get, _find_kaisai_id, _parse_race_key_from_stem,
        REQUEST_INTERVAL_SEC,
    )
except ImportError as e:
    print(f"[エラー] 依存モジュールの読み込みに失敗: {e}")
    print("requests / beautifulsoup4 と、同じフォルダの fetch_result.py が必要です")
    sys.exit(1)

PACE_RE = re.compile(r"ペース\s*[：:]\s*([SMH])")
TIME_RE = re.compile(r"^(\d+):(\d{2})\.(\d)$")
GOING_RE = re.compile(r"(芝|ダート)\s*[：:]\s*(良|稍重|重|不良)")
SPLIT_RE = re.compile(r"^\d{2}\.\d$")


def time_to_seconds(t):
    """'1:50.0' -> 110.0。'58.3' のような秒だけの表記にも対応。"""
    if t is None:
        return None
    t = str(t).strip()
    m = TIME_RE.match(t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 10
    try:
        return float(t)
    except (TypeError, ValueError):
        return None


def pace_letter(pace_str):
    """'Hペース' / 'H' -> 'H'。想定ペース文字列から判定文字だけ抜く。"""
    if not pace_str:
        return None
    m = re.search(r"([SMH])", str(pace_str))
    return m.group(1) if m else None


def _norm(s):
    return re.sub(r"[\s　()（）「」『』・･\-]", "", unicodedata.normalize("NFKC", str(s)))


def _name_key(s):
    """レース名照合用のキー。netkeibaのタイトルは略称（ステイヤーズS、
    チャンピオンズC、東スポ杯）を使うため、両側を同じ形に寄せる。"""
    t = _norm(s)
    t = t.replace("東京スポーツ杯", "東スポ杯").replace("スポーツ杯", "スポ杯")
    t = t.replace("ステークス", "S").replace("カップ", "C")
    return t


def _title_matches(race_name, title):
    if not race_name:
        return True
    return _name_key(race_name) in _name_key(title)


def _table_with_headers(soup, *wanted):
    """見出し行に指定の語をすべて含む table を探す（クラス名に依存しない）。"""
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        head_txt = " ".join(headers)
        if all(w in head_txt for w in wanted):
            return table
    return None


def parse_result_page(html):
    """netkeiba結果ページのHTMLから実レースパケットの5項目を抜く。
    取れない項目は None（推測で埋めない）。"""
    soup = BeautifulSoup(html, "html.parser")
    out = {"lap_pace": None, "passing_1c": None, "passing_2c": None,
           "passing_3c": None, "passing_4c": None, "winner_last3f": None,
           "win_time": None, "race_day_going": None,
           # 【2026-12-19 記録追加・項目1-4〜1-7用】全馬の着順・タイム・
           # 着差・後3F・コーナー通過順。取れない馬・項目は None のまま残し
           # 推測で埋めない（取消・除外等は着順が数字でないため除外）。
           "finish_results": None}

    # --- 勝ち時計・勝ち馬の後3F・全馬結果：結果テーブル（見出しに タイム／後3F）---
    table = _table_with_headers(soup, "タイム", "後3F")
    if table:
        header = None
        finish_results = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
            if not cells:
                continue
            if header is None and "タイム" in cells and "後3F" in cells:
                header = cells
                continue
            if header is None or len(cells) < len(header):
                continue

            def _cell(name):
                return cells[header.index(name)] if name in header else None

            if cells[0] == "1" and out["win_time"] is None:
                out["win_time"] = _cell("タイム") or None
                try:
                    out["winner_last3f"] = float(_cell("後3F"))
                except (TypeError, ValueError):
                    out["winner_last3f"] = None
            # 全馬分（着順が数字の行だけ。取消・除外・中止は対象外）
            if cells[0].isdigit() and (_cell("馬番") or "").isdigit():
                try:
                    last3f = float(_cell("後3F"))
                except (TypeError, ValueError):
                    last3f = None
                finish_results.append({
                    "finish": int(cells[0]),
                    "no": int(_cell("馬番")),
                    "name": _cell("馬名"),
                    "time_sec": time_to_seconds(_cell("タイム")),
                    "margin": _cell("着差") or None,
                    "last3f": last3f,
                    "passing": _cell("コーナー通過順") or None,
                })
        if finish_results:
            out["finish_results"] = finish_results

    # --- 1〜4コーナー通過順位：「Nコーナー」の行のセル ---
    # 実ページでは「4」が別要素に分かれていて文字列ノード単体では
    # 「4コーナー」にならないため、行全体のテキストで照合する。
    # コースにより存在するコーナーは異なる（例：阪神芝1600は3・4のみ、
    # 中山芝1600は2・3・4のみ）。無いコーナーは None のまま残し、
    # 別のコーナーの値を流用しない（項目6-9・演算7の対象外になる）。
    for tr in soup.find_all("tr"):
        cells = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        m_corner = re.fullmatch(r"([1-4])コーナー", _norm(cells[0]))
        if m_corner:
            vals = [c for c in cells[1:] if c]
            if vals:
                out[f"passing_{m_corner.group(1)}c"] = vals[-1]

    # --- ラップタイム：「ラップタイム」見出しの後ろにある表 ---
    # 見出しは h2 等で、表はその後ろの兄弟要素にあるため、文書順で次を探す。
    lap_head = soup.find(string=re.compile(r"ラップタイム"))
    if lap_head is None:
        # 見出しが要素内の部分文字列になっている場合のフォールバック
        for tag in soup.find_all(["h2", "h3", "h4", "dt", "div", "span"]):
            if tag.get_text(strip=True) == "ラップタイム":
                lap_head = tag
                break
    m = None
    splits = []
    if lap_head is not None:
        pace_txt = lap_head.find_next(string=PACE_RE)
        m = PACE_RE.search(pace_txt) if pace_txt else None
        table = lap_head.find_next("table")
        if table:
            for tr in table.find_all("tr"):
                cells = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
                # 区間ラップ行は全セルが xx.x 形式（累計行は 1:01.0 等を含むので除外）
                if len(cells) >= 4 and all(SPLIT_RE.match(c) for c in cells):
                    splits = cells
                    break
    if m is None:
        # ペース表示が別要素に分かれている場合：本文全体から探す
        m = PACE_RE.search(soup.get_text(" ", strip=True))
    if m and splits:
        out["lap_pace"] = f"{m.group(1)}（netkeiba判定）ラップ " + "-".join(splits)
    elif m:
        out["lap_pace"] = f"{m.group(1)}（netkeiba判定）"

    # --- 当日馬場：ページ上部の「芝：良」「ダート：稍重」表示（あれば）---
    body_txt = soup.get_text(" ", strip=True)
    goings = GOING_RE.findall(body_txt)
    if goings:
        out["race_day_going"] = "／".join(f"{s}{g}" for s, g in dict(goings).items())
    else:
        # 「馬場：稍重」のように面の表記がない場合のフォールバック
        m2 = re.search(r"馬場\s*[：:]\s*(良|稍重|重|不良)", body_txt)
        if m2:
            out["race_day_going"] = m2.group(1)

    return out


def resolve_netkeiba_race_id(session, date8, track, race_no):
    """kaisai_id + レース番号 -> netkeiba race_id（12桁）。取れなければ None。"""
    kaisai_id = _find_kaisai_id(session, date8, track)
    if not kaisai_id or race_no is None:
        return None
    return f"{kaisai_id}{int(race_no):02d}"


def fetch_actual_packet(session, date8, track, race_no, race_name):
    """1レース分の実レースパケットを取得する。ページタイトルでレース名を確認する。"""
    race_id = resolve_netkeiba_race_id(session, date8, track, race_no)
    if not race_id:
        return None, "kaisai_id/race_id を解決できませんでした"
    time.sleep(REQUEST_INTERVAL_SEC)
    url = f"https://race.netkeiba.com/race/result.html?race_id={race_id}"
    html = _http_get(session, url)
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    if race_name and not _title_matches(race_name, title):
        return None, f"ページタイトルに対象レース名がありません（race_id={race_id}、タイトル={title}）"
    parsed = parse_result_page(html)
    parsed["_race_id"] = race_id
    return parsed, None


def classify_mismatches(packet, actual):
    """予想の前提と実際のズレを型別に判定する。隊列の崩れは自動判定しない。"""
    mism = []
    assume = packet.get("prediction_assumptions") or {}
    # ペース読み違い
    want = pace_letter(assume.get("pace"))
    got_m = re.match(r"([SMH])", actual.get("lap_pace") or "")
    got = got_m.group(1) if got_m else None
    if want and got and want != got:
        mism.append(f"ペース読み違い（想定{want}ペース→実際{got}）")
    # 馬場の変化（金曜想定 vs 当日。芝/ダートの接頭辞を除いて状態だけ比べる）
    fri = assume.get("friday_going")
    day = actual.get("race_day_going")
    if fri and day:
        fri_state = re.search(r"(良|稍重|重|不良)", str(fri))
        day_state = re.search(r"(良|稍重|重|不良)", str(day))
        if fri_state and day_state and fri_state.group(1) != day_state.group(1):
            mism.append(f"馬場の変化（金曜想定{fri_state.group(1)}→当日{day_state.group(1)}）")
    # 時計のズレ（シミュ想定勝ち時計 vs 実際。3秒以上をズレとみなす：暫定）
    sim_t = assume.get("sim_expected_win_time")
    act_t = time_to_seconds(actual.get("win_time"))
    if sim_t is not None and act_t is not None:
        try:
            diff = float(sim_t) - act_t
        except (TypeError, ValueError):
            diff = None
        if diff is not None and abs(diff) >= 3.0:
            mism.append(f"時計のズレ（シミュ想定{float(sim_t):.1f}秒→実際{act_t:.1f}秒）")
    return mism


def fill_packets(repo_dir, packets_dir, backfill=False, dry_run=False):
    """packets 内の未取得パケットを埋める。既存の埋め済みは上書きしない。
    backfill=False なら lap_pace が None のものだけ対象。"""
    session = requests.Session()
    done, failed, skipped = [], [], []
    for fname in sorted(os.listdir(packets_dir)):
        if not fname.endswith("_packet.json"):
            continue
        path = os.path.join(packets_dir, fname)
        packet = json.load(open(path, encoding="utf-8"))
        actual = packet.get("actual_race_packet") or {}
        # 旧形式パケット（passing_1c / finish_results キー自体が無い）は
        # lap_pace 取得済みでも1回だけ再取得して補う。補完後はキーが存在する
        # （コーナーが無いレースは None）ので、毎週の再取得にはならない。
        if (actual.get("lap_pace") is not None and "passing_1c" in actual
                and "finish_results" in actual and not backfill):
            skipped.append(fname)
            continue
        stem = fname[:-len("_packet.json")]
        key = _parse_race_key_from_stem(stem)
        if not key:
            failed.append((fname, "ファイル名から日付・競馬場・レース名を解析できません"))
            continue
        date8, track, race_name = key
        race_f = os.path.join(repo_dir, "DATA", "races", stem + ".json")
        race_no = None
        if os.path.exists(race_f):
            race_no = json.load(open(race_f, encoding="utf-8")).get("race_no")
        parsed, err = None, None
        try:
            parsed, err = fetch_actual_packet(session, date8, track, race_no, race_name)
        except Exception as e:
            err = f"取得中にエラー ({e})"
        if err:
            failed.append((fname, err))
            continue
        new_actual = {
            "lap_pace": parsed.get("lap_pace"),
            "passing_1c": parsed.get("passing_1c"),
            "passing_2c": parsed.get("passing_2c"),
            "passing_3c": parsed.get("passing_3c"),
            "passing_4c": parsed.get("passing_4c"),
            "winner_last3f": parsed.get("winner_last3f"),
            "win_time": parsed.get("win_time"),
            "race_day_going": parsed.get("race_day_going"),
            "finish_results": parsed.get("finish_results"),
            "note": f"netkeiba結果ページ（race_id {parsed.get('_race_id')}）から取得 "
                    f"{time.strftime('%Y-%m-%d')}",
        }
        missing = [k for k in ("lap_pace", "passing_4c", "winner_last3f",
                               "win_time", "race_day_going", "finish_results")
                   if new_actual.get(k) is None]
        if missing:
            new_actual["note"] += f"（未取得：{','.join(missing)}）"
        mism = classify_mismatches(packet, new_actual)
        if not dry_run:
            packet["actual_race_packet"] = new_actual
            packet["mismatch_types"] = mism
            with open(path, "w", encoding="utf-8") as f:
                json.dump(packet, f, ensure_ascii=False, indent=1)
        done.append((fname, new_actual, mism))
        print(f"  - {fname}: 取得完了（ズレ：{mism if mism else 'なし'}）")
    print(f"完了: 取得 {len(done)}件 / 失敗 {len(failed)}件 / スキップ {len(skipped)}件")
    for fname, err in failed:
        print(f"  ! {fname}: {err}")
    return done, failed, skipped


# ---------------- 自己テスト（内蔵フィクスチャ） ----------------
_FIXTURE_HTML = """<html><head><title>チャンピオンズＣ(G1) 結果・払戻 | 2026年12月6日 中京11R レース情報(JRA) - netkeiba</title></head>
<body><div>天候：晴 ダート：稍重</div>
<table class="RaceTable01"><tr><th>着順</th><th>枠</th><th>馬番</th><th>馬名</th><th>タイム</th><th>着差</th><th>後3F</th><th>コーナー通過順</th></tr>
<tr><td>1</td><td>6</td><td>11</td><td>ミッキーファイト</td><td>1:50.0</td><td></td><td>35.8</td><td>5-3-3-6</td></tr>
<tr><td>2</td><td>6</td><td>12</td><td>ウィルソンテソーロ</td><td>1:50.0</td><td>アタマ</td><td>35.6</td><td>7-7-8-9</td></tr></table>
<h2>コーナー通過順位</h2><table><tr><th>1コーナー</th><td>4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9</td></tr><tr><th>2コーナー</th><td>4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9</td></tr><tr><th>3コーナー</th><td>4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9</td></tr><tr><th>4コーナー</th><td>(*4,10)(16,13,7)11(5,8)(12,15)(2,3)(6,1,14)9</td></tr></table>
<h2>ラップタイム</h2><div>ペース:M<table><tr><th>200m</th><th>400m</th><th>600m</th><th>800m</th><th>1000m</th><th>1200m</th><th>1400m</th><th>1600m</th><th>1800m</th></tr>
<tr><td>12.6</td><td>23.3</td><td>35.7</td><td>48.3</td><td>1:01.0</td><td>1:13.9</td><td>1:26.2</td><td>1:37.6</td><td>1:50.0</td></tr>
<tr><td>12.6</td><td>10.7</td><td>12.4</td><td>12.6</td><td>12.7</td><td>12.9</td><td>12.3</td><td>11.4</td><td>12.4</td></tr></table></div>
</body></html>"""


def self_test():
    """フィクスチャ（チャンピオンズCの実ページの構造を再現）でパーサを検証する。
    期待値は、既に手作業で記入済みの同レースのパケットと一致させる。"""
    parsed = parse_result_page(_FIXTURE_HTML)
    assert parsed["win_time"] == "1:50.0", parsed
    assert parsed["winner_last3f"] == 35.8, parsed
    assert parsed["passing_4c"] == "(*4,10)(16,13,7)11(5,8)(12,15)(2,3)(6,1,14)9", parsed
    for _c in ("1c", "2c", "3c"):
        assert parsed[f"passing_{_c}"] == "4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9", parsed
    # 3・4コーナーのみのレース（阪神芝1600型）では1c・2cは None のまま
    _html34 = _FIXTURE_HTML.replace(
        "<tr><th>1コーナー</th><td>4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9</td></tr>", "").replace(
        "<tr><th>2コーナー</th><td>4,10,16,13,7,11,5,8,12,15,2,3,6,1,14,9</td></tr>", "")
    _p34 = parse_result_page(_html34)
    assert _p34["passing_1c"] is None and _p34["passing_2c"] is None, _p34
    assert _p34["passing_3c"] and _p34["passing_4c"], _p34
    assert parsed["lap_pace"] == "M（netkeiba判定）ラップ 12.6-10.7-12.4-12.6-12.7-12.9-12.3-11.4-12.4", parsed
    assert parsed["race_day_going"] == "ダート稍重", parsed
    # 全馬結果（項目1-4〜1-7用）：着順・馬番・タイム秒・着差・後3F・通過順
    fr = parsed["finish_results"]
    assert len(fr) == 2, fr
    assert fr[0] == {"finish": 1, "no": 11, "name": "ミッキーファイト",
                     "time_sec": 110.0, "margin": None, "last3f": 35.8,
                     "passing": "5-3-3-6"}, fr
    assert fr[1]["finish"] == 2 and fr[1]["margin"] == "アタマ" \
        and fr[1]["last3f"] == 35.6 and fr[1]["passing"] == "7-7-8-9", fr
    packet = {"prediction_assumptions": {"pace": "Hペース", "race_shape": {"label": "やや堅い"},
              "friday_going": "稍重", "sim_expected_win_time": 115.0}}
    mism = classify_mismatches(packet, parsed)
    assert any("ペース読み違い" in m and "H" in m and "M" in m for m in mism), mism
    assert any("時計のズレ" in m for m in mism), mism
    assert not any("馬場の変化" in m for m in mism), mism  # 金曜も当日も稍重なので変化なし
    assert time_to_seconds("1:50.0") == 110.0
    # タイトル照合：netkeibaの略称タイトルでも一致すること（2026-12-09の実失敗5件）
    title_cases = [
        ("東京スポーツ杯2歳ステークス", "東スポ杯２歳Ｓ(G2) 結果・払戻 | 2026年11月23日 東京11R"),
        ("京都2歳ステークス", "京都２歳Ｓ(G3) 結果・払戻 | 2026年11月28日 京都11R"),
        ("ジャパンカップ", "ジャパンＣ(G1) 結果・払戻 | 2026年11月29日 東京12R"),
        ("ステイヤーズステークス", "ステイヤーズＳ(G2) 結果・払戻 | 2026年12月5日 中山11R"),
        ("チャンピオンズカップ", "チャンピオンズＣ(G1) 結果・払戻 | 2026年12月6日 中京11R"),
        ("天皇賞秋", "天皇賞（秋）(G1) 結果・払戻 | 2026年11月1日 東京11R"),
        ("マイルCS", "マイルＣＳ(G1) 結果・払戻 | 2026年11月22日 京都11R"),
    ]
    for name, title in title_cases:
        assert _title_matches(name, title), (name, title)
    assert not _title_matches("ジャパンカップ", "チャンピオンズＣ(G1) 結果・払戻")
    # 4コーナー行：「4」が別要素に分かれた実ページ型でも拾えること
    split_html = _FIXTURE_HTML.replace("<th>4コーナー</th>", "<th><b>4</b>コーナー</th>")
    parsed2 = parse_result_page(split_html)
    assert parsed2["passing_4c"] == parsed["passing_4c"], parsed2
    print("self-test OK: パーサとズレ判定がチャンピオンズCの実績値と一致しました")
    print("  取得値:", {k: v for k, v in parsed.items()})
    print("  ズレ判定:", mism)


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        self_test()
        return
    if "--html-file" in args:
        i = args.index("--html-file")
        html = open(args[i + 1], encoding="utf-8", errors="replace").read()
        print(json.dumps(parse_result_page(html), ensure_ascii=False, indent=1))
        return
    if len(args) < 2:
        print(__doc__)
        return
    repo_dir, packets_dir = args[0], args[1]
    fill_packets(repo_dir, packets_dir,
                 backfill="--backfill" in args, dry_run="--dry-run" in args)


if __name__ == "__main__":
    main()
