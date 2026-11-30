# Esnafci — Kullanım kılavuzu

[English user guide](USER-GUIDE.md) · [Türkçe kurulum rehberi](README-tr.md) · [İndirme / Releases](https://github.com/TrickyBogard/esnafci/releases)

**v0.22.1-rc3 için.** Esnafci; ürün hazırlama, dosya tabanlı işlemler ve tahmini finans hesapları için ücretsiz, bağımsız, yerel öncelikli bir çalışma alanıdır. Doğrulanmış bir canlı pazaryeri entegratörü veya muhasebe programı değildir. Bu belge sınırlı halka açık ön sürümü anlatır; kararlı sürüm değildir. İlk kapsam Linux DEB/RPM/taşınabilir ve tarayıcı geliştirme eklentileridir. [Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) bildirilen yeniden giriş hatasına yönelik düzeltmeyi içerir; Windows CI yeniden giriş testleri geçti, kişisel cihaz testi bekleniyor; Intel ve Apple Silicon ZIP'leri [ayrı macOS ZIP ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview) üzerinden erişilebilir; DMG, AppImage ve Flatpak bekletilir. İndirmeden önce sürümde gerçekten bulunan dosyaları ve [dağıtım durumunu](RELEASE.md) kontrol edin.

## 1. Buradan başlayın — beş dakika

1. Releases sayfasında işletim sisteminize uygun paketi seçin. GitHub'ın otomatik oluşturduğu kaynak kodu ZIP dosyası normal kullanım paketi değildir.
2. Aşağıdaki platform adımlarına göre Esnafci'yi açın. Masaüstü başlatıcısı varsayılan tarayıcınızı otomatik açar; uygulama kendi bilgisayarınızda çalışır.
3. Özel karşılama sayfasındaki geçici yerel giriş kodunu kopyalayın, **Esnafci’yi aç** düğmesini seçin ve kodu giriş formuna yapıştırın. Bu kod pazaryeri API anahtarı veya çevrimiçi hesap parolası değildir.
4. **Ürünler** bölümüne gidin. Benzersiz SKU ile uydurma bir ürün oluşturun, görselini düzenlemeyi ve satış fiyatı hesaplamayı deneyin. İnternet veya satıcı hesabı gerekmez.
5. İşiniz bitince uygulama içindeki **Esnafci’den çık** düğmesini kullanın. Sadece tarayıcı sekmesini kapatmak yerel uygulamayı durdurmaz.

Aşağıdaki şemalar gerçek işlem sırasını açıklamak için hazırlanmıştır; ekran görüntüsü değildir.

```mermaid
flowchart LR
  A[Esnafci aç] --> B[Özel karşılama sayfası]
  B --> C[Yerel kodu kopyala ve giriş yap]
  C --> D[Yerel çalışma alanı]
  D --> E[Esnafci üzerinden çık]
```

### Hangi dosyayı indirmeliyim?

| Paket | Kullanım |
|---|---|
| [Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview): `Esnafci-Windows-portable.zip` (Windows 10/11 x64) | ZIP dosyasını bütünüyle çıkartın ve `Esnafci.exe` dosyasına çift tıklayın. Normal kullanım için Python, Node.js veya terminal gerekmez. MSI veya Setup kurulum paketi değildir. |
| Debian / Ubuntu / Linux Mint: `esnafci_0.22.1-rc3_all.deb` | Sistem paket kurucusuyla açın veya indirme dizininde aşağıdaki komutu çalıştırın. Ardından uygulama menüsünden Esnafci'yi açın. |
| RPM: `esnafci-0.22.1-0.3.rc3.noarch.rpm` | Deneysel RPM yayın adayı. Hedef dağıtımda kurulum henüz doğrulanmadı. `.src.rpm` yeniden derleme içindir. |
| Linux taşınabilir: `esnafci-linux-portable-0.22.1-rc3.tar.gz` | Arşivi açın ve içindeki `esnafci` başlatıcısını çalıştırın. Sistemde Python 3.10+, Pillow, openpyxl ve defusedxml bulunmalıdır. Kendi çalışma zamanını içeren AppImage değildir. |
| Tarayıcı eklentisi: Chromium, Firefox veya Opera ZIP | Ayrı çalışan hesaplayıcıdır; 9. bölüme bakın. |
| macOS Intel / Apple Silicon | [ayrı macOS ZIP ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview): Intel için x86_64, Apple Silicon için arm64. ZIP'i çıkarın ve Esnafci.app'i açın. İmzasız/ad-hoc, noter onaysız; kişisel Mac Finder ve yeniden giriş testleri bekleniyor. Gatekeeper engelleyebilir. En az macOS 13; CI macOS 15. |
| DMG, AppImage, Flatpak | Bekletilir. Bakınız: [yayın durumu](RELEASE.md). |

İndirilen DEB dosyasının bulunduğu klasörde Linux kurulumu:

```bash
sudo apt install ./esnafci_0.22.1-rc3_all.deb
```

Linux taşınabilir arşivi (gerekli sistem bağımlılıkları kurulduktan sonra) indirme klasöründe açın:

```bash
tar -xzf esnafci-linux-portable-0.22.1-rc3.tar.gz
cd Esnafci-Linux
./esnafci
```

İsteğe bağlı olarak, açılan klasörde `python3 install-user.py` komutuyla yalnız kendi Linux hesabınıza menü kısayolu kurabilirsiniz. Bu adım sudo gerektirmez. Esnafci'yi root olarak çalıştırmayın. [Taşınabilir paket ayrıntıları](../README.md#portable-linux).

Windows taşınabilir ön sürümü imzasızdır. Yeniden giriş testleri gerçek Windows CI ortamında geçti; kişisel cihaz testi bekleniyor. Microsoft çalışma zamanı DLL'si eksik uyarısı alırsanız [Microsoft'un resmî ücretsiz x64 Visual C++ çalışma zamanını](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) kullanın. İşletim sisteminin güvenlik korumalarını devre dışı bırakmayın.

