# TEİAŞ KPSS 2026-2 Duyuru Takip Botu

`https://www.teias.gov.tr/duyurular` sayfasını düzenli olarak kontrol eder ve **KPSS 2026-2 Merkezi Yerleştirme Döneminde Teşekkülümüze Yerleşen Adaylar İçin Duyuru** (veya benzer başlıklı yeni bir KPSS 2026-2 yerleştirme/atama duyurusu) yayınlandığı anda Telegram'dan bildirim gönderir.

## Özellikler
- Sitedeki mevcut **"KPSS 2026-2 ... Tercih Edecek Adaylar İçin Bilgi Notu"** duyurusunu otomatik olarak filtreler, yanlış alarm vermez.
- **GitHub Actions** üzerinde **tamamen ücretsiz** ve 7/24 çalışır (kredi kartı gerekmez, bilgisayarınızın açık kalmasına gerek yoktur).
- **Tek tıkla çalışma kontrolü**: Duyuru gelmemişken bile istediğiniz zaman test bildirimi veya duyuru simülasyonu gönderebilirsiniz.
- **Günlük sağlık bildirimi**: Her sabah saat 09:00'da (TSİ) "Bot aktif, duyuru henüz gelmedi" mesajı atarak çalıştığından emin olmanızı sağlar.

---

## Kurulum (5 Dakika)

### 1. Telegram Bot Token Alma
1. Telegram'da **@BotFather** botunu açın ve `/newbot` yazın.
2. Botunuza bir isim ve `bot` ile biten bir kullanıcı adı verin (örn. `teias_kpss_takip_bot`).
3. BotFather size bir **HTTP API Token** verecek. Bunu kaydedin.
4. Oluşturduğunuz yeni botun sohbetini açın ve **Start (Başlat)** butonuna basın (botun size mesaj atabilmesi için şarttır).

### 2. Telegram Chat ID Bulma
- Telegram'da **@userinfobot** (veya **@getmyid_bot**) botuna `/start` yazın; dönen `Id` sayısı sizin `TELEGRAM_CHAT_ID` değerinizdir.

### 3. Ücretsiz Sunucuda (GitHub Actions) Çalıştırma
1. GitHub'da yeni bir **Public** (herkese açık, tamamen sınırsız ücretsiz dakika için) repo oluşturun.
2. Bu klasördeki dosyaları repoya yükleyin (`.env` dosyasını asla yüklemeyin).
3. Repoda **Settings → Secrets and variables → Actions → New repository secret** yolunu izleyin ve şu 2 gizli değişkeni ekleyin:
   - `TELEGRAM_BOT_TOKEN` → BotFather'dan aldığınız token
   - `TELEGRAM_CHAT_ID` → Kendi Chat ID numaranız
4. Üst menüden **Actions** sekmesine girin → **TEIAS Duyuru Takip Botu**'nu seçin → **Run workflow** butonuna basın:
   - `send_test` işaretli olarak çalıştırırsanız Telegram'a anında **"Bot çalışıyor"** mesajı gelir.
   - `simulate` işaretli olarak çalıştırırsanız duyuru gelmiş gibi örnek bildirim gelir.

---

## Bilgisayarda Hızlı Test
`.env.example` dosyasını `.env` olarak kopyalayıp token ve chat ID bilgilerinizi yazdıktan sonra:

```powershell
# Sadece siteyi kontrol et (Telegram'a mesaj atmadan)
python bot.py --dry-run

# Telegram'a "bot çalışıyor" test mesajı gönder
python bot.py --test

# Duyuru gelmiş gibi Telegram'a simülasyon bildirimi gönder
python bot.py --simulate
```
