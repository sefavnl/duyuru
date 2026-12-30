#!/usr/bin/env python3
"""
TEIAS KPSS 2026-2 Duyuru Takip Botu (Telegram Bildirimli)
Sadece Python standart kutuphanesini kullanir (ek paket gerektirmez).
"""

import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

TEIAS_URL = "https://www.teias.gov.tr/duyurular"
BASE_URL = "https://www.teias.gov.tr"
STATE_FILE = Path(__file__).parent / "state.json"

# Turkiye saati (UTC+3)
TR_TZ = datetime.timezone(datetime.timedelta(hours=3))

# Sitede halihazirda bulunan eski "Tercih Edecek Adaylar Icin Bilgi Notu" duyurusunun URL'si.
# Kelime yasagi yerine sadece bu spesifik URL haric tutulur; boylece yeni duyuru
# "Bilgi Notu" vb. bir ifade icerse bile kesinlikle kacirilmaz.
IGNORED_URLS = {
    "https://www.teias.gov.tr/duyurular/kpss-2026-2-merkezi-yerlestirme-doneminde-tesekkulumuzu-tercih-edecek-adaylar-icin-bilgi-notu",
}


def load_dotenv(path: Path = Path(__file__).parent / ".env") -> None:
    """Yerel calistirmada .env dosyasi varsa ortam degiskenlerini yukler."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def normalize_tr(text: str) -> str:
    """Turkce karakterleri ASCII kucuk harfe cevirir ve bosluklari duzenler."""
    replacements = str.maketrans(
        {
            "İ": "i",
            "I": "i",
            "ı": "i",
            "Ş": "s",
            "ş": "s",
            "Ğ": "g",
            "ğ": "g",
            "Ü": "u",
            "ü": "u",
            "Ö": "o",
            "ö": "o",
            "Ç": "c",
            "ç": "c",
        }
    )
    text = text.translate(replacements).lower()
    text = re.sub(r"\s+", " ", text).strip()
    return text


class AnnouncementParser(HTMLParser):
    """TEIAS duyurular sayfasindaki duyuru baslik ve linklerini ayiklar."""

    def __init__(self) -> None:
        super().__init__()
        self._in_a = False
        self._href = ""
        self._chunks: List[str] = []
        self.items: List[Dict[str, str]] = []
        self._seen_urls = set()

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag == "a":
            attr_map = dict(attrs)
            href = (attr_map.get("href") or "").strip()
            if href:
                self._in_a = True
                self._href = href
                self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_a:
            self._in_a = False
            title = re.sub(r"\s+", " ", "".join(self._chunks)).strip()
            href = self._href

            # Sadece gercek duyuru linklerini al
            is_announcement_href = (
                href.startswith("/duyurular/")
                or href.startswith(f"{BASE_URL}/duyurular/")
                or (
                    href.startswith(f"{BASE_URL}/")
                    and len(title) > 20
                    and "{" not in title
                )
            )
            if is_announcement_href and len(title) > 10 and "{" not in title:
                full_url = urllib.parse.urljoin(BASE_URL, href)
                if full_url not in self._seen_urls:
                    self._seen_urls.add(full_url)
                    self.items.append({"title": title, "url": full_url})


def fetch_announcements(retries: int = 3, timeout: int = 25) -> List[Dict[str, str]]:
    """TEIAS duyurular sayfasini ceker ve duyuru listesini dondurur."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
    }
    last_error: Optional[Exception] = None

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(TEIAS_URL, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            parser = AnnouncementParser()
            parser.feed(html)
            if not parser.items:
                raise RuntimeError("Sayfa yuklendi ancak hic duyuru ayiklanamadi.")
            return parser.items
        except Exception as exc:
            last_error = exc
            print(f"[UYARI] Deneme {attempt}/{retries} basarisiz: {exc}")
            if attempt < retries:
                time.sleep(3 * attempt)

    raise RuntimeError(f"TEIAS sayfasi cekilemedi: {last_error}")


def is_target_announcement(title: str, url: str = "") -> bool:
    """
    Baslik farkli cumlelerle yazilsa bile kacirmamak icin esnek eslesme kurallari:
    0) Sadece mevcut eski 'Tercih Edecek Adaylar Icin Bilgi Notu' URL'si haric tutulur.
    1) '2026-2', '2026/2' veya '2026 2' geciyorsa (KPSS yazmasa bile) -> YAKALA
    2) 'kpss' geciyorsa (yil yazmasa bile) -> YAKALA
    3) 'merkezi yerlestirme' geciyorsa -> YAKALA
    4) 'yerlesen' veya 'atanan' + ('aday' / 'evrak' / 'belge' / 'tesekkul' / 'duyuru') -> YAKALA
    """
    if url and url.rstrip("/") in IGNORED_URLS:
        return False

    norm = normalize_tr(title)

    # 1) 2026-2 / 2026/2 / 2026 2
    if re.search(r"2026\s*[-/\s]\s*2\b", norm):
        return True

    # 2) Herhangi bir yeni KPSS duyurusu
    if "kpss" in norm:
        return True

    # 3) Merkezi yerlestirme duyurusu
    if "merkezi yerlestirme" in norm:
        return True

    # 4) KPSS ve yil hic yazmasa bile "yerlesen/atanan adaylar/evrak/belge"
    has_placement_word = ("yerlesen" in norm) or ("atanan" in norm)
    has_context_word = any(
        w in norm for w in ("aday", "evrak", "belge", "tesekkul", "duyuru", "atama")
    )
    if has_placement_word and has_context_word:
        return True

    return False


def load_state() -> Dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "notified_urls": [],
        "last_heartbeat_date": "",
        "last_check_tr": "",
    }