### Normal mod ve demo farkı

| Normal / kalıcı mod | Demo |
|---|---|
| Masaüstü simgesinden veya Windows EXE'den açılır. | Uydurma verilerle hazırlanan isteğe bağlı deneme modudur. |
| Kayıtlar uygulama kapandıktan sonra bilgisayarınızda kalır. | Ayrı geçici SQLite kullanır ve normal çıkışta silinir. |
| Kendi katalog, dosya ve yerel hesaplamalarınızı kullanırsınız. | Anahtar veya satıcı hesabı gerekmez. Gerçek müşteri verisi girmeyin. |

İsteğe bağlı geliştirici/deneme komutları: Kurulu Linux'ta `esnafci --demo`, taşınabilir Linux'ta `./esnafci --demo`, Windows PowerShell'de taşınabilir klasörde `.\Esnafci.exe --demo`. Normal modda her çalıştırmada yeni giriş kodu üretilir. Oturum 30 dakika hareketsizlikte kilitlenir. **Kilitle** ile mevcut oturumu elle kapatabilir, **Esnafci’den çık** ile uygulamayı durdurabilirsiniz.

## 2. Çalışma alanını tanıyın

| Menü (Türkçe / English) | Ne işe yarar? |
|---|---|
| Genel bakış / Overview | Yerel sayılar, düşük stok uyarıları ve kısayollar. Canlı satış raporu değildir. |
| Ürünler / Products | Katalog, fiziksel stok, maliyetler, ürün stüdyosu, görseller ve satış koşulları. |
| Kanallar ve şablonlar / Channels and templates | Kanal profili, dosya eşleştirme ve taslak dışa aktarımı. |
| Siparişler / Orders | Test siparişi, iptal ve stok simülasyonu. |
| Finans / Finance | Yerel sipariş, hakediş hareketi ve ödeme dosyalarını karşılaştırma. |
| Deneme Laboratuvarı / Demo Lab | Stok ve fiyat otomasyonu, toplu listeleme, kanal veri merkezi ve adaptör bilgileri. |
| Yardım / Help | Uygulama içi adım adım tur, modül rehberi, veri güvenliği ve sorun giderme. |

