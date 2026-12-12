"""
update_odds.py  オッズ更新スクリプト

kichiuma.net から最新オッズを取得して既存 JSON を更新する。
Claude API は使用しないため無料で実行可能。

実行タイミング（weekly_odds.yml から呼ばれる）:
  土曜 8:00 / 12:00 / 17:00
  日曜 8:00 / 12:00 / 15:00

2026-12-12追加: prediction の market_prob / win_prob も最新オッズで
再計算する（生成式 JRA_read_next.py の market_win_probs / blend_probs と同じ）。
ただし発走後汚染を防ぐため、レース日が今日より前、またはレース日＝今日で
現在時刻（JST）が15:00以降の場合は win_prob / market_prob を更新しない
（表示オッズと betting_estimate の従来更新はそのまま行う）。
betting_formation（保存フォーメーション）は変更しない。
"""

import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

from odds_estimate import estimate_formation

# ============================================================
# 設定
# ============================================================
DATA_DIR = Path(__file__).parent / "DATA"
RACE_DIR = Path(__file__).parent / "DATA/races"
HEADERS  = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# ============================================================
# kichiuma からオッズ取得
# ============================================================
def fetch_race_page(race_id: str, date: str, no: str, id_: str):
    """
    kichiuma.net の出馬表ページを1回だけ取得し、BeautifulSoupのrace_form内tr一覧を返す。
    fetch_odds() と fetch_win_odds_by_no() の両方がこれを共有することで、
    同じページへの二重リクエストを防ぐ。
    戻り値: tr要素のリスト（取得失敗時は空リスト）
    """
    url = (f"https://kichiuma.net/php/search.php"
           f"?race_id={race_id}&date={date}&no={no}&id={id_}&p=rf")
    print(f"[ODDS] {url}")

    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.encoding = r.apparent_encoding
    except Exception as e:
        print(f"[ODDS ERROR] {e}")
        return []

    soup      = BeautifulSoup(r.text, "html.parser")
    race_form = soup.find("div", id="race_form")
    if not race_form:
        print("[ODDS] race_form が見つかりません")
        return []

    table = race_form.find("table")
    return table.find_all("tr")


def parse_odds_from_rows(rows) -> dict:
    """
    fetch_race_page() で取得した tr 一覧から {馬名: "オッズ (戦績)"} を組み立てる。
    """
    odds_dict = {}
    for row in rows:
        num_td   = row.find("td", class_=re.compile(r"W\d+"))
        horse_td = row.find("td", class_="horse_box")
        kisyu_td = row.find("td", class_="kisyu_box")
        if not num_td or not horse_td:
            continue

        # 馬名
        name_tag = horse_td.find("span", class_="RHName")
        name     = name_tag.get_text(strip=True) if name_tag else ""
        if not name:
            continue

        # テキストからオッズ取得
        text  = horse_td.get_text(separator=" ").replace("\u3000", " ")
        m     = re.search(r"\d{2}\.\dkg\s+([\d.]+)", text)
        odds  = m.group(1) if m else ""

        # 戦績（kisyu_box）
        kisyu_text = kisyu_td.get_text(separator="\n", strip=True) if kisyu_td else ""
        total = [0, 0, 0, 0]
        for line in kisyu_text.split("\n"):
            m2 = re.match(r"(\d+)-(\d+)-(\d+)-(\d+)", line.strip())
            if m2:
                for i in range(4):
                    total[i] += int(m2.group(i + 1))
        record = f"{total[0]}.{total[1]}.{total[2]}.{total[3]}" if sum(total) > 0 else ""

        odds_record = f"{odds} ({record})" if odds and record else odds
        odds_dict[name] = odds_record
        print(f"  {name}: {odds_record}")

    print(f"[ODDS] {len(odds_dict)}頭分のオッズ取得完了")
    return odds_dict


