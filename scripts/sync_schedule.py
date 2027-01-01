"""
3ハロンVII - schedule.json 自動更新スクリプト（netkeiba 重賞日程より）

netkeiba の重賞日程ページから (開催日・場・レース番号・レース名) を取得し、
schedule.json に未登録のレースだけを新規追加する。

・既存エントリ（race_name + date が一致するもの）は上書きしない
  （active/memo/work_slug を人が編集済みの可能性があるため）
・新規追加分は work_slug が分からないため空欄("")で追加する。
  → 追加された行は memo に "要work_slug設定" と入るので、
    調教データ取得(workout.py)に使う slug を手動で埋めてください。

⚠️ 注意:
  このスクリプトは netkeiba のページ構造の詳細な検証ができていない状態で
  作成している(fetch_result.pyと同様、実際のサイト構造にはある程度の
  柔軟性を持たせているが確実ではない)。初回実行時にログを確認し、
  想定通りに取得できているか確認してほしい。取得できなかった場合は
  KEIBA_DEBUG=1 を付けて実行すると生HTMLの断片を出力する。

実行方法:
    pip install requests beautifulsoup4
    python3 scripts/sync_schedule.py
"""
import json
import os
import re
import sys
import datetime

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("[エラー] requests / beautifulsoup4 が必要です: pip install requests beautifulsoup4")
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schedule_io import load_schedule, save_schedule

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEDULE_PATH = os.path.join(BASE, "schedule.json")
SCHEDULE_URL = "https://race.netkeiba.com/top/schedule.html?rf=race_list"

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
_DEBUG = os.environ.get("KEIBA_DEBUG") == "1"

_RACE_SUFFIX_WORDS = ["ステークス", "スペシャル", "特別", "記念", "賞典", "杯", "賞", "S"]


def _race_core(name):
    n = name
    if " " in n or "　" in n:
        n = re.split(r"[ 　]+", n)[-1]
    for suf in _RACE_SUFFIX_WORDS:
        if n.endswith(suf) and len(n) > len(suf):
            n = n[: -len(suf)]
            break
    return n.strip()


