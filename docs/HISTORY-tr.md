# Commerce Hub v0.18 — Büyük fotoğraf işleme

- Yükleme ve çıktı sınırları ayrıldı. JPG/PNG/WebP kaynaklar 64 megapiksel, kenar başına 16.000 px, dosya başına 20 MiB ve yükleme başına 40 MiB sınırına kadar kabul edilir.
- Büyük kaynaklar en-boy oranı korunarak en fazla 16 MP / 8000 px kenar boyutlu yerel düzenleme kopyasına indirgenir. JPEG'de uygun olduğunda azaltılmış çözünürlükte çözme kullanılır. Kopya 8 MiB sınırını geçerse tekrar orantılı küçültülür; PNG şeffaflığı korunur. Yerel kopyaların toplamı 32 MiB/yükleme. Bilgisayardaki orijinal fotoğraf değişmez.
- Hazırlama çıktısı önceki gibi 64–3000 px/kenar, JPG/PNG, 8 MiB sınırındadır. Daha büyük veya karmaşık PNG çıktıları için daha küçük boyut ya da JPG seçilebilir. Çıktı boyutu sessizce değiştirilmez.
- Bozuk dosya, animasyon, aşırı piksel ve dosya boyutları reddedilir. Pillow'un decompression bomb koruması devre dışı bırakılmaz. Diğer yükleme ve güvenlik sınırları değişmedi. Eski kaynak ve hazır görseller korunur.
- Demo: `python3 app.py --demo --port 8766`. Test: `python3 test_all.py`. Normal mod veritabanı aktarımı: `python3 upgrade.py ../commerce-hub-v0.17/data/commerce.sqlite3` (demo için gerekmez).

---

# Commerce Hub v0.17 — Görünüm ve bağlantı düzeltmesi

- Görsel stüdyoya ChatGPT'den gelen bağlantı testinde `utm_source=chatgpt.com` alanının reddedildiği birebir üretildi. Yalnızca izinli gezinme sayfalarındaki bilinen UTM etiketleri sunucuda ayrılır; gerçek parametreler, tekrar alanları ve işlem rotalarındaki güvenlik kontrolleri değişmez.
- Sağ üstte tek görünüm çubuğu: **Sol / Orta / Üst menü | Normal / Kompakt tablo | Açık / Koyu tema**. Seçili üç tercih görsel ve erişilebilir basılı durumla belirtilir. Küçük ekranlarda aynı grup simgelerle gösterilir.
- Giriş çerezi `SameSite=Strict` ve HttpOnly kalır. Sadece hassas olmayan üç görünüm tercihi artık `SameSite=Lax`, HttpOnly, 1 yıl süreyle saklanır. Bu sayede başka siteden üst düzey bağlantıyla aynı yerel adrese gelindiğinde tarayıcı tercihleri gönderebilir. Önceki sürümden alınabilen geçerli tercih çerezleri başarılı sayfa ziyaretinde yenilenir. İlk geçişte tarayıcı Strict çerezlerini göndermediyse tercihleri bir kez yeniden seçmek gerekir. Farklı tarayıcı profili, farklı adres adı (localhost / 127.0.0.1) veya çerez temizliği ayrı durumda varsayılanlara döner.
- CSRF, Host, Origin, giriş oturumu, yerel veri ve canlı işlem kilitleri korunur. UTM temizlik kuralı POST, görsel dosya ve ZIP uçlarına uygulanmaz. Harici ağ veya yeni bağımlılık eklenmedi.
- Demo: `python3 app.py --demo --port 8766`. Test: `python3 test_all.py`. Eski kalıcı veritabanını taşıyacaksan `python3 upgrade.py ../commerce-hub-v0.16/data/commerce.sqlite3`. Demo için gerekmez.
- Testler HTTP, form işaretleme ve çerez politikası doğrulamasıdır; gerçek tarayıcı görsel kontrolü ayrıca gerekir.

---

# Commerce Hub v0.16 — Çalışma alanı ve ürün stüdyosu

## Başlat

```bash
python3 app.py --demo --port 8766
```

- **Ctrl+K / Ara:** sayfa ve işlem adlarını filtrele; ok tuşlarıyla seçip Enter ile aç. Ürün adı, SKU veya barkod için Ürün kataloğunda ara düğmesini kullan. JavaScript kapalıysa Ara bağlantısı katalog ekranına gider.
- **Ürünler:** arama, sıralama ve 50 ürünlük sayfalar. Ürün adına ya da Düzenle'ye tıkla; aynı katalogda ayrıntı paneli açılır. Küçük ekranlarda panel üstte görünür.
- **Tabloyu düzenle:** stok ve maliyet hücrelerine yaz; Tab ve Enter/Shift+Enter ile ilerle. Excel'den bir veya iki sütun TSV olarak yapıştırılabilir; taşan/geçersiz yapıştırma hiç uygulanmaz. Önizle ve onayla. Her gönderim en fazla 50 değişiklik; tüm satırlar tek SQLite işlemi. Eski maliyet, stok ve para birimi uyuşmazsa hiçbir değişiklik olmaz. Bu işlem gerçek mağazaya gönderilmez.
- **Çoklu seçim:** satır kutuları ve sayfadaki tüm ürünler seçimi. Fiyat / komisyon düğmesi seçilen SKU'ları satış koşullarına taşır. Fiyat, iskonto, komisyon ve mevcut onaylı önizleme akışı aynen korunur. Sayfa değişiminde seçim temizlenir; satış koşullarında yeni planı oluşturana kadar tema/yerleşim değiştirirsen seçim yeniden yapılmalıdır. Tüm katalog için ayrı kapsam seçeneği mevcut.
- **Ürün hazırlama:** görsel adım göstergeleri, Kaydet ve görsellere geç, bağlamsal yardım, tekli veya toplu ekleme. Görselleri dosya seçimi veya sürükle-bırakla ekle; dosya adları ve boyut sınırları görünür. Dosyalar otomatik yüklenmez.
- **Canlı önizleme:** kayıtlı kaynak görsel için oran, piksel, dönüş, odak, ince kırpma ve sığdırma değişiklikleri tarayıcıda yaklaşık olarak görünür. Toplu kapsamda tek örnek görsel gösterilir. Kaynak korunur, gerçek çıktı Python/Pillow tarafından ayrı oluşturulur; önizleme kesin piksel eşitliği garantisi değildir.
- **Görünüm:** Sol, Orta, Üst menü; bağımsız açık/koyu tema; Görünüm menüsünde Normal/Kompakt tablo yoğunluğu. Tercihler yerel HttpOnly çerezlerde tutulur.
- **Yardım:** uygulama içi kullanım rehberi ve ilgili formlardaki kısa açıklamalar güncel.

## Güvenlik ve test

Tek gerçek JavaScript dosyası /assets/workspace.js olarak yerel sunucudan servis edilir. CDN, uzak font, analitik, API çağrısı, dış resim indirme veya tarayıcı dış ağ bağlantısı kullanılmaz. CSP: sadece aynı kaynak script, bağlantı (connect) yok, form/medya sınırları ve frame koruması. Önceki localhost/Host/Origin/CSRF, giriş kilidi, veri dosyası izinleri ve plan denetimleri korunur. Normal modda giriş yapılmadan yeni rotalar ve script erişilemez. JavaScript kapalıysa eski tekli kayıtlar, dosya yükleme, sunucu formları ve resim hazırlama çalışır; hızlı arama penceresi, seçili satır ve canlı önizleme gibi tarayıcı etkileşimleri çalışmaz. Bağımsız güvenlik denetimi veya canlı API doğrulaması yapılmadı.

Tek test komutu: `python3 test_all.py`. Python regresyonları, 12 çevrimdışı örnek kanal kontrolü ve Node kuruluysa saf JavaScript birim testleri çalışır. Node uygulamayı çalıştırmak için gerekmez; JS testleri için modern Node (18+) gerekir. Node yoksa JS_RESULT=NOT_RUN_NODE_MISSING ve sonuç INCOMPLETE olur. Bu testler gerçek tarayıcı etkileşim testi değildir; kullanıcı kendi tarayıcısında görsel kontrol ve klavye/sürükle-bırak denemesi yapmalıdır.

Kalıcı veriyi eski sürümden kopyalamak için (kaynak mevcutsa):
```bash
python3 upgrade.py ../commerce-hub-v0.15/data/commerce.sqlite3
```
Demo için taşıma gerekmez. Önceki dosyayı değiştirmez. Görseller için Pillow, Excel için openpyxl gerekebilir; aşağıdaki sürüm notlarındaki kurulum adımları geçerlidir.

---

# Commerce Hub v0.15 — Görünüm ve navigasyon

- Üst araç çubuğunda üç eşit boyutlu görsel seçim: **Sol / Orta / Üst**. Tek tıklama, ayrı Uygula düğmesi yok. Seçili düzen hem zemin/çerçeve hem erişilebilir basılı durumla gösterilir. Küçük ekranlarda düğmeler 44 px yüksekliğe çıkar; simge, kısa metin ve erişilebilir ad korunur.
- Navigasyon ve tema simgeleri tutarlı yerel SVG çizimleridir. Açık temada daha açık bir yan panel, koyu temada lacivert yüzey; fuşya vurgu, hardal durum rengi korunur.
- Görünüm seçimi aynı korumalı POST/CSRF akışını kullanır; geçerli yerel sayfaya döner ve temadan bağımsızdır. Yeni ağ erişimi, kütüphane veya canlı API izni yoktur.
- Çalıştır: `python3 app.py --demo --port 8766`. Tüm testler: `python3 test_all.py`. Kalıcı veriyi taşıyacaksan önce yeni bir veritabanı kopyası için `python3 upgrade.py ../commerce-hub-v0.14/data/commerce.sqlite3`.
- Tasarım yaklaşımı: Linear'ın Mart 2026 arayüz yenilemesi, Vercel Geist Switch, Apple Human Interface Guidelines, Shopify Polaris. Özgün uygulama kabuğu; başka bir ürünün birebir kopyası değil.

---

# Commerce Hub v0.14 — Ürün hazırlama merkezi (önceki sürüm)

## Kullanım

```bash
python3 app.py --demo --port 8766
```