Üstteki kontrollerle dil, açık/koyu tema, menü konumu ve tablo yoğunluğunu değiştirin. Ctrl+K hızlı erişimi açar. Görünüm tercihleri aynı yerel adres için tarayıcıda saklanır. 30 dil seçeneği vardır; bazı dinamik metinler ve örnek kayıtlar Türkçe/İngilizce kalabilir. Yardımcı çeviriler ana dili konuşan insan incelemesini beklemektedir.

## 3. Bir ürün oluşturun ve hazırlayın

**Ürünler → Ürün hazırlama / Ürün stüdyosu** bölümünü açın. **Ürün bilgileri** alanlarını doldurup **Kaydet ve görsellere geç** düğmesini seçin. Tamamı uydurma örnek değerler:

| Alan | Örnek |
|---|---|
| SKU / benzersiz stok kodu | GUIDE-001 |
| Ürün adı | Örnek seramik kupa |
| Barkod | Yoksa boş bırakın; dosya aktarımında baştaki sıfırları metin olarak koruyun |
| Para birimi | TRY |
| Birim maliyet | 100,00 |
| Fiziksel stok | 20 |

SKU ürünü kendi kataloğunuzda tanımlar; kanal SKU'su ve barkod farklı kimliklerdir. İsterseniz marka, kategori, açıklama ve özellikler (her satırda ad: değer) ekleyin. Kaydedin; SKU, ad veya barkodla arayın ya da Düzenle ile mevcut ürünü değiştirin. Maliyet ve stok doğru olmalıdır. İki adet ve altında düşük stok uyarısı gösterilir; otomatik tedarik siparişi verilmez.

### Görselleri hazırlayın

1. Kaydedilmiş ürünün **Görseller** adımını açın. JPG, PNG veya WebP dosyalarını seçin ya da sürükleyip bırakın.
2. Kırpma/oran, boyut, döndürme ve odağı seçin. Canlı yaklaşık önizlemeyi inceleyin.
3. Hazırlanmış kopyayı oluşturun ve önce/sonra görünümünü karşılaştırın. Kesin dosyayı yerel sunucu oluşturur; bilgisayarınızdaki özgün kaynak dosya değişmez.
4. Şablon dışa aktarımı bölümünde hazırlanan görselleri SKU manifesti ile ZIP olarak indirebilirsiniz.

Sınırlar: ürün başına 10 görsel, dosya başına 20 MB, yükleme başına 40 MB, girişte 64 MP ve 16.000 piksel kenar; hazırlanmış görsellerde kenar başına 64–3000 piksel. Orijinal görsel baytları ve metaverileri yerelde tutulabilir; hazırlanan kopyalar özgün EXIF/ICC/metin metaverileri olmadan yeniden kodlanır. Uygulama mağazaya görsel yüklemez.

### Toplu ürün ekleyin veya düzenleyin

**Toplu ürün ekle** adımında sunulan CSV/XLSX şablonunu indirin, doldurduğunuz dosyayı yükleyin veya CSV satırlarını yapıştırın. Noktalı virgüllü basit örnek:

```csv
sku;name;barcode;currency;cost;stock
GUIDE-002;Örnek defter;;TRY;45;30
GUIDE-003;Örnek kalemlik;;TRY;60;15
```

Basit toplu ekleme mevcut SKU'nun üzerine yazmaz; hata olan aktarımı kısmen yapmak yerine reddeder. Katalogdaki **Tabloyu düzenle** ile mevcut sayfada en fazla 50 ürünün maliyet ve stokunu önizleyip onaylayabilirsiniz. Esnek sütun adları ve bilinçli mevcut ürün güncellemesi için aşağıdaki dosya sihirbazını kullanın.

## 4. Kanal profilleri ve dosya eşleştirme