def save_state(state: Dict) -> None:
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def send_telegram_message(text: str, token: str, chat_id: str) -> None:
    """Telegram Bot API ile mesaj gonderir."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if not body.get("ok"):
                raise RuntimeError(f"Telegram API hatasi: {body}")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Telegram HTTP {exc.code}: {err_body}") from exc


def escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def format_found_message(item: Dict[str, str], now_str: str, simulated: bool = False) -> str:
    prefix = "🧪 <b>[TEST SIMULASYONU]</b>\n" if simulated else "🚨 <b>DUYURU YAYINLANDI!</b>\n"
    return (
        f"{prefix}\n"
        f"📢 <b>{escape_html(item['title'])}</b>\n\n"
        f"🔗 <a href=\"{item['url']}\">Duyuruya Git</a>\n"
        f"🌐 <a href=\"{TEIAS_URL}\">Tum TEIAS Duyurulari</a>\n\n"
        f"🕒 Kontrol zamani: {now_str} (TSI)"
    )


def format_status_message(
    announcements: List[Dict[str, str]], now_str: str, reason: str
) -> str:
    latest = announcements[0] if announcements else {"title": "-", "url": TEIAS_URL}
    return (
        f"✅ <b>TEIAS Duyuru Botu Calisiyor ({escape_html(reason)})</b>\n\n"
        f"🔎 Beklenen <i>KPSS 2026-2 Yerlesen Adaylar</i> duyurusu henuz yayinlanmadi.\n"
        f"📋 Siteden okunan duyuru sayisi: <b>{len(announcements)}</b>\n\n"
        f"📌 Sitedeki en guncel duyuru:\n"
        f"• <a href=\"{latest['url']}\">{escape_html(latest['title'])}</a>\n\n"
        f"🕒 Kontrol zamani: {now_str} (TSI)"
    )


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="TEIAS KPSS 2026-2 Duyuru Takip Botu")
    parser.add_argument(
        "--test",
        action="store_true",
        help="Telegram'a aninda 'bot calisiyor' test mesaji gonderir.",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Duyuru gelmis gibi simulasyon yapar (eslesme testini dogrular).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Telegram mesaji gondermeden sadece ekrana yazdirir.",
    )
    args = parser.parse_args()

    send_test = args.test or os.getenv("SEND_TEST", "").lower() in ("1", "true", "yes")
    simulate = args.simulate or os.getenv("SIMULATE", "").lower() in ("1", "true", "yes")
    dry_run = args.dry_run
    heartbeat_hour_str = os.getenv("HEARTBEAT_HOUR", "9").strip()
    heartbeat_hour = int(heartbeat_hour_str) if heartbeat_hour_str.isdigit() else -1

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    now_tr = datetime.datetime.now(TR_TZ)
    now_str = now_tr.strftime("%d.%m.%Y %H:%M:%S")
    today_str = now_tr.strftime("%Y-%m-%d")

    print(f"[BILGI] Kontrol baslatildi: {now_str} (TSI)")

    announcements = fetch_announcements()
    print(f"[BILGI] {len(announcements)} duyuru cekildi.")
    print(f"[BILGI] En guncel duyuru: {announcements[0]['title']}")

    if simulate:
        fake_item = {
            "title": "KPSS 2026-2 Merkezi Yerleştirme Döneminde Teşekkülümüze Yerleşen Adaylar İçin Duyuru",
            "url": f"{TEIAS_URL}/kpss-2026-2-yerlesen-adaylar-test",
        }
        matched = is_target_announcement(fake_item["title"], fake_item["url"])
        print(f"[SIMULASYON] Sahte duyuru eslesti mi?: {matched}")
        if not matched:
            print("[HATA] Simulasyon duyurusu eslesmedi!")
            return 1
        msg = format_found_message(fake_item, now_str, simulated=True)
        if dry_run or not (token and chat_id):
            print("[DRY-RUN] Gonderilecek simulasyon mesaji:\n" + msg)
        else:
            send_telegram_message(msg, token, chat_id)
            print("[BILGI] Simulasyon mesaji Telegram'a gonderildi.")
        return 0

    state = load_state()
    notified_urls = set(state.get("notified_urls", []))
    state_changed = False

    matches = [
        item for item in announcements if is_target_announcement(item["title"], item["url"])
    ]
    new_matches = [item for item in matches if item["url"] not in notified_urls]

    print(f"[BILGI] Eslesen toplam duyuru: {len(matches)} | Yeni: {len(new_matches)}")

    if not dry_run and not (token and chat_id):
        print(
            "[HATA] TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID tanimli degil. "
            "Sadece kontrol etmek icin --dry-run kullanabilirsiniz."
        )
        return 1

    if new_matches:
        for item in new_matches:
            msg = format_found_message(item, now_str, simulated=False)
            if dry_run:
                print("[DRY-RUN] YENI DUYURU BILDIRIMI:\n" + msg)
            else:
                send_telegram_message(msg, token, chat_id)
                print(f"[BILGI] Bildirim gonderildi: {item['title']}")
                notified_urls.add(item["url"])
                state_changed = True
    else:
        if send_test:
            msg = format_status_message(announcements, now_str, reason="Manuel Test")
            if dry_run:
                print("[DRY-RUN] TEST MESAJI:\n" + msg)
            else:
                send_telegram_message(msg, token, chat_id)
                print("[BILGI] Manuel test mesaji Telegram'a gonderildi.")
        elif (
            heartbeat_hour >= 0
            and now_tr.hour == heartbeat_hour
            and state.get("last_heartbeat_date") != today_str
        ):
            msg = format_status_message(
                announcements, now_str, reason="Gunluk Durum Kontrolu"
            )
            if dry_run:
                print("[DRY-RUN] GUNLUK HEARTBEAT MESAJI:\n" + msg)
            else:
                send_telegram_message(msg, token, chat_id)
                print("[BILGI] Gunluk durum bildirimi gonderildi.")
                state["last_heartbeat_date"] = today_str
                state_changed = True

    if state_changed and not dry_run:
        state["notified_urls"] = sorted(notified_urls)
        state["last_check_tr"] = now_str
        save_state(state)
        print("[BILGI] state.json guncellendi.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