def parse_win_odds_by_no_from_rows(rows) -> dict[str, float]:
    """
    fetch_race_page() で取得した tr 一覧から {馬番(str): 単勝オッズ(float)} を組み立てる。
    馬連・3連複の想定オッズ計算（odds_estimate.estimate_formation）用。
    """
    odds_by_no: dict[str, float] = {}
    for row in rows:
        num_td   = row.find("td", class_=re.compile(r"W\d+"))
        horse_td = row.find("td", class_="horse_box")
        if not num_td or not horse_td:
            continue

        umaban = num_td.get_text(strip=True)
        if not umaban.isdigit():
            continue

        text = horse_td.get_text(separator=" ").replace("\u3000", " ")
        m    = re.search(r"\d{2}\.\dkg\s+([\d.]+)", text)
        if not m:
            continue
        try:
            odds_by_no[umaban] = float(m.group(1))
        except ValueError:
            continue

    print(f"[ODDS(no)] {len(odds_by_no)}頭分の単勝オッズ（馬番キー）取得完了")
    return odds_by_no


# ============================================================
# kichiuma からオッズ取得（互換用ラッパー。内部で1回のリクエストに統合）
# ============================================================
def fetch_odds(race_id: str, date: str, no: str, id_: str) -> dict:
    """
    kichiuma.net の出馬表ページから最新オッズを取得する。
    戻り値: {馬名: "12.3 (3.1.2.5)"} 形式の辞書
    """
    rows = fetch_race_page(race_id, date, no, id_)
    return parse_odds_from_rows(rows) if rows else {}


def fetch_win_odds_by_no(race_id: str, date: str, no: str, id_: str) -> dict[str, float]:
    """
    fetch_odds() と同じページから、馬連・3連複の想定オッズ計算に使うため
    {馬番(str): 単勝オッズ(float)} 形式で取得する（互換用ラッパー）。
    """
    rows = fetch_race_page(race_id, date, no, id_)
    return parse_win_odds_by_no_from_rows(rows) if rows else {}


def fetch_odds_and_win_odds(race_id: str, date: str, no: str, id_: str) -> tuple[dict, dict[str, float]]:
    """
    1回のHTTPリクエストで、{馬名: オッズ文字列} と {馬番: 単勝オッズfloat} の
    両方をまとめて取得する。main() ではこちらを使う。
    """
    rows = fetch_race_page(race_id, date, no, id_)
    if not rows:
        return {}, {}
    return parse_odds_from_rows(rows), parse_win_odds_by_no_from_rows(rows)



# ============================================================
# win_prob 再計算（2026-12-12追加）
# ============================================================
JST = timezone(timedelta(hours=9))


def _win_prob_guard_blocks(data: dict, now_jst: datetime) -> bool:
    """
    発走後汚染ガード。True の場合は win_prob / market_prob を更新しない。
    - レース日が今日（JST）より前
    - レース日＝今日で現在時刻（JST）が15:00以降
      （土曜17時・日曜15時の更新が遅延実行されると、発走後オッズで
        予想記録を書き換えてしまうため）
    レース日が読めない場合も安全側に倒してブロックする。
    """
    try:
        race_date = datetime.strptime(str(data.get("date", "")), "%Y/%m/%d").date()
    except (ValueError, TypeError):
        return True
    today = now_jst.date()
    if race_date < today:
        return True
    if race_date == today and now_jst.hour >= 15:
        return True
    return False


