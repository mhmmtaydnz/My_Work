#!/usr/bin/env python3
"""
CISIA CEnT-S takvim izleyicisi.

Sayfadaki tabloyu belirli aralıklarla okur, bir önceki haliyle karşılaştırır
ve en ufak değişiklikte (yeni satır, silinen satır, herhangi bir hücrenin
değişmesi) Telegram'a mesaj gönderir.

Yalnızca Python standart kütüphanesi kullanılır, ek paket gerekmez.

Ortam değişkenleri:
  TELEGRAM_BOT_TOKEN   Telegram bot token'ı
  TELEGRAM_CHAT_IDS    Mesajın gideceği chat id'leri (virgülle ayrılmış)
  LOOP_MINUTES         Tek çalıştırmada kaç dakika boyunca izleneceği (varsayılan 0 = tek kontrol)
  CHECK_INTERVAL       Kontroller arası saniye (varsayılan 60)
  STATE_FILE           Durum dosyası (varsayılan state.json)
  GIT_COMMIT           "1" ise durum değiştiğinde state.json commit + push edilir
  DRY_RUN              "1" ise Telegram'a gönderilmez, mesaj ekrana yazılır
  SOURCE_FILE          Test için: sayfa yerine bu yerel HTML dosyası okunur

  CallMeBot sesli araması (isteğe bağlı):
  CALLMEBOT_USER          Aranacak Telegram kullanıcısı (@kullanici veya +90...).
                          Tanımlı değilse arama yapılmaz.
  CALL_LANG               Ses (varsayılan tr-TR-Standard-A)
  CALL_COOLDOWN_MINUTES   İki arama arasında en az kaç dakika olsun (varsayılan 5)
  CALL_RETRY_MINUTES      CallMeBot yoğunken yapılamayan arama kaç dakika boyunca
                          yeniden denensin (varsayılan 10)
  CALL_MODE               all: her değişiklikte ara (varsayılan)
                          important: yalnızca yeni satır eklendiğinde veya STATE
                          "NOT LONGER AVAILABLE" dışı bir değere geçtiğinde ara
"""

import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

URL = os.environ.get(
    "PAGE_URL",
    "https://testcisia.it/calendario.php?tolc=cents&l=gb&lingua=inglese",
)
STATE_FILE = os.environ.get("STATE_FILE", "state.json")
LOOP_MINUTES = float(os.environ.get("LOOP_MINUTES", "0"))
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "60"))
DRY_RUN = os.environ.get("DRY_RUN") == "1"
GIT_COMMIT = os.environ.get("GIT_COMMIT") == "1"
SOURCE_FILE = os.environ.get("SOURCE_FILE")
FAIL_ALERT_AFTER = int(os.environ.get("FAIL_ALERT_AFTER", "10"))

# GitHub Actions tanımsız secret/variable'ları boş metin olarak verir, bu yüzden "or".
CALLMEBOT_USER = (os.environ.get("CALLMEBOT_USER") or "").strip()
CALL_LANG = (os.environ.get("CALL_LANG") or "").strip() or "tr-TR-Standard-A"
CALL_COOLDOWN_MINUTES = float((os.environ.get("CALL_COOLDOWN_MINUTES") or "").strip() or "5")
CALL_MODE = (os.environ.get("CALL_MODE") or "").strip().lower() or "all"
if CALL_MODE not in ("all", "important"):
    print(f"UYARI: CALL_MODE='{CALL_MODE}' tanınmadı, 'all' kullanılıyor.", file=sys.stderr)
    CALL_MODE = "all"
# CallMeBot yoğunken ("FLOOD") yapılamayan arama en fazla bu kadar dakika yeniden denenir
CALL_RETRY_MINUTES = float((os.environ.get("CALL_RETRY_MINUTES") or "").strip() or "10")
CALL_TEXT_LIMIT = 256
CALLMEBOT_URL = "http://api.callmebot.com/start.php"

# Bu durumlara geçiş CALL_MODE=important'ta arama sebebi sayılmaz
UNAVAILABLE_STATES = {"NOT LONGER AVAILABLE", "NO LONGER AVAILABLE"}