# JRAの重賞は年をまたいで同じレース名が繰り返されるため、
# schedule.json に既にある実績(work_slug)を「レース名の核 -> slug」の
# 辞書として使い、新規検出時もここから自動解決する。
# ここに無い(=本当に初出の)レースだけ work_slug が空欄になる。
KNOWN_SLUGS = {
    # 既存
    "フェブラリー": "february-stakes", "高松宮記念": "takamatsu-no-miya-kinen",
    "大阪杯": "osaka-hai", "桜花賞": "oka-sho", "皐月賞": "satsuki-sho",
    "天皇賞春": "tenno-sho-spring", "NHKマイルC": "nhk-mile-cup",
    "ヴィクトリアM": "victoria-mile", "優駿牝馬": "oaks", "ダービー": "derby",
    "目黒記念": "meguro-kinen", "安田記念": "yasuda-kinen", "宝塚記念": "takarazuka-kinen",
    "府中牝馬": "fuchu-himba-stakes", "しらさぎ": "shirasagi-stakes",
    "函館記念": "hakodate-kinen", "北九州記念": "kitakyushu-kinen", "七夕賞": "tanabata-sho",
    "小倉記念": "kokura-kinen", "関屋記念": "sekiya-kinen", "クイーン": "queen-stakes",
    "CBC賞": "cbc-sho", "中京記念": "chukyo-kinen", "札幌記念": "sapporo-kinen",
    "キーンランドC": "keeneland-cup", "新潟記念": "niigata-kinen",
    "セントウル": "centaur-stakes", "セントライト記念": "st-lite-kinen",
    "オールカマー": "all-comers", "スプリンターズ": "sprinters-stakes",
    "毎日王冠": "mainichi-osho", "秋華賞": "shuka-sho", "菊花賞": "kikka-sho",
    "天皇賞秋": "tenno-sho-autumn", "アルゼンチン共和国杯": "argentina-kyowakoku-hai",
    "エリザベス女王杯": "queen-elizabeth-2-cup", "マイルCS": "mile-championship",
    "ジャパンC": "japan-cup", "チャンピオンズC": "champions-cup",
    "阪神JF": "hanshin-juvenile-fillies", "朝日杯FS": "asahi-hai-futurity-stakes",
    "有馬記念": "arima-kinen",

    # 追加（2026年重賞・OP・ジャンプ）
    "中山金杯": "nakayama-kimpai",
    "京都金杯": "kyoto-kimpai",
    "フェアリーステークス": "fairy-stakes",
    "シンザン記念": "shinzan-kinen",
    "京成杯": "keisei-hai",
    "日経新春杯": "nikkei-shinshun-hai",
    "小倉牝馬ステークス": "kokura-himba-stakes",
    "アメリカジョッキークラブカップ": "american-jockey-club-cup",
    "プロキオンステークス": "procyon-stakes",
    "シルクロードステークス": "silk-road-stakes",
    "東京新聞杯": "tokyo-shimbun-hai",
    "きさらぎ賞": "kisaragi-sho",
    "クイーンカップ": "queen-cup",
    "小倉ジャンプステークス": "kokura-jump-stakes",
    "共同通信杯": "kyodo-tsushin-hai",
    "ダイヤモンドステークス": "diamond-stakes",
    "フェブラリーステークス": "february-stakes",
    "小倉大賞": "kokura-daishoten",
    "オーシャンステークス": "ocean-stakes",
    "チューリップ賞": "tulip-sho",
    "中山牝馬ステークス": "nakayama-himba-stakes",
    "弥生賞ディープインパクト記念": "yayoi-sho-deep-impact",
    "スプリングステークス": "spring-stakes",
    "フラワーカップ": "flower-cup",
    "ファルコンステークス": "falcon-stakes",
    "阪神大賞": "hanshin-daishoten",
    "マーチステークス": "march-stakes",
    "チャーチルダウンズカップ": "churchill-downs-cup",
    "阪神牝馬ステークス": "hanshin-himba-stakes",
    "アンタレスステークス": "antares-stakes",
    "福島牝馬ステークス": "fukushima-himba-stakes",
    "フローラステークス": "flora-stakes",
    "マイラーズカップ": "milers-cup",
    "京王杯スプリングカップ": "keio-spring-cup",
    "ユニコーンステークス": "unicorn-stakes",
    "エプソムカップ": "epsom-cup",
    "京都新聞杯": "kyoto-shimbun-hai",
    "NHKマイルカップ": "nhk-mile-cup",
    "新潟大賞": "niigata-daishoten",
    "東京ジャンプステークス": "tokyo-jump-stakes",
    "函館スプリントステークス": "hakodate-sprint-stakes",
    "ラジオNIKKEI賞": "radio-nikkei-sho",
    "函館2歳ステークス": "hakodate-2yo-stakes",
    "エルムステークス": "elm-stakes",
    "レパードステークス": "leopard-stakes",
    "新潟ジャンプステークス": "niigata-jump-stakes",
    "新潟2歳ステークス": "niigata-2yo-stakes",
    "キーンランドカップ": "keeneland-cup",
    "中京2歳ステークス": "chukyo-2yo-stakes",
    "札幌2歳ステークス": "sapporo-2yo-stakes",
    "チャレンジカップ": "challenge-cup",
    "ローズステークス": "rose-stakes",
    "阪神ジャンプステークス": "hanshin-jump-stakes",
    "神戸新聞杯": "kobe-shimbun-hai",
    "シリウスステークス": "sirius-stakes",
    "京都大賞": "kyoto-daishoten",
    "サウジアラビアロイヤルカップ": "saudi-arabia-royal-cup",
    "スワンステークス": "swan-stakes",
    "アルテミスステークス": "artemis-stakes",
    "ファンタジーステークス": "fantasy-stakes",
    "京王杯2歳ステークス": "keio-2yo-stakes",
    "京都ジャンプステークス": "kyoto-jump-stakes",
    "みやこステークス": "miyako-stakes",
    "武蔵野ステークス": "musashino-stakes",
    "デイリー杯2歳ステークス": "daily-2yo-stakes",
    "東京スポーツ杯2歳ステークス": "tokyo-sports-2yo-stakes",
    "京都2歳ステークス": "kyoto-2yo-stakes",
    "ステイヤーズステークス": "stayers-stakes",
    "中日新聞杯": "chunichi-shimbun-hai",
    "カペラステークス": "capella-stakes",
    "ターコイズステークス": "turquoise-stakes",
    "朝日杯フューチュリティステークス": "asahi-hai-futurity-stakes",
    "ホープフルステークス": "hopeful-stakes"
}