def recalc_win_probs(data: dict, win_odds_by_no: dict[str, float],
                     now_jst: datetime | None = None) -> bool:
    """
    最新の単勝オッズから prediction の market_prob / win_prob を再計算する。
    生成式（JRA_read_next.py の market_win_probs / blend_probs）と同じ:
      market_prob = 単勝オッズ逆数を正規化
      win_prob    = 正規化((1-b)*model_prob + b*market_prob)
    model_prob は保存値をそのまま使い、b は prediction_params.market_blend
    （無ければ0.5）。全馬分のオッズが揃わない場合は変更しない。
    summary の「勝率」（win_prob の複製表示）も合わせて更新する。
    betting_formation は変更しない。
    戻り値: 値を書き換えた場合 True
    """
    if now_jst is None:
        now_jst = datetime.now(JST)
    prediction = data.get("prediction") or []
    if not prediction or not win_odds_by_no:
        return False
    if _win_prob_guard_blocks(data, now_jst):
        print(f"[ODDS] win_prob再計算をガードで停止（発走後汚染防止）: "
              f"race_date={data.get('date')} now_jst={now_jst:%Y/%m/%d %H:%M}")
        return False

    # 全馬分のオッズが揃わない場合はブレンドしない（生成時と同じ原則）
    raw = {}
    for row in prediction:
        odds = win_odds_by_no.get(str(row.get("馬番")))
        if odds is None or odds <= 0:
            print(f"[ODDS] win_prob再計算を中止: 馬番{row.get('馬番')} のオッズが無い")
            return False
        raw[row["馬番"]] = 1.0 / odds
    total = sum(raw.values())
    if total <= 0:
        return False
    market = {k: v / total for k, v in raw.items()}

    params = data.get("prediction_params") or {}
    blend = params.get("market_blend", 0.5)
    try:
        b = max(0.0, min(1.0, float(blend)))
    except (TypeError, ValueError):
        b = 0.5

    blended = {}
    for row in prediction:
        no = row["馬番"]
        model = float(row.get("model_prob") or 0.0)
        blended[no] = (1 - b) * model + b * market.get(no, 0.0)
    btotal = sum(blended.values())
    if btotal <= 0:
        return False
    win_prob = {k: v / btotal for k, v in blended.items()}

    changed = False
    win_by_name = {}
    for row in prediction:
        no = row["馬番"]
        new_market = round(market[no], 4)
        new_win = round(win_prob[no], 4)
        if row.get("market_prob") != new_market or row.get("win_prob") != new_win:
            changed = True
        row["market_prob"] = new_market
        row["win_prob"] = new_win
        win_by_name[row.get("馬名", "")] = new_win
    # summary の「勝率」は win_prob の複製表示なので揃える
    for row in data.get("summary", []):
        name = row.get("馬名", "")
        if name in win_by_name and row.get("勝率") != win_by_name[name]:
            row["勝率"] = win_by_name[name]
            changed = True
    if changed:
        data["win_prob_updated"] = now_jst.strftime("%Y/%m/%d %H:%M")
        print(f"[ODDS] win_prob再計算: market_blend={b} "
              f"({now_jst:%Y/%m/%d %H:%M} JST時点のオッズ)")
    return changed


# ============================================================
# JSON 更新
# ============================================================
def update_json_odds(json_path: Path, odds_dict: dict, win_odds_by_no: dict[str, float] | None = None,
                     now_jst: datetime | None = None) -> bool:
    """
    既存の JSON ファイルのオッズ戦績を更新する。
    win_odds_by_no（馬番→単勝オッズ）が渡された場合は、
    JSON内の betting_formation（馬連BOX3点＋3連複10点）を使って
    想定オッズ（betting_estimate）も一緒に再計算する。
    あわせて prediction の market_prob / win_prob も最新オッズで再計算する
    （発走後汚染ガード付き。recalc_win_probs 参照）。
    now_jst はテスト用に現在時刻（JST）を注入するための任意引数。
    戻り値: 更新があった場合 True
    """
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    updated = False
    for row in data.get("pyxel", []):
        name = row.get("馬名", "")
        if name in odds_dict:
            new_odds = odds_dict[name]
            if row.get("オッズ戦績", "") != new_odds:
                row["オッズ戦績"] = new_odds
                updated = True

    # summary も更新
    for row in data.get("summary", []):
        name = row.get("馬名", "")
        if name in odds_dict:
            row["オッズ戦績"] = odds_dict.get(name, "")

    # 馬連・3連複の想定オッズを再計算
    # （単勝オッズは土日で何度も動くため、更新のたびに計算し直す。
    #   ※あくまで単勝オッズから逆算した理論値であり実際の市場オッズではない）
    formation = data.get("betting_formation")
    if formation and win_odds_by_no:
        umaren_combos     = [tuple(c) for c in formation.get("umaren", [])]
        sanrenpuku_combos = [tuple(c) for c in formation.get("sanrenpuku", [])]
        new_estimate = estimate_formation(
            win_odds_by_no, umaren_combos, sanrenpuku_combos,
            race_shape=data.get("race_shape"),
        )
        if new_estimate != data.get("betting_estimate"):
            data["betting_estimate"] = new_estimate
            updated = True

    # market_prob / win_prob を最新オッズで再計算（ガード付き）
    if win_odds_by_no and recalc_win_probs(data, win_odds_by_no, now_jst=now_jst):
        updated = True

    if updated:
        # 更新日時を記録
        data["odds_updated"] = datetime.now().strftime("%Y/%m/%d %H:%M")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"[ODDS] {json_path.name} を更新しました")
    else:
        print(f"[ODDS] {json_path.name} 変更なし")

    return updated


