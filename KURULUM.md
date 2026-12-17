# CISIA CEnT-S Takvim İzleyici: Kurulum

Sistem, https://testcisia.it/calendario.php?tolc=cents&l=gb&lingua=inglese sayfasındaki tabloyu 30 saniyede bir kontrol eder. Yeni tarih eklenmesi, bir tarihin kaldırılması veya herhangi bir hücrenin (durum, kontenjan, son kayıt tarihi vb.) değişmesi durumunda Telegram'a mesaj gönderir. Mesajı kaçırmamak için bildirimi yüksek sesli yapmanız önerilir (6. adım). İsterseniz mesaja ek olarak Telegram üzerinden sesli arama da denenebilir (7. adım). Ücretsizdir ve bilgisayarınızdan bağımsız çalışır.

Kurulum yaklaşık 15 dakika sürer.

## 1. Telegram botu oluşturun

1. Telegram'da **@BotFather** hesabını açın ve `/newbot` yazın.
2. Bota bir ad verin (ör. `Firenze CISIA Takip`) ve sonu `bot` ile biten bir kullanıcı adı seçin (ör. `firenze_cisia_bot`).
3. BotFather size `123456789:ABCdef...` biçiminde bir **token** verir. Bunu bir kenara kaydedin.
4. Oluşturduğunuz botu Telegram'da açın ve **Başlat (Start)** butonuna basın, ardından ona herhangi bir mesaj yazın.

## 2. Chat ID'nizi öğrenin