- Sağ üstte **Menü** seçicisinden Sol menü, Orta menü veya Üst menü seçip Uygula'ya bas. Açık/koyu tema bağımsızdır; tercihler yerel çerezlerde saklanır.
- **Ürünler → Ürün hazırlama**: mevcut bir ürünü seç veya yeni ürün oluştur. Marka, genel kategori, açıklama ve özellikleri tek ekranda kaydet. Excel/CSV dosyası veya CSV satırlarını yapıştırarak yalnız yeni SKU'ları toplu ekle.
- **Görseller**: JPG/PNG/WebP dosyalarını tek ürün için çoklu seç; 10 görsel/ürün, 20 MB/dosya, 40 MB/yükleme (v0.18). Kaynak dosya bilgisayarda değiştirilmez. Uygulama güvenli biçimde yeniden kodlanmış, EXIF/diğer metadata içermeyen kaynak kopyası saklar. Hazırlanmış kopya ayrıdır.
- 1:1, 4:5, 3:4, 16:9 veya özel oran; 64–3000 px; kırpma, beyaz boşluk, odak, 90/180/270° dönüş ve yüzdeyle ince kırpma. Tek görsel, ürünün tüm görselleri veya katalogdaki en fazla 20 görsel/40 MB kaynak için aynı işlem uygulanabilir. Önce/sonra gösterilir; hazırlanmış JPG/PNG indirilebilir. Fotoğrafları ürüne eklerken tek ürün seçilir. Görsel kaldırma ayrıca onay gerektirir.
- Görsel araçları için Python Pillow gerekir. Linux Mint'te yüklü olup olmadığını `python3 -c "import PIL; print(PIL.__version__)"` ile kontrol et. Eksikse dağıtımın güncel paketlerini kullan: `sudo apt install python3-pil`. XLSX için gerekirse `sudo apt install python3-openpyxl`. Alternatif olarak Python sanal ortamında `pip install -r requirements.txt`. Test ortamında Pillow 13.0.0 ve openpyxl 3.1.5 kullanıldı. Pillow yoksa temel katalog, fiyat, finans ve simülasyon çalışır; resim araçları çalışmaz.
- **Satış koşulları**: tek SKU, satırlara yazılan çoklu SKU veya açıkça tüm katalog seçimi; tek kanal veya tüm mevcut kanal kayıtları. Satış fiyatı, iskonto, komisyon, kargo, diğer gider ve tek ürün/kanalda kanal kodu. İskonto/komisyon sabit tutar veya yüzde. Yüzde iskonto brüt fiyattan, yüzde komisyon iskonto sonrası fiyattan hesaplanır; kuruşa yuvarlanır. Bu varsayım genel modeldir, resmi komisyon tarifesi değildir. Yalnız tek kanal ve fiyatla eksik kanal kayıtları da oluşturulabilir.
- Önizleme, eski/yeni değer, tahmini katkı, negatif katkı uyarısı; açık onay ve eski kayıt denetimi olmadan kalıcı yerel değişiklik yok. Sabit tutarlar farklı para birimlerini birlikte değiştirirse engellenir. En fazla 1000 değişecek kanal kaydı/plan.
- **ZIP taslak dışa aktarımı**: tek ürün veya en çok 100 ürün / 40 MB görsel; JSON manifest, ürün bilgisi, kanal fiyatları ve hazır görsel dosyaları. Bu, hiçbir pazaryerinin resmi yükleme şablonu değildir. Hazırlanmış görsel varsa onu, yoksa kaynak kopyasını içerir.
- Yeni katalogdan listeleme simülasyonu oluşturulduğunda tamamlanmış marka/kategori profili kopyalanır; yerel görsel, dış API URL'si yerine geçmez. Gerçek pazaryeri kategori, marka, özellik ve görsel eşleme kuralları belgelenip ayrı doğrulanmalıdır.

## Veri ve güvenlik

Normal moddaki kimlik doğrulama, Host/Origin/CSRF, aynı-kaynak politika, dosya izinleri ve ağdan ayrılmış demo korunur. Yeni tablolar SQLite'a eklenir; önceki ürün, fiyat ve finans tabloları korunur. Dosyalar güvenli tür/boyut/piksel sınırlarından geçirilir; dış görsel URL'leri çekilmez. Canlı API yazması ve resmi kategori/komisyon/kampanya tarifeleri yoktur. Arayüzün gerçek tarayıcıda görsel kontrolü ayrıca gerekir. Pillow bağımlılığının güncellemeleri izlenmeli; sistem bağımsız güvenlik denetiminden geçmemiştir.

Demo dışında eski kalıcı veri ile devam edeceksen önce `python3 upgrade.py ../commerce-hub-v0.13/data/commerce.sqlite3` ile yeni sürüme ayrı kopya oluştur. Demo için gerekmez.

Tüm testler: `python3 test_all.py`. Pillow yoksa resim testleri atlanır ve rapor INCOMPLETE olur; diğer işlevlere etki etmez.

---

# Commerce Hub v0.13 — Sade kullanım ve tarayıcı form düzeltmesi

- Günlük menü: Genel bakış, Ürünler, Siparişler, Finans, Yardım. Otomasyon, listeleme, kanal verisi ve bağlantı yönetimi Gelişmiş araçlar altında; bunların ekranında menü otomatik açılır.
- Ana sayfa: üç gerçek yerel/test göstergesi, düşük stok ve günlük işlemler; teknik durum bilgisi isteğe bağlı açılır.
- Ürün içe aktarma, kanal fiyatları, test stokları ve ayrıntılı finans raporları açılır bölümlerde. Önceki işlemler ve veriler korunur.
- V0.12'de HTML yanıtlarının `no-referrer` başlığı normal tarayıcı form POST'larının Origin alanını null yapabiliyordu. Fetch standardındaki davranış nedeniyle geçerli formlar reddedilebiliyordu. Başlık `same-origin` oldu; null, farklı kaynak ve farklı yerel adres/port hâlâ reddedilir, CSRF ve oturum kilidi korunur.
- Testlerde gerçek HTML form alanları okunarak aynı-kaynak HTTP istekleri, tema çerezi, normal giriş/çıkış ve ürün güncellemesi kontrol edilir. Gerçek tarayıcı görsel testi ayrıca gerekir.

```bash
python3 app.py --demo --port 8766
python3 test_all.py
```

Kalıcı kayıt taşıma gerekiyorsa, önce `python3 upgrade.py ../commerce-hub-v0.12/data/commerce.sqlite3` ile yeni klasörde ayrı kopya oluştur. Demo için gerekmez. Canlı API yok; güvenlik sınırları aşağıda.

---

# Commerce Hub v0.12 — Operasyon masası ve yerel güvenlik

v0.11 işlevleri ve açık/koyu tema korunur. Tasarım, nötr yüzeyler, lacivert marka/aksiyon, az fuşya imza ve hardal uyarılara dayanır. Renk tek başına durum bildirmez. Gerçek satış, gelir, teslimat veya API sağlığı hakkında sahte göstergeler yoktur.

## Başlatma

```bash
python3 app.py --demo --port 8766
```

http://127.0.0.1:8766 — giriş kodu gerektirmeyen, ayrı geçici örnek veri. Normal moddan bağımsızdır; gerçek veri yüklemeyin. Demo bitince Ctrl+C.

Kalıcı yerel veriyle çalışmak için:

```bash
# Gerekirse önce eski DB'yi ayrı kopyaya taşı (hedef yoksa):
python3 upgrade.py ../commerce-hub-v0.11/data/commerce.sqlite3
python3 app.py --port 8766
```

Normal modda terminalde **bu başlatmaya özel yerel giriş kodu** yazdırılır. Tarayıcıda giriş ekranına bu kodu girin; API anahtarı değildir. Kod kaydedilmez; 30 dakika hareketsizlikte oturum kapanır. Sağ üstte Kilitle oturumu sonlandırır. Yeniden başlatınca yeni kod gerekir. Giriş kodunu veya terminaldeki kodu içeren ekran görüntüsünü paylaşmayın. Demo moduna geçmek için normal sunucuyu Ctrl+C ile durdurun.

## v0.12 güvenlik kapsamı

- 127.0.0.1 ile sınırlı yerel sunucu. Normal modda giriş kodu, geçici sunucu tarafı oturumlar, HttpOnly/SameSite=Strict çerez, beş hatalı denemeden sonra kısa bekleme, oturum kilidi. HTTP loopback olduğundan Secure çerez kullanılmaz; LAN'a, proxy'ye veya internete açmayın. Giriş kodu ve çerezler veritabanında saklanmaz.
- Host/Origin izin listesi, CSRF, CSP, no-store HTML, same-origin referrer politikası, istek boyutu sınırı ve ham HTTP istek loglarının kapatılması. Bu, tam denetim günlüğü değildir.
- Linux/POSIX varsayılan veri dizini 0700, DB ve mevcut yan dosyalar 0600; sembolik ve sabit dosya bağlantıları reddedilir. Özel DB yolu kullanıyorsanız üst dizinin izinlerini ve sahipliğini kendiniz güvenceye alın. Windows ACL desteği eklenmedi.
- SQLite şifrelenmiş değildir; disk şifreleme ve özel yedekleri kullanıcı yönetir. Aynı işletim sistemi hesabını veya bilgisayarı ele geçiren saldırgana karşı yerel kilit garanti sunmaz.
- Panel dış ağ isteği yapmaz. Mevcut ayrı salt-okunur CLI'nin API anahtarları yalnızca işlem belleğinde tutulur; kalıcı anahtar kasası oluşturulmamıştır. Gerçek API doğrulaması ve bağımsız güvenlik denetimi yapılmadı. Python HTTPServer hâlâ geliştirme sunucusudur; çok kullanıcılı, uzak erişimli veya üretim sistemi olarak dağıtmayın.
- Canlı erişim öncesi öncelik: belgeli test hesabı ile salt-okunur doğrulama, sır saklama gerekiyorsa OS anahtarlığı, sunucu sertleştirme ve bağımlılık denetimi, güvenli yedek/geri yükleme provası. Otomatik canlı yazma henüz yoktur.

Tüm çevrimdışı testler: `python3 test_all.py`. Geçmiş sürüm özellikleri ve CLI belgeleri aşağıda korunmuştur.

---

# Önceki sürüm notları: Commerce Hub v0.11 — Açık/koyu tema ve kullanım rehberi

Bu sürüm v0.10'un bütün işlevlerini korur. Marka tasarımı fuşya–hardal–lacivert olarak değişti. Açık modda rahat okunan nötr yüzeyler, koyu modda lacivert yüzeyler, hardal yardımcı öğeler ve fuşya aksiyonlar kullanılır. Başarı, uyarı ve hata renkleri ayrı anlam taşır; temalar okunabilirlik için metin/zemin kontrastı kontrolünden geçirilmiştir.

- Sağ üstteki **Koyu mod / Açık mod** düğmesi tüm menülerde çalışır. Tarayıcı tercihi bir yıl boyunca kendi yerel çerezinde saklar; çerezler silinirse varsayılan açık temaya dönülür. Veritabanı ve API bağlantıları etkilenmez.
- Sol menüdeki **Kullanım rehberi** ekranı beş adımlı demo turu, her modülün kullanım adımları, kanal durumları, güvenlik sınırları, sık sorulanlar ve terminal komutlarını içerir.
- Yeni tema için harici ağ kaynağı, JavaScript veya paket gerekmez.

```bash
python3 app.py --demo --port 8766
```

Tarayıcıdan http://127.0.0.1:8766 adresine gir. Demo için eski veriyi taşımak gerekmez. Normal modda eski kalıcı veritabanını kopyalamak istersen önce önceki sunucuyu kapat:

```bash
python3 upgrade.py ../commerce-hub-v0.10/data/commerce.sqlite3
python3 app.py --port 8766
```

Kaynak veritabanı korunur, hedef varsa üzerine yazılmaz. v0.10'da yalnız demo kullandıysan eski kalıcı dosya olmayabilir; bu durumda taşıma yapma.

Canlı API doğrulanmadı; yazma adaptörleri mevcut değil. Rehberde bu sınırlar açıklanır.

Tüm regresyon: `python3 test_all.py`.

---

## Önceki sürüm

# Commerce Hub v0.10 — Kullanıcı dostu arayüz / Dashboard & offline demo

v0.9 çekirdeği ve bütün önceki işlevler korunur. Bu sürüm yalnızca ortak yönetim arayüzü ve ayrı demo ortamı ekler. Canlı API doğrulaması veya canlı pazaryeri yazma yeteneği eklenmemiştir.

## Tek komutla demo

```bash
python3 app.py --demo --port 8766
```

Tarayıcıdan `http://127.0.0.1:8766` adresini aç. **Ek paket veya API anahtarı gerektirmez.** Demo ayrı bir geçici SQLite veritabanı kullanır; mevcut `data/commerce.sqlite3` dosyasını açmaz. Normal kapanışta (Ctrl+C) geçici veritabanı silinir; tekrar başlatıldığında temiz örnekler yüklenir. Demo sırasında yalnızca sentetik veri girin. Zorla süreç öldürülürse geçici klasör kalabilir. `--demo` ile `--db` birlikte kullanılamaz.