```mermaid
flowchart TD
  A[Ürün kataloğu ve görseller] --> B[Kanal profili]
  F[CSV / TSV / XLSX / JSON dosyası] --> C[Sütun eşleştir ve önizle]
  B --> C
  C -->|Hataları düzelt| C
  C -->|Yerel aktarımı onayla| D[Yerel katalog veya finans kayıtları]
  D --> G[Fiyat ve katkıyı incele]
  G --> E[Taslak dosya ve görsel manifesti]
  E --> H[Kullanıcı ayrı olarak kontrol eder]
```

**Kanallar ve şablonlar → Evrensel kanal profili** bölümünü açın.

1. Mevcut bir kanal seçin veya yeni bir özel kanal (ör. Örnek Mağaza) ekleyin.
2. Normal dosya tabanlı iş akışı için **Dosya aktarımı** ve **Yerel dosya akışı** seçin. Para birimi, dosya biçimi, kodlama, sütun ayracı, ondalık ve binlik ayraçlar, tarih, çalışma sayfası, başlık ve ilk veri satırını dosyanıza göre ayarlayın.
3. Profili kaydedin. Kimlik bilgileri içermeyen, doğrulanmış JSON profil paketi olarak paylaşılabilir. İsteğe bağlı HTTPS satıcı paneli adresi yalnız kullanıcı seçerse açılır. Profil eklemek çalışan API entegrasyonu oluşturmaz.

Örneğin noktalı virgül ayracına, ondalık virgüle ve 30.11.2026 biçiminde tarihlere sahip bir CSV için bu ayarları seçin. Kimlik sütunlarını baştaki sıfırların kaybolmaması için metin olarak tutun. Profil iş akışında JPY gibi sıfır ondalıklı para birimleri desteklenir; BHD ve KWD gibi üç ondalıklı para birimleri sessizce yuvarlanmaz, reddedilir.

### Dosya eşleştirme sihirbazı

Kanallar ve şablonlardan **Dosya eşleştirme sihirbazı** adımını seçin.

1. Kanal ve aktarım hedefi seçin: ürünler, finans siparişleri, hakediş hareketleri veya ödemeler. CSV, TSV, XLSX ya da desteklenen JSON dosyasını yükleyip kaynak biçimini belirleyin.
2. Her zorunlu hedef alan için kaynak sütunu seçin. Uygunsa sabit değer (örneğin TRY) girin. İsteğe bağlı ileri sözlük, metin birleştirme ve doğrulama kuralları yapılandırılmış JSON'dur; çalıştırılabilir kod değildir.
3. Önizleme oluşturun. Önerilen satırları ve mevcut ürün farklarını inceleyin. Hatalı satırı düzeltip yeniden önizleyin.
4. Yeni ürünler için **Yalnız yeni ekle (mevcudu koru)** seçimini kullanın. Mevcut ürünleri bilinçli güncellemek istiyorsanız güncelleme seçeneğini ve fark tablosu onayını kullanın. Hedef kayıtlar değiştiyse güncel geçerli önizleme gerekir.
5. Hata sayısı sıfır olduğunda yerel atomik aktarımı onaylayın. Uygunsa tekrar kullanmak için eşlemeyi kanal profiline kaydedin.

Örnek: kaynak UrunKodu, Baslik, Maliyet, Adet sütunlarını hedef sku, name, cost, stock alanlarına eşleştirin; bütün dosya TRY ise currency için TRY sabiti seçin. Eksik zorunlu değerleri tahmin etmeyin.

Sihirbaz giriş sınırı 5 MB, 5.000 veri satırı ve 80 sütundur. Aktarımda formül yerine düz değer kullanın. XLSX için openpyxl ve etkin defusedxml koruması gerekir; alternatif olarak CSV kullanılabilir. Sihirbaz kaynak dosya baytlarını geçici olarak yerelde saklar, başarılı aktarımda siler; 7 günden eski terk edilmiş oturumları açılışta veya sihirbaz kullanımında temizler (en fazla 15 oturum).

## 5. Satış fiyatını hesaplayın ve kanal dosyası hazırlayın