KNOWN_SLUGS_NORM = {_race_core(k): v for k, v in KNOWN_SLUGS.items()}


def infer_race_date(month, day, today=None):
    """月日だけの日程に年を付ける（年越し対応）。

    実行日を基準に、直近の未来側の日付として解釈する。
    例: 2026/12/30実行で1月4日 -> 2027/1/4（翌年）。
        2027/1/6実行で12月28日 -> 2027/12/28（同年）。
    実行日より14日以上過去になる場合は翌年として扱う
    （年末に翌年1月の日程が載るケース）。日程ページは未来分が
    中心のため、年明けに12月の日付があれば同年12月として扱う。
    """
    today = today or datetime.date.today()
    try:
        d = datetime.date(today.year, month, day)
    except ValueError:
        return None
    if (today - d).days > 14:
        d = datetime.date(today.year + 1, month, day)
    return d


def slugs_from_schedule(schedule):
    """既存schedule.jsonの実績から レース名の核->work_slug を作る。

    KNOWN_SLUGSの手書き表記と実績がずれる（例: nakayama-kinpai vs
    nakayama-kimpai）と調教URLが壊れるため、実績を優先する。
    同名レースが複数年ある場合は後のエントリ（新しい年）を優先。
    """
    out = {}
    for r in schedule.get("races", []):
        slug = (r.get("work_slug") or "").strip()
        if slug:
            out[_race_core(r["race_name"])] = slug
    return out


def resolve_work_slug(race_name, schedule_slugs=None):
    """レース名から work_slug を解決する。分からなければ None を返す。"""
    core = _race_core(race_name)
    if schedule_slugs and core in schedule_slugs:
        return schedule_slugs[core]
    if core in KNOWN_SLUGS_NORM:
        return KNOWN_SLUGS_NORM[core]
    # 前方一致・部分一致でも軽く探す(表記ゆれ対策)
    for k, v in KNOWN_SLUGS_NORM.items():
        if k in core or core in k:
            return v
    return None


def _http_get(url, timeout=10):
    r = requests.get(url, headers=_UA, timeout=timeout)
    r.raise_for_status()
    raw = r.content
    for enc in ("euc-jp", "cp932", "utf-8", r.apparent_encoding or "utf-8"):
        try:
            text = raw.decode(enc)
        except Exception:
            continue
        if ("レース" in text) or ("開催" in text):
            return text
    return raw.decode(r.apparent_encoding or "utf-8", errors="replace")