# Satırı tanımlayan sütunlar (bunlar aynıysa aynı sınav oturumudur)
KEY_COLS = ["FORMAT", "UNIVERSITY", "CITY", "DATE"]

COL_TR = {
    "FORMAT": "Format",
    "UNIVERSITY": "Üniversite",
    "REGION / FOREIGN COUNTRY": "Bölge",
    "CITY": "Şehir",
    "BOOKINGS DEADLINE": "Son kayıt",
    "SEATS": "Kontenjan",
    "STATE": "Durum",
    "DATE": "Sınav tarihi",
}


# --------------------------------------------------------------------------- #
# Sayfayı okuma
# --------------------------------------------------------------------------- #
class CalendarParser(HTMLParser):
    """id="calendario" olan tablodaki başlıkları ve satırları toplar."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_table = False
        self.depth = 0
        self.headers = []
        self.rows = []
        self._row = None
        self._cell = None
        self._cell_tag = None
        self.full_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            if self.in_table:
                self.depth += 1
            elif attrs.get("id") == "calendario":
                self.in_table = True
                self.depth = 0
            return
        if not self.in_table:
            return
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = []
            self._cell_tag = tag
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag == "table" and self.in_table:
            if self.depth == 0:
                self.in_table = False
            else:
                self.depth -= 1
            return
        if not self.in_table:
            return
        if tag in ("td", "th") and self._cell is not None:
            text = " ".join("".join(self._cell).split())
            if self._row is not None:
                self._row.append((self._cell_tag, text))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and all(t == "th" for t, _ in self._row):
                self.headers = [x for _, x in self._row]
            elif self._row:
                self.rows.append([x for _, x in self._row])
            self._row = None

    def handle_data(self, data):
        self.full_text.append(data)
        if self.in_table and self._cell is not None:
            self._cell.append(data)


def fetch_html():
    if SOURCE_FILE:
        with open(SOURCE_FILE, encoding="utf-8", errors="replace") as f:
            return f.read()
    req = urllib.request.Request(
        URL,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept-Language": "en,it;q=0.8",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace")


def parse(page):
    """Sayfadan tablo satırlarını sözlük listesi olarak döndürür.

    Dönüş: (rows, note)
      rows: [{"FORMAT": ..., "UNIVERSITY": ..., ...}, ...]
      note: tablo yoksa sayfadaki durum yazısı ("No date available ..." gibi)
    Sayfa beklenmedik biçimdeyse ValueError fırlatır.
    """
    p = CalendarParser()
    p.feed(page)
    text = " ".join(" ".join(p.full_text).split())

    if p.headers:
        headers = [h.upper() for h in p.headers]
        rows = []
        for r in p.rows:
            if len(r) != len(headers):
                # "No date available" gibi tek hücreli satırlar
                continue
            rows.append(dict(zip(headers, r)))
        return rows, ""

    lower = text.lower()
    idx = lower.find("no date available")
    if idx == -1:
        idx = lower.find("nessuna data")
    if idx != -1:
        return [], text[idx: idx + 60].strip()

    raise ValueError("Takvim tablosu bulunamadı, sayfa yapısı değişmiş olabilir.")


def row_key(row):
    return " | ".join(row.get(c, "") for c in KEY_COLS)


# --------------------------------------------------------------------------- #
# Karşılaştırma
# --------------------------------------------------------------------------- #
def describe(row):
    parts = [
        f"<b>{esc(row.get('REGION / FOREIGN COUNTRY', '?'))}</b> ({esc(row.get('CITY', ''))})",
        f"{esc(row.get('FORMAT', ''))}, sınav {esc(row.get('DATE', ''))}, "
        f"son kayıt {esc(row.get('BOOKINGS DEADLINE', ''))}",
        f"Kontenjan: {esc(row.get('SEATS', ''))}, Durum: <b>{esc(row.get('STATE', ''))}</b>",
    ]
    return "\n".join(parts)


def esc(s):
    return html.escape(s or "", quote=False)


def diff(old_rows, new_rows, old_note, new_note):
    """Değişiklikleri olay listesi olarak döndürür.

    Her olay: {"kind": "new" | "change" | "removed" | "order" | "note",
               "msg": Telegram metni (HTML),
               "row": ilgili satır (varsa),
               "changes": [(sütun, eski, yeni), ...] (yalnızca "change")}
    """
    events = []
    old_map, new_map = {}, {}
    for r in old_rows:
        old_map.setdefault(row_key(r), []).append(r)
    for r in new_rows:
        new_map.setdefault(row_key(r), []).append(r)

    for k, rows in new_map.items():
        olds = old_map.get(k, [])
        for i, r in enumerate(rows):
            if i >= len(olds):
                events.append(
                    {"kind": "new", "row": r, "msg": "🆕 <b>Yeni tarih eklendi</b>\n" + describe(r)}
                )
                continue
            o = olds[i]
            changes = [
                (col, o.get(col, ""), r.get(col, ""))
                for col in sorted(set(o) | set(r))
                if o.get(col, "") != r.get(col, "")
            ]
            if changes:
                lines = [
                    f"{COL_TR.get(col, col)}: {esc(old) or '(boş)'} → <b>{esc(new) or '(boş)'}</b>"
                    for col, old, new in changes
                ]
                events.append(
                    {
                        "kind": "change",
                        "row": r,
                        "changes": changes,
                        "msg": "🔄 <b>Değişiklik</b>\n"
                        f"<b>{esc(r.get('REGION / FOREIGN COUNTRY', '?'))}</b> ({esc(r.get('CITY', ''))}), "
                        f"{esc(r.get('FORMAT', ''))}, sınav {esc(r.get('DATE', ''))}\n"
                        + "\n".join(lines),
                    }
                )
    for k, rows in old_map.items():
        news = new_map.get(k, [])
        for i, r in enumerate(rows):
            if i >= len(news):
                events.append(
                    {"kind": "removed", "row": r, "msg": "❌ <b>Tablodan kaldırıldı</b>\n" + describe(r)}
                )

    # Satır sırası değiştiyse (içerik aynı) bunu da bildir
    if not events and [row_key(r) for r in old_rows] != [row_key(r) for r in new_rows]:
        events.append(
            {"kind": "order", "msg": "↕️ Tablodaki satırların sırası değişti (içerik aynı)."}
        )

    if old_note != new_note:
        if new_note:
            events.append(
                {"kind": "note", "note": new_note, "msg": f"ℹ️ Sayfa yazısı: <b>{esc(new_note)}</b>"}
            )
        elif old_note:
            events.append(
                {
                    "kind": "note",
                    "note": "",
                    "msg": f"ℹ️ \"{esc(old_note)}\" yazısı kalktı, tablo yayında.",
                }
            )
    return events


# --------------------------------------------------------------------------- #
# Telegram
# --------------------------------------------------------------------------- #
def send_telegram(text):
    if DRY_RUN:
        print("---- TELEGRAM (dry run) ----\n" + text + "\n----------------------------")
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_ids = [c.strip() for c in os.environ.get("TELEGRAM_CHAT_IDS", "").split(",") if c.strip()]
    if not token or not chat_ids:
        print("UYARI: TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_IDS tanımlı değil.", file=sys.stderr)
        print(text)
        return
    # Telegram mesaj sınırı 4096 karakter, güvenli parçalara böl
    chunks, cur = [], ""
    for block in text.split("\n\n"):
        if len(cur) + len(block) + 2 > 3800:
            chunks.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + block
    if cur:
        chunks.append(cur)
    for chat in chat_ids:
        for chunk in chunks:
            data = urllib.parse.urlencode(
                {
                    "chat_id": chat,
                    "text": chunk,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": "true",
                }
            ).encode()
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(url, data=data, timeout=20) as r:
                        r.read()
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"Telegram gönderim hatası ({chat}): {e}", file=sys.stderr)
                    time.sleep(3)


# --------------------------------------------------------------------------- #
# CallMeBot sesli araması
# --------------------------------------------------------------------------- #
AYLAR = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]
DATE_RE = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b")


def spoken_date(s):
    """"12/01/2027" -> "12 Ocak". Tanınmayan biçim olduğu gibi kalır."""
    def repl(m):
        day, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return f"{day} {AYLAR[month - 1]}"
        return m.group(0)

    return DATE_RE.sub(repl, " ".join((s or "").split()))


def spoken_name(s):
    """Tamamı büyük harfli adları, ses motoru harf harf okumasın diye yumuşatır."""
    s = " ".join((s or "").split())
    return s.title() if s.isupper() else s


def spoken_value(s):
    """"---" gibi içi boş değerleri boş sayar."""
    s = " ".join((s or "").split())
    return s if any(ch.isalnum() for ch in s) else ""


def is_important(ev):
    """CALL_MODE=important için: yeni satır veya STATE'in müsait bir değere geçmesi."""
    if ev["kind"] == "new":
        return True
    if ev["kind"] == "change":
        for col, _old, new in ev["changes"]:
            state = " ".join(new.upper().split())
            if col == "STATE" and spoken_value(state) and state not in UNAVAILABLE_STATES:
                return True
    return False