Ürün stüdyosunun **Satış koşulları** adımını açın. Kanal ve ilgili SKU'ları seçin. Satış fiyatı, iskonto, komisyon, kargo ve diğer giderleri girin; indirim ve komisyon için sabit tutar veya oran seçenekleri vardır. Uygun alanlarda boş değer mevcut kaydı korur. Farkları önizleyin, hataları düzeltin ve sadece istediğiniz **yerel** kayıtları onaylayın. Zararına olan yerel planı kaydetmek için negatif katkıyı ayrıca onaylamak gerekir.

GUIDE-001 için örnek (TRY; oranlar uydurmadır):

| Kalem | Tutar |
|---|---:|
| Satış fiyatı | 200,00 |
| İskonto, satış fiyatının %10'u | −20,00 |
| Komisyon, indirim sonrası 180,00 tutarın %15'i | −27,00 |
| Kargo | −25,00 |
| Diğer gider | −5,00 |
| Birim maliyet | −100,00 |
| **Tahmini birim katkı** | **23,00** |

Katkı = satış fiyatı − iskonto − komisyon − kargo − diğer giderler − maliyet. Bu tahmini bir modeldir, net muhasebe kârı değildir. Oranlar, vergiler ve ek giderler ayrı kontrol edilmelidir. Hiçbir pazaryerinin güncel gerçek komisyon tarifesi olarak sunulmaz.

### Yükleme taslağını dışa aktarın

1. **Kanallar ve şablonlar → Yükleme şablonu dışa aktarımı** bölümünden hedef profili seçin.
2. CSV, TSV, XLSX veya JSON seçin. İsterseniz uyumlu XLSX şablonunu yükleyin; çalışma sayfası, başlık ve veri satırlarını belirleyin. Orijinal şablon korunur.
3. Hedef sütun eşlemesini (JSON yapılandırması) doğrulayın. Gerekli SKU'ları seçin. Boş SKU seçimi tüm ürünler anlamına gelir; kapsamı kontrol edin.
4. Yükleme taslağını ve gerekiyorsa **Görselleri + SKU manifestini ZIP indir** seçeneğiyle görsel paketini indirin. İsteğe bağlı HTTPS görsel URL öneki yalnız manifest/kayıtlara yazılır; uygulama adresi ziyaret etmez, görselleri barındırmaz.
5. Çıktıyı mağazanın güncel resmî gereksinimleriyle karşılaştırın. Esnafci dışında kendiniz yükleyip yüklemeyeceğinize karar verin.

Makro, formül, harici bağlantı, gömülü nesne, pivot veya çizim içeren XLSX şablonları reddedilir. Üretilen dosya yalnız taslaktır, pazaryerinin kabul edeceğinin kanıtı değildir. Uygulama mağazaya yazma çağrısı yapmaz.

## 6. Sipariş, stok ve finans

### Sipariş ve otomasyon simülasyondur

**Siparişler** ekranında yeni test oturumu oluşturup kataloğunuzdaki stokun ayrı kopyasını alın. Kanal, uydurma sipariş kimliği, SKU ve adet seçin. Test siparişini işleyin, kalan stok ve geçmişi inceleyin; tekrar koruması için aynı kimliği aynı içerikle yeniden deneyin, ardından test adedini geri almak için iptal edin. Stok yetersizse işlem reddedilir. Gerçek mağaza stoku veya ana katalog stoku bu test oturumuyla değişmez.

**Deneme Laboratuvarı → Stok & fiyat** bölümünde örnek oturum veya yerel kataloğun ayrı test kopyasını oluşturun. Rezerv, komisyon varsayımı, asgari katkı, isteğe bağlı hedef fiyat ve azami fiyat değişimi sınırını ayarlayın. Yalnız stok veya stok + fiyat seçin, engelleri önizleyin; sadece güncel ve geçerli planı test kayıtlarına uygulayın.

**Deneme Laboratuvarı → Toplu listeleme** bölümünde hazır uydurma iş akışını (2 ürün × 6 kanal) çalıştırın veya test oturumu kurun. Eşlemeleri belirleyin, taslağı inceleyip simülasyon kuyruğunu onaylayın; hata, yeniden deneme ve iptali deneyin. Otomatik ürün ilanı, canlı fiyat/stok gönderimi veya kesintisiz senkronizasyon yoktur.