Hazır 8 örnek ürün, 6 satış kanalı, 16 yerel kanal fiyatı, 3 test siparişi, örnek finans hareketleri, 6 kanal okuma görünümü, stok/fiyat planı ve 12 tamamlanmış sahte ilan içeren örnek kuyruk bulunur. Panellerin veri kümeleri önceki sürümlerde olduğu gibi birbirinden bağımsızdır.

- Genel bakış: stok ve ürün sayaçları, satış kanalları, hızlı bağlantılar ve düşük stok uyarıları.
- Ürün kataloğu: SKU/ad/barkod araması, ürün düzenleme, Excel/CSV ve kanal fiyatları.
- Siparişler: test siparişleri ve test stokları, iptal denemeleri.
- Finans ve hakediş: örnek finans veya manuel dosya verileri.
- Stok & fiyat: kural, önizleme, test uygulaması.
- Toplu listeleme: 6 kanal simülasyonu, plan, kuyruk ve işlem geçmişi.
- Kanal veri merkezi: örnek/dosya/API okuma kopyaları, yalnız yerel eşleme.
- Satış kanalları: entegrasyon durumu ve elle yeni kanal ekleme.

Normal çalışma: `python3 app.py --port 8766`. Önceki verileri taşımak istenirse önce eski paneli kapatın ve `python3 upgrade.py ../commerce-hub-v0.9/data/commerce.sqlite3` komutunu kullanın; hedef varsa üzerine yazılmaz. Demo için taşıma gerekli değildir.

Tüm testler: `python3 test_all.py`. Arayüz internet erişimi veya JavaScript gerektirmez. Dört salt-okunur HTTP adaptörü ve iki dosya köprüsü önceki durumdadır; canlı API erişimi ve gerçek mağazaya yazma hâlâ doğrulanmamış / kapalıdır.

---

## Önceki sürümlerin dokümantasyonu (v0.9 ve öncesi)

# E-Ticaret Merkezi — v0.9
Geliştirme sürümü. Sektör bağımsız, yerel, ücretsiz dağıtım hedefli bir e-ticaret yönetim aracı. Proje adı ve lisans geçici olarak belirlenmemiştir.

## Başlatma

Python 3.10+ gerekir. ZIP'i ayıklayın. Önceki sunucuyu Ctrl+C ile durdurun. Yeni klasöre girin ve bütün testleri tek seferde çalıştırın.

```bash
cd ~/İndirilenler
unzip -n commerce-hub-v0.9.zip
cd commerce-hub-v0.9
python3 test_all.py
```

Tüm testler geçtikten sonra, mevcut verilerle devam etmek istiyorsanız en son kullandığınız sürümün veritabanını kopyalayın. Örneğin v0.8 uygulamasını açıp veri oluşturduysanız:

```bash
python3 upgrade.py ../commerce-hub-v0.8/data/commerce.sqlite3
```

Sadece v0.8'in testlerini çalıştırdıysanız o sürümde gerçek veri dosyası oluşmamış olabilir. Kaynak yolu son gerçekten kullandığınız sürüme göre değiştirin. Yeni kurulumda bu adımı atlayın. Sonra:

```bash
python3 app.py --port 8766
```

upgrade.py eski dosyayı salt-okunur açıp SQLite backup işlemiyle kopyalar. Hedef dosya zaten varsa işlem durur; hiçbir dosyanın üzerine yazılmaz. Kaynak veritabanı değiştirilmez. Yeni kurulumda upgrade.py adımını atlayın. Bundan sonraki açılışlarda yalnızca python3 app.py --port 8766 yeterli.

Tarayıcı: http://127.0.0.1:8766
Varsayılan veritabanı: data/commerce.sqlite3. Alternatif için --db DOSYA.
Bu sunucu yalnızca yerel geliştirme içindir. İnternete açmayın.


## V0.6 — tek seferde toplu doğrulama

**Altı kanalın tamamı ortak okuma modeline bağlıdır. Bunların dördünde HTTP API okuma adaptörü, ikisinde gerçek API sözleşmesi bulunana kadar yerel dosya köprüsü vardır.** Aktif mağaza bağlantısı yok; canlı/SIT/sandbox çağrıları yapılmadı.

```bash
python3 test_all.py
```

Tek komut önce altı kanalın 12 sentetik ürün/sipariş kontrolünü, ardından tüm regresyon testlerini yürütür. Dış DNS/bağlantılar test sırasında engellenir; uygulamanın kendi HTTP testleri loopback üzerinde çalışır. Son satır RESULT=PASS, FAIL veya INCOMPLETE gösterir. Bir test atlanmışsa tüm testler geçti denmez; örneğin XLSX için openpyxl gerekebilir. Kurmak isterseniz aşağıdaki sanal ortam yönergesini izleyin ve `.venv/bin/python test_all.py` çalıştırın.

Yalnız 12 kanal/servis örneğini çalıştırmak için:

```bash
python3 -m marketplace check-all
```

Bu komut yalnız sentetik örnekler içindir, --live ile çalışmaz. Başarısız bir kontrol diğer kanalların çalışmasını kesmez; çıkış kodu sıfır değilse sorunlu servis listelenir. Dosya köprüleri de örnekle denenir; bu sonuç onların gerçek Pazarama/Getir API yanıtını doğrulamaz.

## Excel / CSV

Panelde örnek CSV veya XLSX dosyasını indirip doğrudan yükleyebilirsiniz. Üç sahte ürün hazırdır. Excel'in UTF-8 CSV çıktısı da çalışır (virgül veya noktalı virgül ayırıcı). Sütunlar:

| sku | name | barcode | currency | cost | stock |
| --- | --- | --- | --- | --- | --- |
| URUN-001 | Örnek ürün | 0000123 | TRY | 65.50 | 5 |

Başlıklar şablonla aynı olmalı. XLSX'te SKU ve barkodu metin olarak koruyun. Formül, birden çok çalışma sayfası, .xls ve makrolu dosyalar desteklenmez. 5 MB / 5000 satır sınırı. Mevcut SKU veya dosyada tekrarlanan SKU varsa tüm aktarım iptal edilir; hiçbir mevcut kayıt güncellenmez. Farklı pazaryerlerinin kendi Excel şablonlarını doğrudan tanıma henüz yoktur.