def call_summary(ev):
    """Tek bir olayın sesli okunacak kısa özeti (sonunda nokta yok)."""
    kind = ev["kind"]
    if kind == "order":
        return "Satırların sırası değişti"
    if kind == "note":
        return "Sayfadaki yazı değişti" if ev.get("note") else "Tablo yayına girdi"

    row = ev["row"]
    where = spoken_name(row.get("UNIVERSITY", "")) or "Bilinmeyen üniversite"
    date = spoken_date(row.get("DATE", ""))
    if date:
        where += f", {date}"

    if kind == "new":
        state = spoken_value(row.get("STATE", ""))
        return f"{where}: yeni tarih eklendi" + (f", durum {state}" if state else "")
    if kind == "removed":
        return f"{where}: tablodan kaldırıldı"

    # Hücre değişikliği: en önemli iki sütunu söyle
    order = {"STATE": 0, "SEATS": 1, "BOOKINGS DEADLINE": 2}
    label = {"STATE": "durum", "SEATS": "kontenjan", "BOOKINGS DEADLINE": "son kayıt tarihi"}
    changes = sorted(ev["changes"], key=lambda c: order.get(c[0], 9))
    parts = []
    for col, _old, new in changes[:2]:
        name = label.get(col, COL_TR.get(col, col).lower())
        value = spoken_value(new)
        if col == "BOOKINGS DEADLINE":
            value = spoken_date(value)
        parts.append(f"{name} {value} oldu" if value else f"{name} bilgisi kalktı")
    return f"{where}: " + " ve ".join(parts)