### Finans ve hakediş karşılaştırması

**Finans** ekranında örnek kayıtlarla öğrenin veya yerel içe aktarılan kayıtları seçip sunulan şablonları indirin.

- Siparişler: kanal, sipariş/kalem kimliği, tarih, SKU, adet, para birimi, brüt satış, satıcı indirimi ve varsa tarihsel birim maliyet.
- Hakediş hareketleri: kanal, hareket kimliği/tarihi, para birimi, tür, işaretli tutar; isteğe bağlı sipariş/ödeme kimliği. Şablondaki desteklenen hareket türlerini kullanın.
- Ödemeler: kanal, ödeme kimliği, ödeme tarihi, para birimi ve tutar.

Ayrı dosyaları veya eşleştirme sihirbazını kullanın. Kanal ve para birimini, eşleşen kimlikleri, iadeleri, komisyonu, kargoyu, eksik tarihsel maliyetleri ve eşleşmeyen ödemeleri kontrol edin. Kayıtlı ödemeyi kayıtlı net hareketlerle karşılaştırın. Örneğin 180 TRY net hareket ve 177 TRY ödeme varsa fark −3 TRY olur. Eksik ödeme ya da usulsüzlük varsaymadan özgün ekstreleri inceleyin. Para birimleri ayrı tutulur; kur dönüşümlü muhasebe, banka teyidi, vergi, fatura ve gerçek muhasebe kârı kapsam dışıdır.

Finans aktarımı, sipariş simülasyonu ve otomasyon oturumu ayrı veri kümeleridir. Birbirini kendiliğinden değiştirmez, gerçek sipariş oluşturmaz.

## 7. Pazaryeri bağlantıları: gerçekte neler mevcut?

| Uyumluluk hedefi | Çevrimdışı doğrulanan yöntem | Canlı durum |
|---|---|---|
| Trendyol | Sentetik ürün/sipariş okuma adaptörü | Doğrulanmadı |
| Hepsiburada | Sentetik MPOP/OMS okuma adaptörü | Doğrulanmadı |
| Amazon Türkiye | Sentetik SP-API okuma adaptörü | Doğrulanmadı |
| ÇiçekSepeti | Sentetik ürün/sipariş okuma adaptörü | Doğrulanmadı |
| Pazarama | Sentetik yerel dosya köprüsü | Doğrulanmış canlı bağlantı yok |
| GetirÇarşı | Sentetik yerel dosya köprüsü | Doğrulanmış canlı bağlantı yok |

Bu 12 ürün/sipariş hedefi kontrolü uydurma verilerle yapıldı; gerçek satıcı hesabı veya gerçek API uç noktalarıyla değil. **Deneme Laboratuvarı → Kanal veri merkezi** bölümünde örnek, yerel dosya veya açıkça elde edilmiş API okuma kopyası veri alanını seçin. Örnekleri yükleyin ya da normalize JSON şablonunu aktarın; kaynak kimliklerini inceleyin, yerel SKU eşlemesini elle onaylayın ve kaynak değerlerini yerel katalogla karşılaştırın. Öneriler kendiliğinden bağlanmaz. Kısmi okuma kopyası tam mağaza envanteri değildir; katalog ve finans kayıtlarını otomatik güncellemez.

Yerel bağlantı kayıt sistemi dört yöntem tanımlar: dosya aktarımı, API kimlik bilgileri, resmî OAuth ve kullanıcı kontrollü tarayıcı asistanı. Dosya akışları yereldir; diğer yöntemler hazırlanmış veya deneysel altyapıyı ifade eder, çalışan bağlantı veya giriş kanıtı değildir. Canlı tarayıcı otomasyonu, kimlik bilgisi toplama hizmeti ve otomatik mağaza yazması etkin değildir. Canlı okuma deneyleri için ayrıca alınmış izin/kimlik bilgileri ve açıkça çalıştırılan ileri düzey CLI işlemi gerekir; [teknik geçmiş](HISTORY-tr.md) ve [gizlilik](../PRIVACY.md) belgelerine bakın. Üretimde kullanıma hazır olduğunu varsaymayın.