def fetch_grade_schedule():
    """
    netkeibaの重賞日程ページから重賞レースの一覧を取得する。
    戻り値: [{"date": "2026/9/6", "venue": "阪神", "race_no": "11", "race_name": "セントウルS"}, ...]

    ページ構造の想定(要検証):
      日付・場・レース名らしきテキストを含むリンク/行を広めに拾い、
      正規表現で "M月D日" や "M/D" 形式の日付とレース名を抽出する。
    """
    html = _http_get(SCHEDULE_URL)
    soup = BeautifulSoup(html, "html.parser")
    if _DEBUG:
        print(f"[DEBUG] ページ取得: {len(html)} 文字")

    races = []
    today = datetime.date.today()

    # 候補1: よくあるクラス名で行要素を探す
    rows = soup.select(".RaceList_DataItem, .Schedule_RaceList li, table tr")
    if _DEBUG:
        print(f"[DEBUG] 候補行数: {len(rows)}")

    date_re = re.compile(r"(\d{1,2})月(\d{1,2})日|(\d{1,2})/(\d{1,2})")

    for row in rows:
        text = row.get_text(" ", strip=True)
        if not text:
            continue
        m = date_re.search(text)
        if not m:
            continue
        if m.group(1):
            month, day = int(m.group(1)), int(m.group(2))
        else:
            month, day = int(m.group(3)), int(m.group(4))

        # レース名っぽい部分（カタカナ/漢字が続く塊）を大まかに抽出
        name_m = re.findall(r"[一-龠ぁ-んァ-ヴーA-Za-z0-9]{3,}(?:S|ステークス|記念|賞|杯|カップ|C)", text)
        if not name_m:
            continue
        race_name = name_m[-1]

        venue_m = re.search(r"(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)", text)
        venue = venue_m.group(1) if venue_m else ""

        raceno_m = re.search(r"(\d{1,2})\s*R", text)
        race_no = raceno_m.group(1).zfill(2) if raceno_m else ""

        d = infer_race_date(month, day, today)
        if d is None:
            continue
        races.append({
            "date": f"{d.year}/{d.month}/{d.day}",
            "venue": venue,
            "race_no": race_no,
            "race_name": race_name,
        })

    # 重複除去（同じ date+race_name）
    seen = set()
    uniq = []
    for r in races:
        key = (r["date"], r["race_name"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    if _DEBUG:
        print(f"[DEBUG] 抽出できたレース数: {len(uniq)}")
    return uniq


def main():
    if not os.path.exists(SCHEDULE_PATH):
        print(f"[警告] {SCHEDULE_PATH} が見つかりません。")
        return
    schedule = load_schedule(SCHEDULE_PATH)

    existing_keys = {(_race_core(r["race_name"]), r["date"]) for r in schedule.get("races", [])}
    # 同じレースが同じ年に2件入らないようにする（日付がずれても重複させない）
    existing_core_year = set()
    # 前年と月日まで同じエントリ（年末に前年日程ページを拾った疑い）の判定用
    existing_core_monthday = set()
    for r in schedule.get("races", []):
        try:
            rd0 = datetime.datetime.strptime(r["date"], "%Y/%m/%d").date()
        except (ValueError, KeyError):
            continue
        existing_core_year.add((_race_core(r["race_name"]), rd0.year))
        existing_core_monthday.add((_race_core(r["race_name"]), rd0.year, rd0.month, rd0.day))

    try:
        scraped = fetch_grade_schedule()
    except Exception as e:
        print(f"[警告] netkeibaからの日程取得に失敗しました: {e}")
        return

    schedule_slugs = slugs_from_schedule(schedule)
    today = datetime.date.today()
    added = []
    for r in scraped:
        # 過去レースの再追加防止（14日より前の日付は対象外）
        try:
            rd = datetime.datetime.strptime(r["date"], "%Y/%m/%d").date()
        except ValueError:
            continue
        if (today - rd).days > 14:
            continue
        # 60日より先は登録しない（週次同期は直近分だけで足りる。
        # 年末に前年の日程ページ全体を拾って翌年に移植する事故を防ぐ）
        if (rd - today).days > 60:
            continue
        core = _race_core(r["race_name"])
        if (core, rd.year) in existing_core_year:
            continue  # 同年・同レースは日付がずれていても重複登録しない
        # 年末実行で「翌年・前年と月日が完全一致」は、前年日程ページの
        # 移植の疑いが強いので見送る（年明けの同期で正しい日付が入る）
        if (today.month == 12 and rd.year == today.year + 1
                and (core, today.year, rd.month, rd.day) in existing_core_monthday):
            continue
        key = (core, r["date"])
        if key in existing_keys:
            continue  # 既に登録済み
        if not r["venue"] or not r["race_name"]:
            continue  # 情報不足はスキップ(誤検出対策)
        slug = resolve_work_slug(r["race_name"], schedule_slugs)
        schedule.setdefault("races", []).append({
            "race_name": r["race_name"],
            "date": r["date"],
            "venue": r["venue"],
            "race_no": r["race_no"] or "11",
            "work_slug": slug or "",
            "active": False,
            "memo": "" if slug else "要work_slug設定",
        })
        existing_keys.add(key)
        existing_core_year.add((core, rd.year))
        added.append((r["race_name"], bool(slug)))

    if added:
        save_schedule(schedule, SCHEDULE_PATH)
        resolved = [n for n, ok in added if ok]
        unresolved = [n for n, ok in added if not ok]
        if resolved:
            print("新規追加(work_slug自動解決): " + ", ".join(resolved))
        if unresolved:
            print("新規追加(work_slug要手動設定): " + ", ".join(unresolved))
    else:
        print("新規に追加するレースはありませんでした（取得0件、または既に登録済み）。")


if __name__ == "__main__":
    main()