CSV ve diğer özellikler için Python haricinde paket gerekmez. Doğrudan XLSX yüklemek için openpyxl gereklidir. Sistemde yoksa sanal ortamla kurun:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --port 8766
```

Linux Mint'te venv yoksa python3-venv işletim sistemi paketinin kurulması gerekebilir. İnternet paket kurulumu sırasında gerekebilir; panel çevrimdışıdır; API komutu varsayılan olarak sentetik örnek kullanır.

## İlk test senaryosu

1. Panelden örnek CSV (veya XLSX) indirin ve içe aktarın. İkisinde de aynı SKU'lar vardır; birini seçin.
2. Sipariş simülasyonu bölümünde **Yeni test oturumu oluştur** düğmesine basın.
3. Trendyol kanalında DEMO-002 ürününden 1 adet, DEMO-A kimliğiyle test siparişi oluşturun. Kalan test stoku 0 olur.
4. Aynı siparişi tekrar gönderin: stok 0 kalır, işlem tekrar sayılır.
5. Hepsiburada kanalında DEMO-002 ürününden 1 adet, DEMO-B kimliğiyle sipariş deneyin: stok yetersiz olduğu için reddedilir.
6. DEMO-A siparişini iptal edin: test stoku 1 olur. Tekrar iptal stok artırmaz. Hepsiburada siparişi artık kabul edilebilir.
7. Gerçek katalogdaki fiziksel stok her zaman 1 kalır.
8. Yeni test oturumu eski oturumu ve siparişleri koruyarak güncel katalogdan ayrı kopya alır.

Bu test tüm mevcut manuel kanallarda ve eklenen özel kanallarda kullanılabilir. Önceki test oturumlarına paneldeki bağlantılardan erişilir (son 50 oturum bağlantısı gösterilir).

### Trendyol v2 sınırlı sentetik örneği

[sipariş paketi dokümanı](https://developers.trendyol.com/docs/sipari%C5%9F-paketlerini-%C3%A7ekme-getshipmentpackages) içindeki content, shipmentPackageId, orderNumber, status, lines, barcode ve quantity alanları kullanılır. samples/trendyol-created-demo.json sentetik örneği kişisel veri içermez. Yeni test oturumunda JSON'u panel alanına yapıştırın.

Bu yalnızca bir adet Created paketinin kısıtlı normalizasyon testidir. Gerçek hizmetten yanıt alınmadı; bütün API sözleşmesini doğrulamaz. Paket bölünmesi ve lineId bazlı değişiklikler, bu simülatörde çok sayfalı cevap, diğer durumlar, komisyon/finans alanları ve canlı yetkilendirme ele alınmaz. V0.5 okuma adaptörü ayrı modüldür. Diğer beş kanal özel API şekliyle doğrulanmadı, ortak modelde manuel simüle edilir.

## Korunan v0.1 / v0.2 özellikleri

- Genel ürün kataloğu, manuel fiziksel stok ve barkod.
- Sınırsız yeni manuel satış kanalı; başlangıçta altı kanal.
- SKU + kanal bazında fiyat, satıcı indirimi, komisyon, kargo, diğer gider.
- Birim katkı tahmini = fiyat − satıcı indirimi − komisyon − kargo − diğer gider − ürün maliyeti.
- Aynı para birimi ve aynı parasal baz kullanılır. Bu muhasebe kârı veya hakediş raporu değildir; vergi ve iadeler otomatik hesaplanmaz. Para tutarları iki ondalık basamakla saklanır; döviz dönüşümü yoktur.
- SQLite yerel veri, Git dışında saklanır. Dağıtımda gerçek API anahtarı yoktur. Panel pazaryerine istek göndermez; ayrı API komutunda gerçek GET için açık --live seçimi gerekir.

## Test

```bash
python3 -m unittest discover -s tests -v
```

openpyxl kurulu ortamda XLSX testleri de çalışır; yoksa üç XLSX testi skip edilir. Sipariş simülasyonu aynı son ürünü eşzamanlı iki kanaldan satma yarışını da test eder. Testler geçici veritabanı kullanır, gerçek kayıtları değiştirmez.

## V0.3: Sipariş, hakediş ve ödeme karşılaştırması

Üst menüden Finans'a gidin ve **Örnek finans kayıtlarını yükle** düğmesine basın. Tek işlem dört sentetik sipariş satırı, on hakediş hareketi ve iki ödeme kaydı yükler. Örnek finans verileri ayrı demo alanındadır; yerel dosya kayıtlarıyla veya v0.2 test stokuyla birleştirilmez. Tekrar yüklemede aynı kayıtlar çoğaltılmaz. Örnekler:

- Trendyol: 150 TL brüt, 10 TL satıcı indirimi, 140 TL alacak, 21 TL komisyon, 20 TL kargo, 4 TL diğer hizmet, 95 TL net hareket, 49,90 TL tarihsel maliyet → 45,10 TL geçici katkı. 95 TL bildirilen ödeme ile fark sıfır.
- Hepsiburada: 100 TL alacak − 12 TL komisyon − 15 TL kargo = 73 TL hareket; bildirilen ödeme 70 TL → ödeme eksi hareket farkı −3 TL.
- Amazon: hareketi veya maliyeti eksik; katkı bilinmiyor.
- Örnek iade: ürünün iade sonrası gerçek maliyeti bilinmediğinden katkı bilinmiyor.

### Yerel CSV dosyaları

Finans bölümünde **Yerel içe aktarılan kayıtlar** alanını seçin. Üç boş CSV şablonu vardır. UTF-8; virgül veya noktalı virgül. Kimlikler metin, tarihler YYYY-MM-DD, para tutarları iki ondalık basamaklı. Her dosya en fazla 5000 satır ve 5 MB. Her dosya tek veritabanı işlemiyle kaydedilir; geçersiz satır veya kimlik çelişkisi tüm dosya aktarımını durdurur. Aynı kanal + kimlik + içerik tekrar gelirse kayıt çoğaltılmaz. Farklı içerikli tekrarlar otomatik üzerine yazılmaz.

- **orders:** channel, order_id, line_id, order_date, sku, quantity, currency, gross, seller_discount, unit_cost. gross ve seller_discount satır toplamıdır. unit_cost tarihsel birim ürün maliyeti olup bilinmiyorsa boş bırakılır; güncel katalog maliyeti otomatik varsayılmaz. Aynı siparişin birden fazla satırı aynı para birimini ve tarihi taşır.
- **transactions:** channel, event_id, event_date, currency, order_id, payout_id, kind, amount. Hareket kimliği kanalda benzersiz olmalıdır. order_id ve payout_id bilinmiyorsa boş; satış/iade hareketleri için order_id gerekir. Sistem eksik eşlemeyi gösterir.
- **payouts:** channel, payout_id, paid_date, currency, amount. Girilen banka/ödeme transferi tutarı negatif olamaz. Bu kayıt gerçek banka işlemini bağımsız doğrulamaz.

Hareket türleri: SALE_CREDIT pozitif ürün satış alacağı (satıcı indirimi zaten yansıtılmış); COMMISSION, SHIPPING, SERVICE, REFUND, DISCOUNT, WITHHOLDING negatif kesintiler; ADJUSTMENT ve OTHER işaretli düzeltmeler. Satış alacağında zaten yansıtılmış indirim tekrar DISCOUNT olarak eklenmemelidir. Düzeltme tutarları farklı benzersiz hareket kimliğiyle girilir. Sipariş veya ödeme satırı düzenleme / silme henüz yoktur. Her pazaryerinin özgün veri formatı, kesinti anlamları ve brüt/net tutarlarının bu şemaya otomatik çevrilmesi canlı adaptör aşamasında yapılacaktır.

### Hesapların sınırı

- Sipariş satış tutarı = brüt − satıcı indirimi.
- Kayıtlı net hareket = eşleşmiş işaretli hareketler toplamı.
- Geçici nakit katkı göstergesi = kayıtlı net hareket − girilen tarihsel ürün maliyeti. Satış alacağı ile satış tutarı uyuşmuyorsa, iade varsa, maliyet ya da hareket eksikse veya ilgili para birimleri uyuşmuyorsa bu gösterge bilinmiyor kalır.
- Ödeme farkı = bildirilen banka ödemesi − aynı kanal, para birimi ve ödeme kimliğine bağlanmış net hareket. Bağlı hareket yoksa veya para birimleri çelişiyorsa fark bilinmiyor. Banka ödemesi sipariş gideri olarak ikinci kez düşülmez.
- Her para birimi ayrı gösterilir; kanal veya siparişle eşleşmeyen hareketler saklanır ve görünür. Siparişle eşleşmemiş genel giderler sipariş katkısına dağıtılmaz.
- Tüm paylaşılan sonuçlar yalnızca yüklenen verileri yansıtır. Muhasebe kârı, kesin ödeme, KDV/stopaj/vergi hesabı veya banka mutabakat teyidi değildir. Kesintilerin tamamı yüklenmeden geçici katkı nihai sayı değildir.
- Yerel finans aktarımı ürün/stok kaydını değiştirmez. Yetkili canlı entegrasyon, gerçek mağaza raporlarıyla satır satır kontrol ve muhasebe/vergisel kuralların ayrı doğrulanması gerekir.

## V0.4: Stok ve fiyat otomasyon önizlemesi

**Yalnızca çevrimdışı test:** hiçbir gerçek pazaryerine fiyat veya stok yazılmaz. Önceki katalog, finans ve sipariş simülasyonu tablolarından bağımsız otomasyon oturumları kullanılır. Ana katalogdaki gerçek stok veya fiyat kaydı değişmez.

### Hızlı test

1. Üst menüden Otomasyon'a gidin; **Örnek otomasyon oturumu oluştur**.
2. Örnek üründe bir kullanılabilir adet, iki sahte kanalda birer adet stok ve 150/120 TL sahte fiyat bulunur. Bu, düzeltilecek kasıtlı test durumudur.
3. Plan türü Stok + fiyat, rezerv 0, en fazla fiyat değişimi %20. Önizleme oluşturun.
4. Beklenen plan: Trendyol stok 1 → 1, Hepsiburada stok 1 → 0. Her iki fiyat 133,33 TL olur. Test maliyeti 65 TL, kargo 15 TL, diğer gider 5 TL, komisyon %10, minimum katkı 35 TL. Yuvarlanan komisyon 13,33 TL.
5. Önizleme oluşturulurken sahte kayıtlar bile değişmez. **Planı yalnız simülasyona uygula** ile onaylayın.
6. Güvensiz senaryo: yeni örnek oturum oluşturun, fiyat değişim sınırını %5 yapın; plan engellenir. Kanal bazında hedef fiyatı 50 TL olarak da deneyebilirsiniz; minimum katkı ve fiyat değişim sınırı kontrolleri engeller.
7. Önizleme oluşturup test stokunu veya fiyat kuralını değiştirin; eski önizleme güncelliğini kaybeder ve uygulanamaz.

### Kendi katalog test kopyası

Yerel ürünlerinizin kanal fiyat kayıtları varsa ayrı katalog test kopyası oluşturabilirsiniz. Mevcut ürün fiziksel stok ve maliyeti ile kanal fiyatı ve sabit kesinti varsayımları kopyalanır; gerçek kanal stoku bilinmediğinden sahte kanal stoku sıfır alınır. Gerçek komisyon oranı eski komisyon tutarından otomatik türetilmez; komisyon yüzdesi ve hedef katkı her kanal kaydı için girilmelidir. Eksik veya çakışan kanal ürün kodu planı engeller. Yeni kanal eklemek için ayrı çekirdek değişikliği gerekmez.

### Politikalar/sınırlar

- Kullanılabilir stoktan rezerv düşülür; kalan adet kayıtlı kanallar arasında eşit bölünür, artık adetler küçük kanal kimliğinden başlayarak verilir. Bu bir güvenli tahsis simülasyonudur, gerçek eşzamanlı mağaza güncellemesi değildir. Kanal öncelikleri, sipariş olaylarından otomatik besleme ve gönderim başarısızlıkları henüz ele alınmadı.
- Fiyat motoru komisyonu (fiyat − sabit satıcı indirimi) × kullanıcı varsayımına göre iki ondalık basamakta yuvarlar. Katkı = indirim sonrası fiyat − komisyon − maliyet − kargo − diğer gider. Hedef fiyat belirtilmezse en düşük pozitif fiyat önerilir; rekabet/BuyBox/piyasa fiyatı kullanılmaz. Fiyat kuralı varsayımsaldır; gerçek vergi, kampanya ve komisyon sözleşmesi hesaplanmaz.
- Minimum katkı, sıfır/negatif fiyat, eksik varsayımlar, kanal eşlemesi ve fiyat değişim yüzdesi kontrol edilir. Stok-only planda fiyat katkısı doğrulanmaz ancak sıfır fiyatlı bir ilana pozitif stok önerisi engellenir.
- Plan sadece kayıt altına alınmış önizleme üzerinden, açık kullanıcı onayıyla sahte kayıtları değiştirir. Engelli planlar uygulanmaz; revizyon geçersizleşmiş veya yeniden hesaplama farklıysa eski plan uygulanmaz. Aynı plan ikinci kez uygulanmaz.
- Otomasyon yerel bir planlama/simülasyon aracıdır. Canlı API gönderimi, güvenilir uzaktan durum teklifi/karşılaştırması, kuyruk, tekrar ve uzlaştırma, işletim zamanı ve yetkilendirme üretim aşamasında gereklidir. Gerçek stok ve fiyat senkronizasyonu tamamlandı diye kabul edilemez.

## V0.5-A: Trendyol API adaptörü (korundu)

Bu sürümde gerçek mağazaya veya Stage API'sine istek gönderilmedi. API anahtarı mevcut değildi. Canlı yetkilendirme, mağaza verileri ve gerçek servis davranışı doğrulanmış değildir. Testlerin tamamı sentetik yanıtlarla çevrimdışıdır.

### Kullanım ve destek durumu

```bash
# Anahtar gerektirmez, ağ bağlantısı kurmaz:
python3 -m marketplace products
python3 -m marketplace orders
python3 -m marketplace products --environment production
```

Son komut da çevrimdışıdır; Production seçimi tek başına ağı açmaz. Örnek yalnızca ilk sayfayı içerir. Gerçek ürün/sipariş yanıtları kullanıcı arayüzüne, SQLite'a, stok simülasyonuna, finans kayıtlarına veya otomasyon planlarına yazılmaz. Katalog ve önceki özellikler aynı şekilde çalışır. Paneldeki API bölümü yalnızca destek durumunu açıklar ve istek göndermez.

| Pazaryeri | V0.6 API durumu |
| --- | --- |
| Trendyol | V2 onaylı ürün ve V2 sipariş paketi GET adaptörü; canlı doğrulanmadı |
| Hepsiburada | V0.5-B: MPOP MATCHED ve OMS ödemesi tamamlanmış sipariş kalemi GET adaptörü; aşağıdaki sınırlara bakın |
| Amazon | TR SP-API ilan ve sipariş okuması; canlı doğrulanmadı |
| Çiçeksepeti | Ürün GET ve sipariş okuma POST; canlı doğrulanmadı |
| Pazarama, GetirÇarşı | Yerel normalleştirilmiş dosya köprüsü; canlı API sözleşmesi bekleniyor |
| Kullanıcının eklediği kanallar | API adaptörü henüz uygulanmadı |

### Stage / Production ve kimlik bilgileri

Ortam açıkça `stage` veya `production` olarak seçilir. Gerçek GET komutunda hem `--live` hem `--environment` zorunludur. Her ortam sadece kendi değişkenlerini okur; diğer ortamdan veya genel değişkenlerden kimlik bilgisi devralınmaz. Satıcı kimliği de ortama göre ayrıdır.

| Ortam | Host | İşlem ortamı değişkenleri |
| --- | --- | --- |
| stage | stageapigw.trendyol.com | TRENDYOL_STAGE_SELLER_ID, TRENDYOL_STAGE_API_KEY, TRENDYOL_STAGE_API_SECRET |
| production | apigw.trendyol.com | TRENDYOL_PRODUCTION_SELLER_ID, TRENDYOL_PRODUCTION_API_KEY, TRENDYOL_PRODUCTION_API_SECRET |

Kimlik bilgilerini kaynak koda, SQLite'a, dosyaya veya komut argümanına yazmayın. `.env` dosyası okunmaz. Bu modül anahtarları yalnızca işlem belleğinde kullanır; istek, header, yanıt gövdesi veya anahtar loglamaz. `Credentials` gösterimi gizlidir. Programı HTTP debug/yerel değişken döken izleyicilerle çalıştırmayın.

Aşağıdaki **isteğe bağlı kullanım örneği gerçek Stage GET isteği gönderir**; geliştirme/test sırasında çalıştırılmadı. İleride Stage için ayrı kimlik bilgileri sağlandığında Bash içinde görünmeden alınabilir:

```bash
read -r -p 'Stage satıcı kimliği: ' TRENDYOL_STAGE_SELLER_ID
read -r -s -p 'Stage API anahtarı: ' TRENDYOL_STAGE_API_KEY; echo
read -r -s -p 'Stage API gizli anahtarı: ' TRENDYOL_STAGE_API_SECRET; echo
export TRENDYOL_STAGE_SELLER_ID TRENDYOL_STAGE_API_KEY TRENDYOL_STAGE_API_SECRET
python3 -m marketplace products --live --environment stage --page 0 --size 100
python3 -m marketplace orders --live --environment stage --page 0 --size 100
unset TRENDYOL_STAGE_SELLER_ID TRENDYOL_STAGE_API_KEY TRENDYOL_STAGE_API_SECRET
```

Production için ayrı `TRENDYOL_PRODUCTION_*` değişkenleri ve `--environment production` gerekir. Eksik/geçersiz kimlik bilgisinde ağ isteği yapılmadan durur. API anahtarı için komut satırı bayrağı veya panel giriş alanı yoktur.

### Küçük ortak sözleşme

- `marketplace/base.py`: `ReadAdapter`, `Page`, `Product`, `Order`, `OrderLine`, ortak hata türleri ve yalnızca `get()` içeren taşıma sözleşmesi.
- `marketplace/trendyol.py`: Trendyol normalizasyonu, ortam seçimi, Basic Auth + zorunlu User-Agent ve standart kütüphane HTTPS taşıması.
- `marketplace/__init__.py`: yalnız uygulanmış adaptörler için kayıt/fabrika. Yeni adaptör ortak okuma sözleşmesini uygulayıp kayda eklenebilir; katalog/veritabanı şeması değiştirilmez. Uygulanmamış kanallar için sahte başarılı adaptör yoktur.
- `marketplace/demo.py` ve `tests/fixtures/`: kişisel veri veya gerçek kimlik bilgisi içermeyen sentetik cevaplar. Harici bağımlılık eklenmedi.

Programatik erişim (gerçek GET; burada çalıştırılmadı):

```python
from marketplace import create_adapter
adapter = create_adapter("Trendyol", "stage")  # sadece ortamdan kimlik bilgisi
products = adapter.get_products(page=0, size=100)
orders = adapter.get_orders(page=0, size=100, status="Created")
# Tarih filtresi: birlikte start_date / end_date, epoch milisaniye, en fazla 14 gün.
# Tüm sayfalar, sınırlı yineleme:
# for product in adapter.iter_products(size=100, max_pages=1000): ...
# for order in adapter.iter_orders(size=100, max_pages=100, status="Created"): ...
```

Ürünler `contentId:variantId` kimliğiyle varyant başına döner. `total_elements`/`total_pages` uzak servisin içerik toplamıdır; dönen varyant sayısı farklı olabilir. SKU, barkod, başlık, stok ve satış fiyatı alınır. Eksik stok/fiyat sıfır varsayılmaz; `None` kalır. Fiyat `Decimal` olup CLI'da metin gösterilir; servis alanlarında para birimi bulunmadığından para birimi uydurulmaz. Bu değerlerden finans hesabı yapılmaz.

Siparişler paket `id` kimliğiyle (`shipmentPackageId` yedeği) döner; `orderNumber` paket kimliği yerine kullanılmaz. Sadece sipariş numarası, durum ve barkod/adet satırları normalize edilir. Adres, e-posta, müşteri, vergi/kimlik bilgileri ve ham yanıt ortak modele taşınmaz, kaydedilmez. Paket bölme, durum değiştirme, fiyat/stok gönderme ve finans API'si kapsam dışıdır.

### Sayfalama ve hata davranışı

Ürünler sıfırdan başlayan sayfa numarası (en fazla 100 içerik/sayfa) ve `nextPageToken` destekler. Token varsa sonraki istekte `page` gönderilmez. 10.000 içerik sınırından sonra token gerekir. Token ile tek sayfa çağrısında `page`, beklenen yanıt sayfa numarasıdır; sorguya eklenmez. Tekrarlayan token ve en fazla sayfa sınırı sessiz eksik sonuç yerine `PaginationError` üretir.

Siparişler en fazla 200 paket/sayfa ve 10.000 paket sorgu penceresiyle sınırlıdır. `iter_orders` toplam 10.000'i aşıyorsa sonuç üretmeden hata verir; tarih/durum filtresini daraltın. Stream API eklenmedi. Tarih aralığı en fazla iki haftadır; hizmetin son bir ay veri erişimi kısıtı geçerlidir. Filtresiz sorgu tüm geçmişi değil, servisin varsayılan dönemini döndürür. Yineleyiciler akış halinde sonuç verir; sonraki sayfada hata oluşursa önceki sonuçlar tamamlanmış veri kümesi kabul edilmemelidir.

401 → `AuthenticationError`, 403 → `ForbiddenError`, 429 → `RateLimitError`. 429 için sayısal `Retry-After` saniyesi hata nesnesinde tutulur, HTTP tarih biçimi/belirsiz değer `None` olur. Otomatik tekrar veya bekleme yapılmaz. Taşıma varsayılanı 10 saniye soket zaman aşımıdır (yapılandırılabilir, en fazla 60); zaman aşımı → `RequestTimeout`, bağlantı veya diğer HTTP hataları → `TransportError`. Bozuk JSON, yanlış alan/sayfa yapısı veya 5 MB üzeri yanıt → `InvalidResponse`. Uzak hata gövdeleri okunmaz; hatalar sabit güvenli mesajlar kullanır.

HTTPS yalnızca sabit resmî Stage/Production hostlarına ve iki okuma yoluna izin verir. TLS sertifikası standart Python doğrulamasını kullanır. Yönlendirme izlenmez, proxy ortamı kullanılmaz. Trendyol adaptörü ve taşıma katmanında POST/PUT/PATCH/DELETE yoktur; mevcut panelin yerel POST formları pazaryerine gönderilmez.

### Resmî sözleşme kaynakları

29 Kasım 2026 tarihinde incelendi:

- [Authorization](https://developers.trendyol.com/v2.0/docs/authorization): Basic Auth, User-Agent ve ayrı ortam kimlik bilgileri.
- [Approved Products V2](https://developers.trendyol.com/v2.0/docs/product-filtering-approved-products-v2): `/integration/product/sellers/{sellerId}/products/approved`, varyant yapısı ve token sayfalama.
- [Get Shipment Packages](https://developers.trendyol.com/v2.0/docs/get-order-packages-getshipmentpackages): güncel `/integration/order/sellers/{sellerId}/v2/orders` ve sorgu penceresi. Eski `/orders` yolu kullanılmaz.

## Dağıtım ve veri koruma

V0.5-B (ve eski sürüm) klasörü ve veritabanı değiştirilmez. ZIP kaynakları, testleri ve sentetik örnekleri içerir; veritabanı, kişisel kayıtlar, anahtarlar, `.env`, önbellekler veya sanal ortam içermez. İlk açılış boş V0.6 veritabanı oluşturur. Mevcut verilerle devam etmek için ilk çalıştırmadan önce yukarıdaki `upgrade.py` komutuyla ayrı kopya alın; hedef zaten varsa üzerine yazılmaz. Kaynak veritabanını `--db` ile doğrudan açmak yerine bu kopyayı kullanın.

Bu sürümün test ve paket doğrulama sonucu `TEST-RESULTS.txt` içindedir. Canlı entegrasyon doğrulaması yapılmamıştır.


## V0.5-B: Hepsiburada salt-okunur adaptörü

**Canlı veya SIT isteği yapılmadı.** İki resmî GET adresinin sentetik cevaplarla geliştirilen bir okuma adaptörü eklendi. Hesap erişimi ve gerçek yanıt şekilleri SIT'te doğrulanmalı. Panel hiçbir ağ isteği göndermez. İki kanalın aynı ortak modelleri kullanabilmesi için barkod ve ürün başlığı artık bilinmiyor anlamında `None` olabilir; siparişte `record_kind` (paket veya kalem) ve satırda `sku` / `external_product_id` alanları eklendi. Trendyol'un mevcut komutları ve davranışı korunur; JSON çıktısına ek açıklayıcı alanlar geldi.

### Anahtarsız deneme

```bash
python3 -m marketplace products --channel hepsiburada
python3 -m marketplace orders --channel hepsiburada
python3 -m marketplace orders --channel hepsiburada --page 1 --size 1
python3 -m marketplace products  # Önceki Trendyol komutu
```

İki sentetik ürün, aynı sipariş numarasına ait iki ayrı kalem içerir. Sayfa boyutunu 1 seçerek ikinci sayfayı da görebilirsiniz. CLI bir sayfa döndürür. `mode: synthetic-offline`, `channel` ve `scope` alanları kaynağı ve kapsamı açıkça belirtir.

### Bu sürümün kesin kapsamı ve sınırları

- Katalog: MPOP `GET /product/api/products/products-by-merchant-and-status` ile yalnız `MATCHED` (satışa hazır olarak sınıflanan) ürün adayları. Sayfa ve boyut parametreleri; 1–100 aralığında sayfa boyutu. HB SKU, varsa satıcı SKU ve ürün adı; barkod, stok ve fiyat bilinmiyor olarak kalır. **Bu ilanların satışta olduğunun, güncel fiyatının veya kullanılabilir stok miktarının kanıtı değildir.** İlan (listing) servisi, ürün oluşturma, kategori, komisyon ve fiyat/stok senkronizasyonu kapsam dışıdır. Resmî portalda listing alan açıklamaları bulunabildi, ancak bu geliştirmede kesin listing GET adresi ve yanıt şeması birincil kaynaktan doğrulanamadığı için bu uç eklenmedi.
- MPOP yanıt modeli, katalog kılavuzunda açıklanan `success/code/data/number/totalElements/totalPages` ve ürün alanlarına dayanır. Özel statü bazlı GET yanıtının tüm alanlarının örneği erişilebilir değildi; bu nedenle sentetik model geçici ve gerçek yanıt şekli SIT'te doğrulanmalıdır. Bilinmeyen/uyuşmayan şema sabit hata ile reddedilir.
- OMS: `GET /orders/merchantid/{merchantId}`, `offset=page*size`, `limit=size` (en fazla 100). Sadece ödemesi tamamlanmış, paketlenmeyi bekleyen Open/Unpacked kalemler; tüm sipariş geçmişi, iptaller ve teslim edilen siparişler değildir. Satırdaki gerçek kimlik `items.id`, `orderNumber` ise gruplama bilgisidir. Bir sipariş birden fazla kalem döndürebilir. HB SKU bir EAN barkodu değildir; barkod uydurulmaz. Tarih ve durum filtreleri bu sürümde uygulanmadı; yanlış gönderilmek yerine reddedilir.
- Adres, müşteri, özel ürün açıklaması, ham yanıt ve kimlik bilgileri saklanmaz. MPOP/OMS yanıtları SQLite'a, finans verisine veya simülasyon stoğuna aktarılmaz. CLI çıktısı yine de sipariş numaraları ve işletme SKU'ları gibi ticari veri içerebilir; herkese açık loglara veya GitHub'a göndermeyin.
- `iter_products` / `iter_orders` sınırlı sayfa okur. Eksik/çelişkili sayfa, yinelenen kimlik, değişen toplam veya sayfa sınırı hata üretir. Liste anlık değişebilir; tamamlanmış sayfalama bile tutarlı bir uzaktan anlık görüntü garantisi değildir. Sonraki sayfada hata çıkarsa daha önce üretilen satırları eksiksiz kabul etmeyin.
- Trendyol ile ortak, doğrulamalı TLS, 5 MB sınır, GET-only taşıma; iki kanalın host/yol izin listesi ayrıdır. Yönlendirme, otomatik tekrar, hata gövdesi kaydı, veritabanı erişimi yoktur. 401/403/429/timeout/5xx, hatalı JSON ve alanlar kontrollü hata üretir.

### SIT ve Production yapılandırması (yalnız ileri test için)

Bu bölüm gerçek GET açmak içindir; API erişimi yoksa **üstteki anahtarsız komutlar yeterlidir.** Hepsiburada'nın verdiği hesap bilgilerini kullanın. Merchant UUID, Basic Auth kullanıcı adı, servis anahtarı ve tanımlı User-Agent ayrı ayarlanır. Kullanıcı adı merchant UUID olmak zorunda gibi bir varsayım yapılmaz; Hepsiburada'nın hesabınıza tanımladığı kullanıcı adını kullanın.

| Parametre | SIT (stage) | Production |
| --- | --- | --- |
| MPOP host | mpop-sit.hepsiburada.com | mpop.hepsiburada.com |
| OMS host | oms-external-sit.hepsiburada.com | oms-external.hepsiburada.com |
| Ortam değişkeni ön eki | HEPSIBURADA_STAGE_ | HEPSIBURADA_PRODUCTION_ |

Her ortam için dört değişken: `MERCHANT_ID`, `USERNAME`, `SERVICE_KEY`, `USER_AGENT` (ön ekle birlikte). Başka ortam, Trendyol, .env dosyası veya varsayılan gerçek değerler kullanılmaz.

```bash
# İsteğe bağlı ilerideki SIT doğrulaması; gerçek GET yapar:
read -r -p 'SIT merchant UUID: ' HEPSIBURADA_STAGE_MERCHANT_ID
read -r -p 'SIT API kullanıcı adı: ' HEPSIBURADA_STAGE_USERNAME
read -r -s -p 'SIT servis anahtarı: ' HEPSIBURADA_STAGE_SERVICE_KEY; echo
read -r -p 'Tanımlı User-Agent: ' HEPSIBURADA_STAGE_USER_AGENT
export HEPSIBURADA_STAGE_MERCHANT_ID HEPSIBURADA_STAGE_USERNAME HEPSIBURADA_STAGE_SERVICE_KEY HEPSIBURADA_STAGE_USER_AGENT
python3 -m marketplace products --channel hepsiburada --live --environment stage --size 10
python3 -m marketplace orders --channel hepsiburada --live --environment stage --size 10
unset HEPSIBURADA_STAGE_MERCHANT_ID HEPSIBURADA_STAGE_USERNAME HEPSIBURADA_STAGE_SERVICE_KEY HEPSIBURADA_STAGE_USER_AGENT
```

Production için ayrı değişkenler ve açıkça `--live --environment production` gereklidir; SIT doğrulanmadan kullanmayın. Yetkilendirmesi doğrulanmadı. Geliştirme sırasında bu gerçek isteklere girişilmedi.

### Resmî kaynaklar (29 Kasım 2026)

- [Statü bazlı ürün GET](https://developers.hepsiburada.com/tr/companies/hepsiburada?category=katalog-urun-entegrasyonu&op=getProductByMerchantIdAndStatus&product=katalog-urun-entegrasyonu&version=v1.0&view=endpoint)
- [Katalog önemli bilgiler / MATCHED statüsü ve 100 kayıt sınırı](https://developers.hepsiburada.com/tr/companies/hepsiburada?guide=katalog-onemli-bilgiler&product=katalog-urun-entegrasyonu&view=guide)
- [Ödemesi tamamlanmış sipariş GET](https://developers.hepsiburada.com/tr/companies/hepsiburada?category=siparis-yonetimi&op=Get__orders_merchantid_merchantId&product=siparis-olusturma-entegrasyonu&version=v1.0&view=endpoint)
- [Sipariş entegrasyonu önemli bilgiler / kalem alanları](https://developers.hepsiburada.com/tr/companies/hepsiburada?guide=siparis-entegrasyonu-onemli-bilgiler&product=siparis-olusturma-entegrasyonu&view=guide)
- [Listeleme entegrasyonu / ortam adresleri, Basic Auth](https://developers.hepsiburada.com/tr/companies/hepsiburada?category=baslangic&op=Listing+Bilgilerini+Sorgulama&product=listeleme&version=v1&view=endpoint)
- [Servis anahtarı](https://developers.hepsiburada.com/tr/companies/hepsiburada?guide=entegratore-servis-anahtari-eklemegoruntuleme&product=api-authentication&view=guide)

## V0.6: Amazon, Çiçeksepeti, Pazarama ve GetirÇarşı

### Amazon SP-API — Türkiye

- TR marketplace `A33AVAJ2PDY3EV`, EU bölgesi. Bu sürüm diğer ülke mağazalarını açmaz. Ürünler `GET /listings/2021-08-01/items/{sellerId}` (en çok 20/sayfa); siparişler yeni `GET /orders/2026-01-01/orders` (en çok 100/sayfa).
- İlan kimliği satıcı SKU'sudur; ASIN ayrı `catalog_id` alanıdır, barkod değildir. Yalnız tek, açık B2C TRY fiyatı ve tek DEFAULT (satıcı gönderimli) stok miktarı alınır; FBA stoku veya çoklu/çelişkili teklif uydurulmaz. Birden çok uygun fiyat veya DEFAULT stok varsa bilinmiyor kabul edilir. Kullanılabilirlik bilgisi uzaktan anlık mağaza stoğu garantisi değildir.
- Sipariş kimliği `orderId`, kalem kimliği `orderItemId`; siparişin satırları ayrı korunur. MERCHANT ve AMAZON gönderim ayrımı korunur. Adres, alıcı, finans, ödeme ve vergi veri setleri istenmez; yalnız FULFILLMENT ek veri seti istenir, gereksiz alanlar atılır. Ölçü birimi (ağırlık/hacim) bulunan kalemler desteklenmediği için reddedilir.
- Token sayfalaması: ürün `pageToken`, sipariş `paginationToken`. Uzaktaki toplam yoksa null; sayı uydurulmaz. İlan aramasında 1000 SKU sınırı varsa tam tarama iddiası yapılmaz. CLI sadece ilk sayfayı gösterir; SDK benzeri programatik `iter_products` / `iter_orders` token'ı bellekte taşır ve tekrar/eksik veri kontrolleri yapar. Token hiçbir CLI çıktısına yazılmaz. İlk sayfa tüm kayıtlar demek değildir.
- İki UTC ISO tarih verilmelidir; belirtilmezse adaptör oluşturulduğundaki geçmiş yedi gün (bitiş 5 dakika geride) kullanılır. Uygulama güvenlik amacıyla aralığı en fazla 14 gün olarak sınırlar. Eski Trendyol tarih API'si değişmedi. Statik sandbox sentetik yanıtları seçilen parametreleri eşleştirmeyebilir; gerçek sandbox doğrulaması yapılmadı.
- LWA erişim anahtarı için yalnız `POST https://api.amazon.com/auth/o2/token` (refresh_token) izni vardır; mağazaya yazma değildir. Access token kısa süre işlem belleğinde saklanır, dosyaya yazılmaz. Her ortam ayrı kimlik değişkenleri kullanır. Read-only kapsamlı yetki, satıcı kendi hesap uygulaması/self-authorization veya uygun Amazon onayı gereklidir. GitHub'da ücretsiz yazılım yayınlamak Amazon API erişiminin ücretsiz veya otomatik olduğu anlamına gelmez; güncel koşulları hesabınızda doğrulayın.