1. Tarayıcıda şu adresi açın (TOKEN yerine kendi token'ınızı yazın):
   `https://api.telegram.org/botTOKEN/getUpdates`
2. Çıkan metinde `"chat":{"id":123456789` kısmındaki sayı sizin **chat ID**'nizdir.

Bildirimin bir ekip grubuna da gitmesini isterseniz botu gruba ekleyin, grupta bir mesaj yazın ve aynı adresi tekrar açın. Grup ID'si eksi işaretiyle başlar (ör. `-1001234567890`). Birden fazla ID'yi virgülle ayırarak yazabilirsiniz.

## 3. GitHub deposunu oluşturun

1. https://github.com adresinde hesap açın (yoksa).
2. Sağ üstteki **+** > **New repository**.
3. Ad olarak `cisia-monitor` yazın, **Public** seçin, **Create repository**.
   (Public seçilmesi önemli: herkese açık depolarda GitHub Actions dakikaları ücretsiz ve sınırsızdır. Depoda gizli bilgi bulunmaz, token'lar ayrı ve şifreli saklanır.)
4. Açılan sayfada **uploading an existing file** bağlantısına tıklayın ve bu klasördeki dosyaları sürükleyin:
   - `monitor.py`
   - `KURULUM.md`
   - `.github/workflows/cisia-monitor.yml`

   Not: `.github` klasörü gizli klasör olduğu için sürüklerken görünmeyebilir. Bu durumda **Add file > Create new file** deyin, dosya adı kutusuna `.github/workflows/cisia-monitor.yml` yazın ve dosyanın içeriğini yapıştırın.
5. **Commit changes** butonuna basın.

## 4. Token ve chat ID'yi ekleyin

1. Depoda **Settings > Secrets and variables > Actions > New repository secret**.
2. İki secret ekleyin:
   - Ad: `TELEGRAM_BOT_TOKEN`, değer: BotFather'dan aldığınız token
   - Ad: `TELEGRAM_CHAT_IDS`, değer: chat ID (birden fazlaysa virgülle)

## 5. Başlatın

1. Depoda **Actions** sekmesine gidin. Uyarı çıkarsa **I understand my workflows, go ahead and enable them** deyin.
2. Soldan **CISIA CEnT-S takvim izleyici** > **Run workflow** > **Run workflow**.
3. Bir dakika içinde Telegram'a "✅ CISIA CEnT-S takvim izleme başladı" mesajı gelir.

Bundan sonra sistem kendi kendine çalışır, başka bir şey yapmanıza gerek yoktur. Her çalıştırma yaklaşık 50 dakika sürer ve biterken bir sonrakini kendisi başlatır.

## 6. Bildirimi yüksek sesli yapın

Mesajın fark edilmesi için bot sohbetine özel, yüksek sesli bir bildirim ayarlayın. Bu ayar yalnızca telefondaki Telegram uygulamasında yapılabilir (tarayıcıdaki Telegram Web'de sohbete özel ses seçilemez).

Android:

1. Telegram'da bot sohbetini açın, sağ üstteki **⋮** menüsünden **Sessize al (Mute) > Özelleştir (Customize)** deyin.
2. **Ses (Sound)**: uzun ve yüksek bir zil seçin. **Titreşim (Vibrate)**: Uzun. **Önem (Importance)**: Acil (Urgent). **Akıllı Bildirimler (Smart Notifications)** varsa kapatın.
3. Telefon ayarlarında **Uygulamalar > Telegram > Pil**: **Kısıtlanmamış** seçin (telefon uykudayken bildirim gecikmesin).
4. Telefon ayarlarında **Bildirimler > Rahatsız Etmeyin > Uygulamalar**: Telegram'ı istisna olarak ekleyin.

iPhone:

1. Telegram'da bot sohbetini açın, üstteki bot adına dokunun, zil simgeli **Sessiz (Mute)** butonundan **Özelleştir (Customize)** deyin ve bir ses seçin.
2. iPhone **Ayarlar > Bildirimler > Telegram**: bildirimler ve sesler açık olsun.
3. **Ayarlar > Odak > Rahatsız Etme > Uygulamalar**: Telegram'ı izin verilenlere ekleyin.

Her iki telefonda da bot sohbetini sessize almayın, üste sabitleyin ve telefonun bildirim ses seviyesinin açık olduğundan emin olun. Bildirim sesi birkaç saniye sürer ve bir kez çalar; telefon araması gibi siz açana kadar çalmaz.

## 7. Sesli arama (isteğe bağlı, şu an güvenilir değil)

Not: Bu özellik ücretsiz CallMeBot servisine bağlıdır. Kurulum sırasında yapılan denemelerde servis her seferinde "Error: FLOOD - Too many users making calls" yanıtını verip aramayı atladı. Bu yüzden şimdilik kullanılmıyor; `CALLMEBOT_USER` secret'ını eklemezseniz sistem hiç arama denemez ve yalnızca mesaj gönderir. İleride denemek isterseniz adımlar aşağıdadır.

Değişiklik olduğunda Telegram mesajına ek olarak telefonunuz Telegram üzerinden aranır ve değişiklik Türkçe olarak sesli okunur (ör. "CEnT-S takviminde değişiklik var. Politecnico di Torino, 12 Ocak: durum AVAILABLE oldu."). Arama, ücretsiz CallMeBot servisiyle yapılır. Bu adımı atlarsanız sistem yalnızca mesaj gönderir.

1. **CallMeBot'a arama izni verin.** Aranacak Telegram hesabıyla şu ikisinden birini yapın:
   - Telegram'da **@CallMeBot_txtbot** hesabını açıp `/start` gönderin, veya
   - Tarayıcıda https://api2.callmebot.com/txt/login.php adresini açıp Telegram hesabınızla giriş yapın.
2. **Kullanıcı adınızı secret olarak ekleyin.** Depoda **Settings > Secrets and variables > Actions > New repository secret**:
   - Ad: `CALLMEBOT_USER`, değer: Telegram kullanıcı adınız (`@kullaniciadi`) veya uluslararası biçimde telefon numaranız (`+905xxxxxxxxx`)

   Telegram kullanıcı adınız yoksa Telegram'da **Ayarlar > Kullanıcı adı** bölümünden oluşturabilirsiniz. Telefon numarasıyla aramanın çalışması için numaranızın Telegram gizlilik ayarlarında görünür olması gerekebilir; kullanıcı adı daha sorunsuzdur.
3. **Telegram'da aramalara izin verin.** **Ayarlar > Gizlilik ve Güvenlik > Aramalar** bölümünde "Beni kimler arayabilir" seçeneği **Herkes** olmalı (veya CallMeBot hesabını istisnalara ekleyin).
4. **Deneyin.** Tarayıcıda şu adresi açın (kullanıcı adını kendinizinkiyle değiştirin). Birkaç saniye içinde telefonunuz çalmalı:
   `http://api.callmebot.com/start.php?user=@kullaniciadi&text=Deneme+aramasi&lang=tr-TR-Standard-A&rpt=2&cc=no`

Arama ayarları (isteğe bağlı): Aynı sayfada **Variables** sekmesinden **New repository variable** ile verilir. Hiçbirini eklemezseniz varsayılanlar geçerlidir.

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `CALL_MODE` | `all` | `all`: her değişiklikte arar. `important`: yalnızca yeni tarih eklendiğinde veya bir tarihin durumu "NOT LONGER AVAILABLE" dışında bir değere geçtiğinde (ör. AVAILABLE olduğunda) arar. Telegram mesajı her iki durumda da tüm değişiklikler için gelir. |
| `CALL_COOLDOWN_MINUTES` | `5` | İki arama arasındaki en kısa süre. Art arda dakikalarda değişiklik olursa her dakika aranmazsınız; aradaki değişiklikler yalnızca mesaj olarak gelir. |
| `CALL_LANG` | `tr-TR-Standard-A` | Okuyan ses. Diğer Türkçe sesler: `tr-TR-Standard-B` ... `tr-TR-Standard-E`. |

Notlar:

- **iOS'ta ses sorunu:** iPhone'da Telegram araması gelip açıldığı halde okunan sesin duyulmaması bilinen bir hatadır (CallMeBot ve Telegram iOS uygulaması kaynaklı). Arama yine de çalar, yani uyarı işlevini görür; ayrıntıyı Telegram mesajından okuyabilirsiniz. Sesi mutlaka duymak isterseniz aramayı Android cihazda veya bilgisayardaki Telegram'da açmayı deneyin.
- "İzleme başladı" mesajında ve "sayfa okunamadı" uyarılarında arama yapılmaz, yalnızca gerçek tablo değişikliklerinde aranırsınız.
- Okunan metin en fazla 256 karakterdir. Birden fazla değişiklik varsa sayısı söylenir ve sığdığı kadarı okunur, tamamı Telegram mesajındadır.
- CallMeBot ücretsiz ve üçüncü taraf bir servistir. Yoğun olduğunda aramayı atlar (deneme adresinde "Error: FLOOD - Too many users making calls" yazısı çıkar). Sistem bu durumda aramayı 10 dakika boyunca her kontrolde yeniden dener; yine de arama gecikebilir veya hiç gelmeyebilir. Asıl bildirim her zaman Telegram mesajıdır.
- Deneme adresinde "User not authorized" yazısı çıkarsa bu bölümün 1. maddesindeki izin verilmemiştir. "UserID:-1" çıkarsa CallMeBot hesabı telefon numarasından bulamamıştır; numara yerine kullanıcı adı (`@kullaniciadi`) kullanın.
- Aramayı kapatmak için `CALLMEBOT_USER` secret'ını silmeniz yeterlidir.

## Bilmeniz gerekenler

- **Kontrol sıklığı:** Sayfa 30 saniyede bir kontrol edilir (`cisia-monitor.yml` içindeki `CHECK_INTERVAL`). CISIA tabloyu yaklaşık 15 dakikada bir güncellediği için daha sık kontrol etmek ek kazanç sağlamaz. Her çalıştırma yaklaşık 50 dakika izler ve biterken bir sonrakini başlatır; iki çalıştırma arasında bir dakikaya yakın boşluk olur.
- **Çalıştığını kontrol etmek için:** Actions sayfasında en üstte sarı dönen (çalışan) bir satır olmalı ve yaklaşık 50 dakikada bir yeni satır eklenmeli. Arada görünen, birkaç saniye süren "Scheduled" satırları bekçidir: izleme zaten çalışıyorsa hiçbir şey yapmadan biter, çalışmıyorsa yeniden başlatır. GitHub bu zamanlanmış bekçiyi çok geç çalıştırabildiği için, en üstte çalışan satır yoksa beklemeden **Run workflow** ile elle başlatın.
- **Mesaj örneği:** "🔄 Değişiklik: Politecnico di Torino (TORINO), CENT@UNI, sınav 12/01/2027. Kontenjan: --- → 40, Durum: NOT LONGER AVAILABLE → AVAILABLE"
- **Sayfa okunamazsa:** Site art arda 10 kez okunamazsa (bakım, yapı değişikliği vb.) bir uyarı mesajı gelir; düzelince "yeniden okunabiliyor" mesajı gelir.
- **Durdurmak için:** Actions > CISIA CEnT-S takvim izleyici > sağ üstteki **...** > **Disable workflow**, ardından çalışan satırı açıp **Cancel workflow**. Yalnızca iptal etmek yetmez; bekçi izlemeyi yeniden başlatır. Yeniden açmak için **Enable workflow** ve **Run workflow**.
- **Son durum:** Depodaki `state.json` dosyası tablonun son bilinen halini ve son sesli aramanın zamanını tutar.