def build_call_text(events):
    """Aramada okunacak metin. CallMeBot 256 karakterden fazlasını kesiyor."""
    n = len(events)
    # Hepsi sığmayabilir: önce önemli olanlar (yeni tarih, durumun açılması) okunsun
    events = sorted(events, key=lambda e: not is_important(e))
    text = "CEnT-S takviminde değişiklik var." if n == 1 else f"CEnT-S takviminde {n} değişiklik var."
    tail = " Ayrıntılar Telegram'da." if n > 1 else ""
    for i, ev in enumerate(events):
        piece = " " + call_summary(ev) + "."
        # İlk özet her zaman eklenir, sonrakiler yalnızca sığıyorsa
        if i > 0 and len(text) + len(piece) + len(tail) > CALL_TEXT_LIMIT:
            break
        text += piece
    if len(text) + len(tail) <= CALL_TEXT_LIMIT:
        text += tail
    if len(text) > CALL_TEXT_LIMIT:
        text = text[:CALL_TEXT_LIMIT].rsplit(" ", 1)[0].rstrip(" ,:;") + "."
    return text


def make_call(text):
    """CallMeBot üzerinden Telegram sesli araması başlatır.

    Dönüş: "ok"    arama istendi
           "retry" servis yoğun veya ulaşılamadı, sonra yeniden denenmeli
           "fail"  yeniden denemek anlamsız (kullanıcı yetki vermemiş)
    """
    params = {"user": CALLMEBOT_USER, "text": text, "lang": CALL_LANG, "rpt": "2", "cc": "no"}
    if DRY_RUN:
        print(
            "---- ARAMA (dry run) ----\n"
            f"Metin ({len(text)} karakter): {text}\n"
            f"URL: {CALLMEBOT_URL}?{urllib.parse.urlencode(dict(params, user='KULLANICI'))}\n"
            "-------------------------"
        )
        return "ok"
    # Depo herkese açık olduğu için kullanıcı adı ve CallMeBot yanıtı loglara yazılmaz.
    url = CALLMEBOT_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "cisia-monitor"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            body = r.read().decode("utf-8", errors="replace").lower()
    except Exception as e:  # noqa: BLE001
        # Hata metninde URL (dolayısıyla kullanıcı adı) geçebilir, yalnızca türü yazılır.
        print(
            f"[{now_tr()}] CallMeBot'a ulaşılamadı ({type(e).__name__}), yeniden denenecek.",
            file=sys.stderr,
        )
        return "retry"
    if "not authorized" in body:
        print(
            "UYARI: CallMeBot bu kullanıcıyı yetkili görmüyor. @CallMeBot_txtbot "
            "yetkilendirmesini ve CALLMEBOT_USER değerini kontrol edin.",
            file=sys.stderr,
        )
        return "fail"
    if "error" in body or "skipped" in body:
        # Ör. "Error: FLOOD - Too many users making calls at this time. This call was skipped."
        reason = "servis yoğun (FLOOD)" if "flood" in body else "servis hata bildirdi"
        print(
            f"[{now_tr()}] CallMeBot araması yapılamadı: {reason}, yeniden denenecek.",
            file=sys.stderr,
        )
        return "retry"
    print(f"[{now_tr()}] CallMeBot araması istendi ({len(text)} karakter).")
    return "ok"