# ============================================================
# 処理対象 JSON を特定
# ============================================================
import os
from pathlib import Path
from datetime import datetime
import json

def find_target_jsons() -> list[Path]:
    """
    DATA/index.json の races 配列から
    今週・来週のレース JSON を返す。
    index.json が .html を持っていても .json に変換して処理する。
    """

    index_path = DATA_DIR / "index.json"
    if not index_path.exists():
        print("[ODDS] index.json が見つかりません")
        return []

    with open(index_path, encoding="utf-8") as f:
        index_data = json.load(f)

    races = index_data.get("races", [])
    today  = datetime.today()
    targets = []

    for race in races:

        # -----------------------------
        # ① stem から JSON 名を作る
        # -----------------------------
        stem = race.get("stem")
        if not stem:
            continue

        json_name = stem + ".json"
        json_path = RACE_DIR / json_name

        if not json_path.exists():
            continue

        # -----------------------------
        # ② stem の先頭6文字を YYMMDD として扱う
        # -----------------------------
        try:
            file_date = datetime.strptime(stem[:6], "%y%m%d")
            diff = abs((file_date - today).days)

            if diff <= 7:
                targets.append(json_path)
                print(f"[ODDS] 対象: {json_name} (開催日との差: {diff}日)")

        except ValueError:
            continue

    return targets


# def find_target_jsons() -> list[Path]:
#     """
#     DATA/ フォルダから今週・来週のレース JSON を返す。
#     index.json に登録されているファイルを対象とする。
#     """
#     index_path = DATA_DIR / "index.json"
#     if not index_path.exists():
#         print("[ODDS] index.json が見つかりません")
#         return []

#     with open(index_path, encoding="utf-8") as f:
#         files = json.load(f)

#     today    = datetime.today()
#     targets  = []
#     for fname in files:
#         json_path = RACE_DIR / fname
#         if not json_path.exists():
#             continue
#         # ファイル名の先頭 6 文字が日付 (YYMMDD)
#         try:
#             file_date = datetime.strptime(fname[:6], "%y%m%d")
#             # 今日から ±7日以内のファイルを対象
#             diff = abs((file_date - today).days)
#             if diff <= 7:
#                 targets.append(json_path)
#                 print(f"[ODDS] 対象: {fname} (開催日との差: {diff}日)")
#         except ValueError:
#             continue

#     return targets


# ============================================================
# race_id を JSON から取得
# ============================================================
def get_race_params_from_json(json_path: Path) -> tuple:
    """
    JSON ファイルから race_id 関連パラメータを取得する。
    JSON内の race_id フィールドを直接使用（RACE_SCHEDULE不要）。
    戻り値: (race_id, date_str, no, id_) or (None, None, None, None)
    """
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    race_id  = data.get("race_id", "")
    date_str = data.get("date", "")
    no       = data.get("race_no", "")
    id_      = data.get("venue_id", "")

    if not race_id or not date_str:
        print(f"[ODDS] {json_path.name} に race_id/date フィールドがありません")
        return None, None, None, None

    no = str(int(no)) if no else ""
    return race_id, date_str, no, id_


# ============================================================
# メイン
# ============================================================
def main():
    print(f"=== オッズ更新開始 {datetime.now().strftime('%Y/%m/%d %H:%M')} ===\n")

    targets = find_target_jsons()
    if not targets:
        print("更新対象の JSON がありません")
        return

    total_updated = 0
    for json_path in targets:
        print(f"\n--- {json_path.name} ---")
        race_id, date_str, no, id_ = get_race_params_from_json(json_path)
        if not race_id:
            print("  race_id 取得失敗。スキップします")
            continue

        odds_dict, win_odds_by_no = fetch_odds_and_win_odds(race_id, date_str, no, id_)
        if odds_dict:
            if update_json_odds(json_path, odds_dict, win_odds_by_no):
                total_updated += 1

    print(f"\n=== オッズ更新完了: {total_updated}ファイル更新 ===")


if __name__ == "__main__":
    main()