## 8. Veri, güvenlik, yedekleme ve güncelleme

Tarayıcı, bilgisayarınızın kendi yerel adresinde (127.0.0.1, varsayılan port 8766) sunulan çalışma alanını gösterir. Esnafci hesabı, bulut aboneliği veya normal kullanımda internet gerekmez. Sunucuyu ağa açmayın, yerel giriş kodunu paylaşmayın; onu çok kullanıcılı kimlik doğrulama sistemi olarak görmeyin. Karşılama sayfası ve giriş kodu hassastır.

Normal kurulu modda kullanıcı başına ayrı veri dizini kullanılır. Uyumluluk için eski dizin adı korunur:

| Platform | Varsayılan veritabanı |
|---|---|
| Windows | `%LOCALAPPDATA%/CommerceHub/commerce.sqlite3` |
| Linux | `~/.local/share/CommerceHub/commerce.sqlite3` veya mutlak XDG_DATA_HOME altında |
| macOS adayı | `~/Library/Application Support/CommerceHub/commerce.sqlite3` |

Flatpak ayrı korumalı alan veri yolu kullanır. Kaynaktan app.py ile --db olmadan başlatmak ayrı kaynak dizini veri yolunu kullanır. Aynı veritabanına kurulu ve taşınabilir iki kopyayla aynı anda erişmeyin.