def parse_time(value):
    """state.json'daki ISO zamanını okur, okunamazsa None."""
    try:
        t = datetime.fromisoformat(value or "")
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def maybe_call(state, events):
    """Koşullar uygunsa arar. Arama denendiyse True döndürür.

    Başarılı aramanın zamanı state["last_call"] içine yazılır. Servis yoğunsa
    metin state["pending_call"] içinde bekletilir ve sonraki kontrollerde
    retry_pending_call tarafından yeniden denenir.
    """
    if not CALLMEBOT_USER:
        print("CALLMEBOT_USER tanımlı değil, arama atlandı.")
        return False
    wanted = events if CALL_MODE == "all" else [e for e in events if is_important(e)]
    if not wanted:
        print("CALL_MODE=important: önemli değişiklik yok, arama yapılmadı.")
        return False
    now = datetime.now(timezone.utc)
    last = parse_time(state.get("last_call"))
    if last is not None and now - last < timedelta(minutes=CALL_COOLDOWN_MINUTES):
        print(f"Son aramadan bu yana {CALL_COOLDOWN_MINUTES:g} dakika geçmedi, arama atlandı.")
        return False
    text = build_call_text(wanted)
    result = make_call(text)
    state.pop("pending_call", None)
    if result == "ok":
        state["last_call"] = now.isoformat(timespec="seconds")
    elif result == "retry":
        state["pending_call"] = {"text": text, "since": now.isoformat(timespec="seconds")}
    return True


def retry_pending_call(state):
    """Bekleyen (yapılamamış) aramayı yeniden dener. State değiştiyse True döndürür."""
    pending = state.get("pending_call")
    if not pending:
        return False
    now = datetime.now(timezone.utc)
    since = parse_time(pending.get("since"))
    text = pending.get("text")
    if not CALLMEBOT_USER or not text or since is None:
        del state["pending_call"]
        return True
    if now - since > timedelta(minutes=CALL_RETRY_MINUTES):
        print(f"[{now_tr()}] Arama {CALL_RETRY_MINUTES:g} dakikadır yapılamadı, vazgeçildi.")
        del state["pending_call"]
        return True
    result = make_call(text)
    if result == "retry":
        return False
    del state["pending_call"]
    if result == "ok":
        state["last_call"] = now.isoformat(timespec="seconds")
    return True