### Çiçeksepeti

- Resmî GET `/api/v1/Products`: 1 tabanlı Page, en çok 60. Ürün kodu,`stockCode`, barkod, fiyat/stok alanları alınır. Stok takip edilmiyorsa değer null bırakılır. Fiyat alanı doküman ve örnek arasındaki farklı `TotalPrice` / `salesPrice` adlarını destekler; çelişki reddedilir. Para birimi yanıtta belgelenmediği için uydurulmaz.
- Resmî `POST /api/v1/Order/GetOrders` yalnız listeleme sorgusudur; sipariş durumunu değiştirmez. 0 tabanlı sayfa, en çok 100, en fazla 14 günlük UTC aralık. Varsayılan geçmiş yedi gün. `orderItemId` alt sipariş kimliğidir, `orderId` ana sipariş numarasıdır. Müşteri verisi ve hediye notları modele alınmaz. Birim adet dışı veya kesirli kalemler desteklenmez.
- Host allowlist ve işlem metodu birebir sabittir; ürün oluşturma POST, fiyat/stok/paket/iptal servisleri yoktur. Belgede farklı sorgu için en az 5 saniye, aynı ürün sorgusu için 10 dakika, aynı sipariş sorgusu için 1 dakika aralık belirtilmektedir. V0.6 otomatik tekrar veya dağıtık rate limiter içermez; gerçek istekleri bu aralıklara göre manuel planlayın. Programatik çok sayfa canlı kullanımdan önce uygun hız düzenlemesi eklenmelidir.