- **Yedekleme:** Esnafci'den çıkın, gerçek veri dizinini bulun, tüm dizini güvenli kişisel bir yedekleme yerine kopyalayın. Güncellemeden önce yedeğin varlığını kontrol edin. Veritabanını paylaşmayın; Esnafci tarafından şifrelenmez ve içe aktarılmış kayıtları/görselleri içerebilir.
- **Güncelleme:** Uygulamadan çıkın, yedekleyin, doğru sürümü alın ve SHA-256 değerini yayın manifestiyle karşılaştırın. Taşınabilir uygulama dosyalarını değiştirin ya da uygun paketi kurun. Kişisel veri dizinini silmeyin. Açıldıktan sonra kayıtları kontrol edin. Kurulu veri dizinine eski veriyi taşıma açıkça başlatılır ve mevcut hedefin üzerine yazmaz. Bakınız: [veri taşıma rehberi](README-tr.md#eski-verileri-taşımak-isteğe-bağlı).
- **Kişisel veriyi silme:** Uygulamayı kaldırmak verileri silmek değildir. Sadece kayıtları gerçekten silmek istiyorsanız, çıkış yaptıktan ve yedeklerinizin durumunu göz önünde bulundurduktan sonra gerçek kişisel veri dizinini kendiniz silin. Başlatma sorununu gidermek için veri dizinini silmeyin.
- **Gizlilik:** API anahtarı, token, giriş kodu, müşteri kimliği veya kişisel dosya yolu gibi verileri GitHub sorunlarına yazmayın. Özgün görseller ve yerel finans/katalog kayıtları kalabilir; API okuma geçmişi kanal ve kaynak başına 20 kopyayla sınırlıdır. [Gizlilik](../PRIVACY.md), [Güvenlik](../SECURITY.md) ve [Kullanım koşulları](../TERMS.md).

## 9. Tarayıcı eklentisi — bağımsız hesaplayıcı

Doğru eklenti ZIP'ini tamamen açın. Tarayıcının eklenti yöneticisinde Chromium (Chrome/Brave/Edge) veya Opera için geliştirici modunu açıp **Paketlenmemiş öğe yükle** seçin. Firefox'ta `about:debugging#/runtime/this-firefox` → **Geçici eklenti yükle** → açılan klasördeki `manifest.json` dosyasını seçin. Firefox geçici eklentisi tarayıcı kapanınca kaldırılır. [Ayrıntılı kurulum rehberi](EXTENSION-STORE.md). Bunlar imzasız geliştirme adayları, mağaza onaylı eklentiler değildir. Gerçek Chromium ve Firefox testleri belirtilen kapsamda geçti; Brave, Edge ve Opera kendi ortamlarında ayrıca doğrulanmalıdır.

Eklenti simgesinden **Fiyat** sekmesini açın. Satış fiyatı, maliyet, iskonto %, komisyon %, kargo ve diğer giderleri girip Hesapla'yı seçin. Hedef birim katkı aracı verdiğiniz varsayımlara göre tahmini gerekli fiyatı bulur. **Toplu** bölümünde hesap tablosundan en fazla 1.000 satırı şu yedi sütun sırasıyla yapıştırın: SKU, fiyat, maliyet, iskonto %, komisyon %, kargo, diğer. Hesaplayın ve sonucu TSV olarak indirin. Değerleri kullanmadan önce kontrol edin. Eklenti masaüstünden bağımsızdır; alışveriş sitelerini okumaz, hesapları masaüstüne aktarmaz ve yalnız dil/tema tercihlerini saklar. İsteğe bağlı masaüstü bağlantısı varsayılan yerel portu açar.

## 10. Sık sorulan sorular ve geri bildirim

| Sorun | Ne yapmalıyım? |
|---|---|
| .py / .json kaynak dosyaları indirdim | Releases sayfasından işletim sistemi paketini alın; otomatik kaynak arşivini değil. [Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) içindeki `Esnafci-Windows-portable.zip` dosyasını kullanın; kaynak ZIP'inde EXE bulunmaz. |
| Tarayıcı açılmadı veya yerel adres cevap vermiyor | Önceden çalışan başka Esnafci var mı kontrol edin; güvenli biçimde kapatın. Bir kez yeniden açıp karşılama sayfasını kullanın. Tarayıcı doğru portu açıyor mu kontrol edin. Hizmeti internete açmayın. |
| Giriş kodu reddedildi | Mevcut çalıştırmanın özel karşılama sayfasındaki kodu kullanın; eski kodlar geçersizdir. Sayfayı paylaşmayın. Tekrarlanan hatalı denemelerden sonra en az 60 saniye bekleyin. |
| XLSX reddediliyor veya aktarım hata veriyor | Doğru biçimi seçin, zorunlu alanları ve satır önizlemesini kontrol edin, düz değer veya CSV kullanın. Koruma önlemlerini kaldırmayın. |
| Gerçek mağazanın stok/fiyatı değişmedi | Beklenen davranış: yerel kayıt, dosya taslağı ve simülasyon pazaryerine güncelleme göndermez. |
| Tarayıcıyı kapattım ama uygulama çalışıyor | Yerel sayfayı tekrar açıp Esnafci’den çık'ı seçin. Terminalde başlatılan test, kendi terminalinde Ctrl+C ile durdurulabilir. |
| Yeniden kurulumdan sonra kayıtlar görünmüyor | Normal/demo modu, işletim sistemi hesabı ve gerçek veri yolunu kontrol edin. Veritabanının üzerine yazmayın, eski kopyayı silmeyin. |

Daha fazla bilgi için Esnafci içinden **Yardım** ekranına gidin. Ekran kılavuzdan farklıysa uydurma veriyle sürüm, işletim sistemi, paket ve adımları bildirin. Gizli bilgi veya kişisel kayıt paylaşmayın. Öneriler, erişilebilirlik sorunları ve eksik satıcı iş akışları [GitHub Issues](https://github.com/TrickyBogard/esnafci/issues) üzerinden paylaşılabilir. Güvenlik açıklarında herkese açık sorun yerine [Güvenlik](../SECURITY.md) belgesini takip edin.

Esnafci, bağımsız ve topluluk odaklı bir projedir. Geliştirici gerçek bir mağazayı Esnafci ile işletmediği için satıcıların deneyim ve önerileri çok değerlidir. Üretime hazır olduğumuzu veya pazaryeri onayı aldığımızı ileri sürmeden birlikte geliştirmek istiyoruz.