# --------------------------------------------------------------------------- #
# Durum dosyası
# --------------------------------------------------------------------------- #
def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")
    if GIT_COMMIT:
        try:
            subprocess.run(["git", "add", STATE_FILE], check=True)
            r = subprocess.run(["git", "diff", "--cached", "--quiet"])
            if r.returncode != 0:
                subprocess.run(["git", "commit", "-m", "CISIA takvim durumu güncellendi"], check=True)
                subprocess.run(["git", "pull", "--rebase", "-q"], check=False)
                subprocess.run(["git", "push", "-q"], check=True)
        except Exception as e:  # noqa: BLE001
            print(f"Git commit/push hatası: {e}", file=sys.stderr)


def now_tr():
    return datetime.now(timezone.utc).astimezone().strftime("%d.%m.%Y %H:%M")


# --------------------------------------------------------------------------- #
# Ana akış
# --------------------------------------------------------------------------- #
def check_once(state):
    """Tek kontrol. Güncellenmiş state döndürür."""
    try:
        page = fetch_html()
        rows, note = parse(page)
    except Exception as e:  # noqa: BLE001
        fails = state.get("consecutive_failures", 0) + 1 if state else 1
        print(f"[{now_tr()}] Kontrol başarısız ({fails}): {e}", file=sys.stderr)
        if state is not None:
            state["consecutive_failures"] = fails
            if fails == FAIL_ALERT_AFTER:
                send_telegram(
                    "⚠️ <b>CISIA izleyici uyarısı</b>\n"
                    f"Sayfa art arda {fails} kez okunamadı.\nSon hata: {esc(str(e))}\n"
                    "Sorun düzelince tekrar haber vereceğim."
                )
                save_state(state)
        return state

    if state is None:
        state = {"rows": rows, "note": note, "consecutive_failures": 0, "updated": now_tr()}
        lines = [
            "✅ <b>CISIA CEnT-S takvim izleme başladı</b>",
            f"Şu an tabloda {len(rows)} satır var." if rows else f"Şu an tablo boş: {esc(note)}",
            "Bundan sonra en ufak değişiklikte haber vereceğim.",
        ]
        send_telegram("\n".join(lines))
        save_state(state)
        print(f"[{now_tr()}] İlk durum kaydedildi ({len(rows)} satır).")
        return state

    if state.get("consecutive_failures", 0) >= FAIL_ALERT_AFTER:
        send_telegram("✅ CISIA sayfası yeniden okunabiliyor, izleme devam ediyor.")

    events = diff(state.get("rows", []), rows, state.get("note", ""), note)
    had_failures = state.get("consecutive_failures", 0) > 0
    if events:
        header = f"🔔 <b>CEnT-S takviminde değişiklik</b> ({now_tr()})"
        footer = f'<a href="{URL}">Takvimi aç</a>'
        send_telegram(
            header + "\n\n" + "\n\n".join(e["msg"] for e in events) + "\n\n" + footer
        )
        # Arama yalnızca gerçek tablo değişikliklerinde yapılır (başlangıç ve
        # hata mesajlarında yapılmaz). last_call korunsun diye state güncellenir.
        if not maybe_call(state, events):
            retry_pending_call(state)
        state.update(rows=rows, note=note, consecutive_failures=0, updated=now_tr())
        save_state(state)
        print(f"[{now_tr()}] {len(events)} değişiklik bildirildi.")
    else:
        state["consecutive_failures"] = 0
        # CallMeBot yoğun olduğu için yapılamamış bir arama varsa yeniden dene
        retried = retry_pending_call(state)
        if had_failures or retried:
            save_state(state)
        print(f"[{now_tr()}] Değişiklik yok ({len(rows)} satır).")
    return state


def main():
    state = load_state()
    deadline = time.time() + LOOP_MINUTES * 60
    while True:
        state = check_once(state)
        if time.time() + CHECK_INTERVAL > deadline:
            break
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