### Pazarama ve GetirÇarşı — canlı API yerine yerel köprü

Resmî Pazarama İş Ortağım entegrasyon ekranı ve GetirÇarşı geliştirici portalı mevcut, ancak bu görevde gerekli kaynak yanıtlarının şeması, kesin adresler ve yetkilendirme koşulları birincil kaynak üzerinden okunabilir biçimde doğrulanamadı. Bu nedenle URL, alan veya yöntem tahminiyle canlı adaptör yapılmadı. Her iki kanal için `--live` ağ açmadan hata verir.

Ortak `FileReadAdapter` mevcut CSV/XLSX katalog aktarımlarını değiştirmez; ayrı, JSON tabanlı yerel okuma sınırıdır. Şablon dosyaları `tests/fixtures/pazarama-bridge.json` ve `tests/fixtures/getircarsi-bridge.json` içindedir. Bunlar pazaryeri API yanıtı değil, Commerce Hub'ın sentetik şablonudur. Gerçek dışa aktarımı kullanıcı bu şablona elle ya da ileride doğrulanmış bir dönüştürücüyle dönüştürmelidir. Dosyada yalnız şablonda belirtilen alanlara izin verilir; 5 MB, 5000 ürün ve 5000 sipariş kaydı, geçerli fiyat/para birimi, benzersiz kimlik ve pozitif tam adet kontrolleri yapılır. GetirÇarşı için tartılı ürünler şimdilik desteklenmez, tam adetmiş gibi çevrilmez. Okuma hiçbir stok işlemi yürütmez ve SQLite'a kaydetmez.

```bash
# Hepsi anahtarsız, sentetik:
python3 -m marketplace check-all
# İsteğe bağlı ayrı örnekler:
python3 -m marketplace products --channel amazon
python3 -m marketplace orders --channel ciceksepeti
python3 -m marketplace products --channel pazarama --file tests/fixtures/pazarama-bridge.json
python3 -m marketplace orders --channel getircarsi --file tests/fixtures/getircarsi-bridge.json
```

Son iki servis için gerçek API dokümanı/erişimi alındığında yalnız ilgili adaptör eklenir; merkezi katalog ve finans şeması değişmek zorunda değildir.

### Gerçek okuma yapılandırması (ileride; geliştirme sırasında çalıştırılmadı)

Ortam seçmek tek başına ağ açmaz. Her gerçek okuma için `--live --environment stage` veya `--live --environment production` şarttır. Gizli değerleri komut argümanı, kaynak kod, log, GitHub veya .env dosyası yapmayın; shell işlem ortamına görünmeden girin ve sonra unset edin.

| Kanal | STAGE değişken ön eki | PRODUCTION değişken ön eki | Son ekler |
| --- | --- | --- | --- |
| Amazon | AMAZON_STAGE_ | AMAZON_PRODUCTION_ | SELLER_ID, CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN |
| Çiçeksepeti | CICEKSEPETI_STAGE_ | CICEKSEPETI_PRODUCTION_ | API_KEY, SELLER_ID |

Amazon stage host `sandbox.sellingpartnerapi-eu.amazon.com`; production `sellingpartnerapi-eu.amazon.com`; LWA auth host iki ortam için `api.amazon.com`, ama kimlik bilgileri ayrıdır. Çiçeksepeti stage host `sandbox-apis.ciceksepeti.com`; production `apis.ciceksepeti.com`; anahtar ile satıcı ID User-Agent olarak kullanılır (kendi entegrasyonu). Örnek ileri test komutu `python3 -m marketplace products --channel amazon --live --environment stage --size 1`; bu sürümde çalıştırılmadı.

### Resmî kaynaklar (29 Kasım 2026)

- Amazon [Listings search](https://developer-docs.amazon.com/sp-api/reference/searchlistingsitems), [Orders search](https://developer-docs.amazon.com/sp-api/reference/searchorders), [TR marketplace ID](https://developer-docs.amazon.com/sp-api/docs/marketplace-ids), [LWA auth](https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api), [SP-API modelleri](https://github.com/amzn/selling-partner-api-models).
- Çiçeksepeti [giriş/kimlik doğrulama](https://ciceksepeti.dev/), [ürün listeleme](https://ciceksepeti.dev/urun/urun-listeleme-v2), [sipariş listeleme](https://ciceksepeti.dev/siparis/siparis-listeleme).
- Pazarama [İş Ortağım entegrasyon](https://isortagim.pazarama.com/auth/integration); GetirÇarşı [geliştirici portalı](https://developers.getir.com/locals). Bu iki sayfa tam API sözleşmesini erişilebilir biçimde göstermedi.

**Sınır:** Bu bir yerel geliştirme sürümüdür. API anahtarsız test geçişi canlı mağaza bağlantısının, finans toplamlarının, stok yarışlarının, üretim güvenliğinin veya gerçek senkronizasyonun doğrulandığını göstermez. Ağ üzerinden iş değişikliği yapan uç yoktur. Gerçek yanıtlar ve dosyalar daha sonra ayrı kontrollü testlerle doğrulanmalıdır.


## V0.7 — Kanal veri merkezi (yerel okuma alanı)

Ana panelde **Kanal veri merkezi** bölümüne gidin. İlk açılışta **Altı kanalın örnek ürün ve siparişlerini tek seferde yükle** düğmesine basın. Altı kanal ve iki kaynak türü için 12 ayrı görünüm tek SQLite işlemiyle oluşturulur. İşlem tekrarlanırsa değişmemiş son görünüm çoğaltılmaz. Tüm adaptörler paketlenmiş sentetik verileri okur; Pazarama/GetirÇarşı için gerçek API yerine dosya köprüsü korunmuştur. Panelin ağ bağlantısı yoktur.

- Ürün, barkod, satıcı SKU, uzak ürün kimliği, varsa uzak fiyat/stok, katalog kimliği ve stok kapsamı; sipariş/paket/kalem kimliği, kaynak durum etiketi ve kalemler ayrı tablolarda görünür. Sipariş kayıtları farklı türde olduğu için kanallar arasında tek bir sipariş toplamı üretilmez.
- Örnek ve yerel dosya veri alanları ayrı tutulur. Örnek veriler gerçek katalog ürünlerine otomatik eklenmez; mevcut fiziksel stok ve fiyat değişmez.
- SKU, kanal ürün kodu ve barkoda göre olası yerel SKU önerileri gösterilir. Bir öneri otomatik eşleşme değildir. Onay için yerel SKU'yu ilgili satırda yazıp kaydedin; boş bırakarak bağlantıyı kaldırın. Aynı kanal ve veri alanında her yerel SKU tek uzak kimliğe bağlı olabilir. Uzak SKU/barkod/katalog ID değişirse eski bağlantı yeniden onay ister. Kısmi görünümden kaybolan bağlantılar da kaldırılabilir.
- Sipariş kalemlerinde bütün mevcut kimlikler son görünen kanal ürününe tekil olarak karşılık gelirse ve bağlantı onaylıysa yerel SKU gösterilir. Amazon adaptöründe ASIN katalog kimliğidir, satıcı SKU olmadan ilan eşleştirilmez. Eşleşme kesinliği yalnız görünümdeki kayıtlarla sınırlıdır.
- Fiziksel stok ve bildirilen kanal stoku yan yana gösterilir, aynı kapsam olduğu varsayılmaz. Uzak fiyat eksi yerel kanal fiyatı yalnız para birimleri aynı ve iki fiyat da mevcutsa hesaplanır. Eksik alan sıfır sayılmaz. Ürün maliyeti, finans hareketleri, stok simülasyonu ve otomasyon kuralları değiştirilmez.

### Kendi yerel dosyalarınız / yeni kanal

Ana panelde satış kanalını aynı isimle ekleyin. Kanal veri merkezindeki ortak JSON şablonunu indirin; şablondaki örnek kimlikleri değiştirerek kendi sözleşmenize uygun veriyi normalleştirin. Genel şema bütün kayıtlı kanallar için kullanılabilir; bu, yeni kanalın gerçek API'sini otomatik desteklediği anlamına gelmez. Pazarama ve GetirÇarşı köprüsünün genel şemasıyla uyumludur. Ham API veya müşteri verisi yüklemeyin. Şablon dışında alanlar, geçersiz veya tekrarlanan kimlikler ve geçersiz adetler reddedilir; boş ürün/sipariş dizisi kabul edilir ve yalnız görünümü etkiler. Dosya sınırı 5 MB, kaynak türü başına 5000 kayıt ve toplam 20.000 sipariş kalemidir.

Mevcut ayrı CLI okuma komutunun production olarak bildirilmiş normalleştirilmiş JSON çıktısı da dört API adaptörü için yerel dosya olarak kabul edilir. Stage ve sentetik CLI dosyaları bu yolla yerel alana alınmaz; örnek düğmesini kullanın. Dosyanın bildirimi canlı doğrulama değildir. Bu dosya aktarım yolunda kayıtlar sayfa bazındadır. V0.9 doğrudan API toplu okuması ayrıca tanımlı sorgunun sayfalarını toplar; eksiksiz mağaza taraması veya otomatik yenileme iddia edilmez. Genel JSON şemasını hazırlayarak tek bir toplu görünüm yükleyebilirsiniz.

Her kanal ve kaynak türünün son aktarılan görünümü gösterilir; önceki görünüm içerikleri SQLite'ta tutulur, ekranda son 20 kayıt geçmişi listelenir. Son kayıt boş veya kısmi olduğunda tüm uzak mağazanın boş olduğu iddia edilmez. Ürün ve sipariş görünümü farklı anlardan gelebilir. Tarih yerel aktarım zamanı (UTC), uzak kayıt zamanı değil. Şimdilik her kanal adı bir mağazayı temsil eder; çoklu hesap/store yönetimi, gerçek ürün listeleme, canlı stok/fiyat yazma ve kargo işlemleri kapsam dışındadır.

### Toplu doğrulama

Tek komut: `python3 test_all.py`. Önceki 196 test ve 34 yeni test: örnek yükleme, tekrar kayıt, bozuk/çakışan dosya reddi, özel kanal, mapping, Amazon ASIN ayrımı, bilinmeyen fiyat/para birimi, eski görünüm, UI, CSRF/origin/host sınırları, kaçış ve veri yükseltme. Dış ağ bağlantısı yoktur. Yeni dosya/okuma paneli canlı bağlantı doğrulaması değildir.


## V0.8 — Toplu ilan ve işlem kuyruğu (yalnız yerel simülasyon)

Ana panelde **Toplu listeleme ve kuyruk** bağlantısı bulunur. **Bütün örnek akışı çalıştır (12 ilan + kuyruk)** düğmesi tek işlemle şu zinciri gösterir:

1. Sentetik kupa ve defterin 6 kanal için toplam 12 genel ilan taslağı oluşturulur. Yerel kategori, marka, özellik ve seçenek değerlerinin sahte kanal kimliklerine eşleştirilmesi kontrol edilir.
2. Hazır taslaklar onaylanıp kuyruğa alınır, yalnızca sahte ilan olarak **sıfır stokla** oluşturulur.
3. Stok/fiyat planı oluşturulur. Bilerek bir simülasyon hatası üretilir; bütün test değişiklikleri geri alınır. Plan aynı revizyonda yeniden kuyruğa alınır ve ikinci deneme tamamlanır.
4. Stok toplamı ürün başına kullanılabilir test stokunu aşmaz; örnekte birer adet stok rezervi korunur. Gerçek katalog, teklifler, finans, kanal veri merkezi kayıtları ve önceki simülasyon oturumları değiştirilmez.

Bu düğme kullanıcıya tüm çevrimdışı örneği gösterir; canlı işlem onayı sayılmaz. Manuel test istenirse boş işlem kuyruklu örnek oturumdan adımlar ayrı izlenebilir.

### Kendi katalog test kopyanız ve sektör bağımsız kurallar

Mevcut yerel ürün ve kanal tekliflerini girin, **Katalog ve kanal kayıtlarından ayrı test kopyası oluştur** düğmesine basın. Kopya o andaki maliyet, stok ve tekliflerden oluşur; sonradan merkezi katalog değişse bile otomatik yenilenmez. Bir test oturumu en fazla 5000 ürün ve 5000 kanal kayıt satırını kapsar. Her kanal adı tek mağazayı temsil eder.

**Bu oturumun düzenlenebilir kural dosyasını indir** düğmesi mevcut SKU ve kanal adlarını ve varsa son kural değerlerini içeren JSON verir. Henüz belirlenmemiş profil / fiyat alanları bilinçli olarak boş bırakılır. Kanal kategori/marka/özellik eşlemelerini kendi verinizden sağlamak gerekir; sistem gerçek kimlik uydurmaz. **Genel kural dosyası örneği** (samples/listing-rules-template.json) yapıyı gösterir, gerçek pazaryeri kimlikleri içermez.

- Format: commerce-hub-listing-rules-v1. profiles: SKU, yerel category, brand, description, en fazla 10 images referansı ve attributes nesnesi. Görsel referansları sorgu, fragment veya kullanıcı/parola içermeyen HTTPS URL olmalıdır; bu uygulama görselleri açmaz veya indirmez.
- channels: kayıtlı kanal adı, brands (yerel marka -> kanal marka kimliği), categories (yerel kategori -> id, require_barcode, require_description, require_images ve attributes). Özellik kurallarında id, required (true/false), values (yerel değer -> kanal seçeneği kimliği) alanları bulunur. Serbest metin için values açıkça null olmalıdır. Bir kategori içinde tekrarlanan kanal özellik kimliği reddedilir.
- pricing.currencies: para birimi kodu -> {commission_pct, minimum_contribution}. Tutar ve oranlar en fazla iki ondalıklı metin olarak girilir. İstenirse pricing.target_prices içinde SKU bazında hedef fiyat girilir. Fiyat kuralı, yerel teklifin sabit komisyon tutarının yerine açık yüzde varsayımını kullanır. Sabit satıcı indirimi, kargo, diğer gider ve maliyet bilgisi test kopyasından gelir. Bu gerçek platform komisyonu, vergi veya muhasebe kârı değildir. Para birimleri birleştirilmez/çevrilmez; kuralı eksik para birimi engellenir.
- Kural dosyası en fazla 5 MB. Yükleme tüm test kural ve profillerini atomik olarak değiştirir; aynı içerik yeniden yüklenince revizyon değişmez. Eksik profiller (silinmiş satır), gerekli kategori/marka/özellik/değer eşlemeleri veya fiyat kuralları önizlemeyi engeller. Önceden oluşturulan sahte ilanların ürün detaylarını değiştiren yöntem yoktur. Yeni eşlemeler var olan ilan için otomatik ürün güncellemesi anlamına gelmez.

### Önizleme ve kuyruk güvenliği

- Plan türleri: yeni ilan, yalnız stok, stok + fiyat. Yeni ilan planı bütün henüz açılmamış test teklifleri için genel taslak üretir. Kanal SKU boş/çakışmalıysa, zorunlu profil/kategori/özellik eksikse, fiyat geçersiz ya da asgari katkının altındaysa bloklanır. Bir engel tüm grubu durdurur; onay ve yürütme için uygun değildir.
- Stok planı açılmış sahte kanalların stok toplamını eşit dağıtım (kalan adetler kanal ID sırasına göre) ile kullanılabilir eksi rezervle sınırlar. Pozitif stok varsa açık fiyat katkı varsayımı gerekir. Stok + fiyat planı önceki v0.4 fiyat tabanı algoritmasını ve azami yüzde değişim kontrolünü kullanır; hedef belirtilmezse asgari katkıyı sağlayan en düşük kabul edilen pozitif fiyat önerilir. Hedef/yüzde seçimi ve fiyatın uygunluğu yalnız kullanıcının varsayımlarıyla değerlendirilir. Başlangıç stokunu azaltmak sahte ilanları anında değiştirmez; kalan fark görünür, yeni plan gerekir.
- READY -> QUEUED (açık onay) -> DONE (yalnız test). Önizleme değişirse ya da bir başka plan uygulanırsa eski kuyruk STALE olur; kaydedilen plan ve güncel durum tekrar karşılaştırılır. Her ürün/kanal için kalıcı iş kaydı vardır. Kuyruktaki bir planı seçerek veya oturumun kuyruğunu FIFO sırayla işleyerek simülasyonu çalıştırın. İki plan aynı revizyonda onaylanmışsa ilk uygulanan sonraki planı geçersiz kılar. Aynı onay veya tamamlanan işlem tekrarlandığında yeni iş/uygulama oluşturulmaz.
- FAILED test durumu, bilinçli hata enjeksiyonuyla tüm grup için SQLite savepoint geri alımıdır; sonuçlar ya hep ya hiç değişir. Yeniden deneme açık işlem ile yapılır, güncel değilse engellenir. Hazır/kuyruktaki/hatalı planlar iptal edilebilir. İşlem geçmişi ve deneme sayısı tutulur. Arka plan çalışanı, gerçek API teslimi, kısmi kabul, ağ kesintisi, rate limit geri çekilmesi veya harici hizmette atomik yazma iddiası yoktur.
- Oturum başına en fazla 200 plan ve plan başına 20 MB. Veriler yerel SQLite içinde kalır. Plan geçmişi saklanır; seçilen planın tüm satırları sayfalanarak incelenebilir.

### Kapsam sonu

Bu sürümde yerel ürün taslağı/mapping, önizleme, stok dağıtımı, fiyat kontrolü, kalıcı onaylı kuyruk, iptal, kontrollü hata/retry ve tüm modüllerin regresyon testleri vardır. Dört API okuma adaptörü ve iki dosya köprüsü korunur. Altı kanala gerçek ürün açma/güncelleme, kategori/marka ağacını API'den çekme, varyant grupları, gerçek stok/fiyat gönderimi ve canlı kuyruk işçisi henüz **uygulanmadı / doğrulanmadı**; bu genel taslaklar herhangi bir pazaryeri yazma gövdesi olarak kullanılamaz. Gerçek sözleşme, test hesabı ve uygun yetki ile her yazma işlemi ayrıca doğrulanmalıdır.

Otomatik doğrulama: `python3 test_all.py`; mevcut 230 ve 53 yeni test, altı kanal ürün/sipariş kontrolü ve dış ağ engeli. TEST-RESULTS.txt paketin oluşturulduğu ortamda doğrulanmış çıktıyı içerir.


## V0.9 — Toplu API okuma ve yerel kopyalama

Dört mevcut belgeli salt-okunur adaptör tek toplu CLI iş akışına bağlanmıştır. Bu sürümde yeni uzak servis sözleşmesi eklenmedi; API anahtarlarıyla canlı bağlantı *henüz denenmedi*. Pazarama ve GetirÇarşı'da standartlaştırılmış yerel dosya köprüsü vardır, gerçek API çağrısı yoktur. Panel hâlâ ağ bağlantısı kurmaz, gerçek mağazaya yazma servisi yoktur.

### Anahtar olmadan kontrol (ağ yok)

```bash
python3 sync_read.py --check-config --environment stage
```

Eksik anahtarlar MISSING_OR_INVALID_CONFIG, dosya köprüsü sağlanmamışsa FILE_REQUIRED olarak raporlanır. INCOMPLETE (çıkış kodu 2) bu durumda beklenen sonuçtur. CONFIGURED yalnız kimlik alanlarının yerel biçim kontrolü, bağlantı doğrulaması değil. Kimlik bilgileri asla rapora yazılmaz. Önceki `python3 test_all.py` bütün sentetik adaptör ve yerel regresyon denemelerini tek komutla çalıştırmaya devam eder.

### API anahtarı alındıktan sonra (terminalde, açık izinle)

Test ortamlarının ve satıcı hesabının doğru olduğundan emin olun. Stage/SIT/sandbox anahtarları production anahtarlarından ayrıdır. **API anahtarını sohbete, dosyaya veya komut argümanına yapıştırmayın.** İsterseniz mevcut ortam değişkenlerini kullanın (README önceki adaptör bölümleri), isterseniz gizli terminal girişi:

```bash
python3 sync_read.py --live --environment stage --prompt
```

--prompt yalnız gerçek terminalde çalışır; girişleri ekrana veya dosyaya yazmaz. Bir kanalın ilk sorusunda Enter ile atlanabilir. Tam olarak girilmemiş kanal anahtarları kullanılmaz. Değerler sadece komutun Python işlemi süresince tutulur. --live stage gerçek test sunucularına yönelik **okuma/kimlik doğrulama** çağrıları yapar, yerel API kopyası oluşturmaz.

Salt-okunur production için, yetki ve anahtarların doğru olduğu teyit edildikten sonra:

```bash
python3 sync_read.py --live --environment production --prompt --save
```

--save açıkça verilmezse kayıt yapılmaz. --save kabulü yalnız production + live okuma içindir. Kimlik bilgilerini panelde istemiyoruz. Bir kanal seçmek isterseniz örn. --channel trendyol; birden fazla için --channel parametresini tekrar edin. Varsayılan altı kanalın durumunu tek seferde raporlar. Pazarama ve GetirÇarşı dosyaları kullanıcı tarafından sağlanıyorsa aynı komuta --pazarama-file DOSYA ve --getircarsi-file DOSYA ekleyin. Bu dosyalar genel commerce-hub-read-v1 JSON biçiminde olmalı, kendi kanal adıyla eşleşmeli; gerçek API olarak etiketlenmez. Production save modunda yerel dosya alanına alınırlar.

### Ne okunur, ne saklanır?

- Önceden tanımlanan gerçek API rotaları ve sınırlı verileri: Trendyol onaylı ürün varyantları ve sipariş paketleri; Hepsiburada MATCHED ürün metaverisi ve ödenmiş açık/paketlenmemiş sipariş kalemleri (canlı ilan fiyat/stok kapsam dışı); Amazon TR ilanları ve siparişleri; Çiçeksepeti ürün ve sipariş kalemleri. Tarih destekleyen üç adaptörde tüm toplu işlem boyunca sabit UTC başlangıç/bitiş kullanılır (varsayılan son 7 gün, bitiş 5 dakika önce; --days 1–14). Hepsiburada'nın sipariş seçimi farklı kapsamlıdır.
- Her kanalın iki kaynağının tanımlı sorgu sayfaları tamamen alınır ve normalleştirilir. Sayfalama tutarsızlığı, yineleme, sayfa sınırı, geçersiz yanıt, ağ hatası ya da yerel kayıt hatası varsa o kanalın iki önceki görünümü korunur; diğer kanallar devam eder. Trendyol'da ham ürün içeriği sayısı, varyant sayısından ayrılır; değişen toplam veya tekrarlanan kimlik kabul edilmez. Amazon 1000 ilan sınırı ve Trendyol pencere sınırları korunur. --max-pages 1–100, kaynak başına 5000 kayıt, 20.000 sipariş kalemi, 20 MB normalleştirilmiş veri sınırları fail-closed uygulanır. Boş ama başarılı tanımlı sorgu bütün mağazanın boş olduğu anlamına gelmez.
- Production --save verileri, önceki örnek ve kullanıcı dosyalarına dokunmadan ayrı **API okuma kopyaları** alanına yerel SQLite işlemiyle kaydeder. Ürün ve sipariş görünümü kanal başına aynı commit'tedir; eski görünüm geçmişi saklanır. Düzenli ağ taraması için arka plan işçisi yoktur. 429 olursa otomatik tekrar yoktur; varsa güvenli sayısal Retry-After raporlanır. Başarısız kanal daha sonra yeniden denenebilir.
- Bir kanal ilk başarılı API kopyasında yapılandırılmış satıcı/merchant kimliğinin özetiyle bağlanır. Aynı veritabanında farklı yapılandırılmış hesapla sonraki production kayıt işlemi engellenir. Bu yerel yanlış hesap karışmasını azaltır, API sunucusunun gerçek hesap kimliği doğrulaması değildir. Birden çok mağaza için ayrı veritabanı kullanın. Hesap anahtarını döndürmek, satıcı kimliği değişmediğinde izinlidir. Yarışan başka tarama daha yeni kopyayı yazdıysa eski işlem üzerine yazamaz.
- Çekilen normalleştirilmiş ürün ve sipariş kimliklerini ve diğer izinli satış alanlarını yalnız yerel DB'de saklar. API anahtarı/token, müşteri adresi veya ham yanıt saklanmaz. Yerel DB'yi paylaşmayın; kullanıcı erişim izinlerini kontrol edin, örneğin Linux'ta `chmod 600 data/commerce.sqlite3` (dosya mevcutsa). JSON CLI raporunda yalnız durum, kapsam/tarih, sayılar ve kopya ID'leri bulunur.
- Panelde Kanal veri merkezi > **API okuma kopyaları** sekmesine gidin. Kaynak kapsamı, kayıt zamanı ve yerel SKU bağlantısı gösterilir. SKU bağlantısı ayrı ve manuel onaylıdır. Bu işlem gerçek katalog stok/fiyatı, hakediş, maliyet, sipariş simülasyonu veya ilan kuyruğunu değiştirmez.

### V0.9 doğrulama ve gerçek kapsam

Önceki 283 test ve 38 yeni test; toplam 321. Gerçek API taşıma yollarının sentetik yanıtlarla sayfalama/izolasyon, hesap değişimi, yarış, iki kaynak atomik kayıt ve hata durumları test edildi. Config kontrolü ve testler dış ağ çağrısı yapmadı. API anahtarlarıyla yapılacak gerçek stage/production doğrulama hâlâ bekliyor. Sentetik test başarısı canlı API uyumluluğunu ispatlamaz. Gerçek fiyat/stok/ürün/kategori yazma adaptörleri, canlı finans/hakediş servisi, otomatik senkronizasyon işçisi ve iki kapalı API sözleşmesi tamamlanmış değildir.

## v0.21
Türkçe dışı ayrıntılı ekranlar için İngilizce sözlük, salt-okunur tutar biçimi, taşınabilir kullanıcı kurulumu ve isteğe bağlı gerçek Chromium testi. 30 dilin tamamı masaüstü ayrıntılarında tamamlanmış değildir.
