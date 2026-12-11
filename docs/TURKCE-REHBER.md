# Automation Forge Türkçe başlangıç ve sunum rehberi

## 1. Projeyi bir cümlede anlat

Automation Forge, e-posta ayırma, fatura okuma ve rapor oluşturma gibi tekrar eden işleri çalıştırıp sonuçlarını gösteren, kendi bilgisayarına veya müşterinin sunucusuna kurulabilen bir otomasyon uygulaması.

Örneğin bir muhasebe ekibi gelen PDF faturalarından fatura numarası, satıcı ve toplamı elle aktarıyor. Forge bu alanları çıkarıp başka uygulamaların kullanabileceği bir sonuç üretir. İlk denemede dosyayı panelden verirsin. Daha sonra n8n ile faturanın geldiği sistemden işin otomatik başlamasını sağlayabilirsin.

Amaç, her iş için kullanıcı girişini, dosya almayı, arka planda çalıştırmayı, hata kaydını ve onay sürecini yeniden kurmamak. Müşteriye göre gelen veri, iş kuralları ve sonucun gideceği yer değişir.

| Terim | Forge'daki karşılığı |
| --- | --- |
| Workflow | İşin tarifi. Örneğin e-postayı ayır ve özetle. |
| Execution | Bir tarifin bir veriyle çalıştırılması. Üç e-posta, üç ayrı kayıt demek. |
| Worker | Sıradaki işi arka planda çalıştıran süreç. |
| API | Panelin ve diğer sistemlerin iş göndermek ve sonuç almak için kullandığı arayüz. |
| Webhook | Bir olay oluştuğunda başka bir uygulamadaki adrese veri göndermenin yolu. |
| JSON | Alan adları ve değerleriyle tanımlanan, uygulamaların okuyabildiği veri biçimi. |
| Mock | Gerçek model çağrısı yapmadan yerel kurallarla çalışan demo modu. |
| CI | GitHub'ın gönderilen kodu derleyip otomatik testlerden geçirmesi. |

## 2. Sıfırdan kur

Docker Desktop'ı aç. Depo özelse erişimi olan bir Git oturumu kullan. PowerShell'de ayrı bir demo klasörüne klonla.

```powershell
git clone https://github.com/ahmet-erduran/automation-forge.git automation-forge-demo
Set-Location automation-forge-demo
Copy-Item .env.example .env
```

1. `.env` dosyasında `POSTGRES_PASSWORD` değerini bu kuruluma özel, en az 24 karakterli rastgele bir harf-rakam parolasıyla doldur. İlk kullanımda `FORGE_PROVIDER=mock` ile başla.
2. `FORGE_BIND_HOST=127.0.0.1` paneli kendi bilgisayarından erişilecek şekilde bağlar. Yeni kurulumun varsayılan portu `8080`. Port doluysa `FORGE_PORT` için boş bir port seç.
3. Servisleri başlatıp yönetici hesabını oluştur. İkinci komut panel girişinde kullanacağın parolayı ister. Veritabanı parolası ayrı bir ayardır.

```powershell
docker compose up -d --build --wait
docker compose exec api python -m forge.cli user-add admin --role admin
docker compose ps
```

4. Yeni kurulum için `http://127.0.0.1:8080` adresine, farklı port seçtiysen kendi adresine git. Mevcut yerel demo kurulumu `http://127.0.0.1:8081` kullanıyor. Kullanıcı adı `admin`.
5. İşin bitince `docker compose stop` ile servisleri durdurabilirsin. Aynı kurulumu tekrar açmak için `docker compose up -d --wait` kullan.

[Kurulum ayrıntıları](../README.md) ve [işletim kılavuzu](../ops/README.md).

## 3. Beş dakikada göster

Sunumdan önce `python demo/run.py` komutunu çalıştır. Yönetici parolasını sorar, sentetik verilerle dokuz işi dener ve her şey yolundaysa `9/9 passed` yazar. Port `8080` değilse önce `$env:FORGE_URL = "http://127.0.0.1:8081"` gibi kendi adresini ver. Video kaydı için [iki dakikalık çekim ve konuşma planına](DEMO-2-DAKIKA.md), daha kapsamlı bir sunum için [beş dakikalık demoya](DEMO.md) bak.

1. **Workflows → Email classification** seç. Hazır iade örneğini değiştirmeden **Run workflow** düğmesine bas.
2. **Executions** ekranında satırın tamamlanmasını bekle. Gerekirse **Refresh**'e bas. **View → Result** altında `billing` kategorisini ve özeti göster. Çıktı, iade kararını verecek kişi veya bağlı süreç için veri sağlar.
3. **Workflows** ekranına dön. **Execution input JSON** alanına aşağıdaki örneği koy ve tekrar çalıştır. Varsayılan kurallarla ikinci işin kategorisi `sales` olur. İki işin geçmişte ayrı kaldığını göster.

```json
{
  "subject": "Quote",
  "body": "Could you share your pricing?"
}
```

4. Dosyayla örnek vermek için **PDF invoice extraction** işini aç ve bir örnek PDF yükle. [Sentetik taranmış fatura](../tests/fixtures/scanned-invoice.pdf) kullanılabilir. Sonuçta fatura numarası, tarih, satıcı ve toplamı göster. **Download result JSON** ile sonucu indir.
5. **Errors** başarısız işleri, **Usage** model kullanımını ve tahmini maliyeti gösterir. Yönetici **Save defaults** ile iş ayarlarını sonraki çalıştırmalar için kaydedebilir.

## 4. On hazır işin girdisi ve sonucu

| İş | Girdi | Sonuç |
| --- | --- | --- |
| E-posta sınıflandırma | Konu ve mesaj | Kategori ve özet |
| PDF fatura çıkarımı | Metin içeren veya taranmış PDF | Fatura numarası, tarih, satıcı ve toplam |
| Destek talebi sınıflandırma | Talep başlığı ve açıklaması | Kategori, öncelik ve özet |
| Excel ve CSV raporu | Dosya ve sütun seçimi | Satır sayısı, toplam, en küçük ve en büyük değerler |
| Web sitesi takibi | İzin listesinde olan HTTPS adresi | Sayfanın önceki kontrole göre değişim durumu |
| RSS ve haber toplama | İzin listesinde olan RSS veya Atom kaynakları | Tekrarları ayıklanmış haber başlıkları |
| Form işleme | Form kimliği ve alanları | Kontrol edilmiş alanlar ve yapılandırılmışsa onaylı gönderim |
| CRM aday değerlendirme | Firma, bütçe ve ihtiyaç | İş kurallarına göre satış adayı puanı |
| Toplantı özeti | Toplantı metni | Özet, kararlar ve yapılacak işler |
| Dokümandan veri çıkarma | Belge metni ve alan adları | Seçili alanları içeren JSON |

Varsayılan e-posta anahtar kelimeleri İngilizcedir ve tam kelime olarak aranır. Örneğin `ödeme` kuralı `ödemeyi` kelimesini yakalamaz, bu yüzden ekli halleri de listeye yaz. Türkçe kullanım için müşterinin örnek mesajlarına göre kategori kurallarını düzenleyebilirsin. Taranmış PDF'lerde uygulama görüntüdeki yazıyı Türkçe veya İngilizce OCR ile okuyabilir. Örnekler ve ayar alanları için [workflow kılavuzuna](WORKFLOWS.md) bak.

## 5. Bir iş arka planda nasıl ilerler?

```mermaid
flowchart LR
    A["Panel veya n8n"] --> B["FastAPI girdiyi doğrular"]
    B --> C["PostgreSQL işi kaydeder"]
    C --> D["Zamanlayıcı iş kimliğini Redis üzerinden iletir"]
    D --> E["Celery worker işi çalıştırır"]
    E --> F["Sonuç kaydedilir ve panelde görünür"]
```

- **React panel** işleri, geçmişi ve onay ekranını gösterir. **FastAPI** kullanıcının yetkisini ve gelen veriyi kontrol eder.
- **PostgreSQL** girdiyi, kullanılan ayarları ve sonucu saklar. **Alembic** veritabanı şemasındaki değişiklikleri sırayla uygular.
- **Redis** arka plan işinin kimliğini taşır, **Celery** işi çalıştırır. Kesinti sonrası güvenli işler veritabanındaki kayıt üzerinden yeniden sıraya alınabilir. İki worker aynı işi alırsa kaydı koşullu olarak üstlenen ilerler.
- **Yapay zekâ ihtiyaca göre eklenir.** E-posta kategorisini yerel kurallar belirler. Gemini, OpenAI uyumlu bir servis, Anthropic veya Ollama ile özet iyileştirilebilir. Mock modunda özet, metnin ilk cümleleridir. Gerçek modele veri gidecekse veya bir form dışarı gönderilecekse yönetici girdiyi ve hedefi kontrol edip iş için **Approve execution** düğmesine basar.
- **n8n** bir olay olduğunda Forge'a veri iletebilir. Hazır örnekler işi başlatır ve çalışma kimliğini alır. Sonucu geri almak için akışa `GET /api/executions/{id}` isteği yapan bir adım eklemen gerekir.

[Mimari](../ARCHITECTURE.md), [kod okuma rehberi](../PROJECT_GUIDE.md) ve [n8n örnekleri](../n8n/README.md).

## 6. Gerçek bir müşteri geldiğinde

1. Müşterinin tekrar ettiği tek bir işi seç. Şu üç soruyu cevapla. Veri nereden geliyor? Hangi işlem yapılacak? Sonuç kime veya hangi sisteme gidecek?
2. Müşterinin onayladığı örneklerle kuralı ve başarı ölçütünü belirle. Bir fatura alanı eksik çıkarsa kimin kontrol edeceğini de kararlaştır.
3. Önce hazır bir workflow'u sentetik verilerle dene. Panelde kurallar yetmezse `forge/workflows/` içinde işleyici, giriş şeması ve test ekle.
4. Gerekirse n8n ile kaynağı bağla. Model veya webhook gerekiyorsa önce müşteri verisinden ayrı bir test ortamı kullan. Gönderilecek veriyi ve hedefi kontrol edip ilgili çalıştırmayı onayla.
5. Teslimden önce ayrı müşteri kurulumu, HTTPS, kullanıcı rolleri, yedekleme ve veri saklama ayarlarını belirle. İlk gerçek çalıştırmaları **Executions** ve **Errors** ekranlarından izle.

[Güvenlik adımları](../SECURITY.md) ve [işletim kılavuzu](../ops/README.md).

## 7. Bilmen gereken sınırlar

- Bekleyen bir onayı reddetme düğmesi yok. Onaylanmayan iş listede kalır ve veri saklama komutu onu temizlemez.
- Hesap kapatma veya rol değiştirme komutu yok. `password-reset` hesabın açık oturumlarını sonlandırır.
- API anahtarı en fazla yedi gün geçerli. Saatlik n8n akışlarında anahtarı yenilemen gerekir.
- Fatura okuma, etiketli alanlarla çalışır. Farklı düzenlerde alan boş kalabilir, sonucu bir kişi kontrol etmeli.
- Yük testi yapılmadı ve gerçek müşteri ortamında kullanılmadı.

Tam liste [denetim raporunda](../AUDIT_REPORT.md).

## 8. Biri sorarsa ne dersin?

| Soru | Verebileceğin kısa cevap |
| --- | --- |
| Kodu nerede, uygulama nerede? | Kod ve test sonuçları GitHub'da. Uygulama Docker ile yerel bilgisayarda veya kurduğumuz sunucuda çalışıyor. |
| Yapay zekâ şart mı? | Örnek e-posta, rapor ve fatura yerel olarak çalışıyor. Daha esnek metin işleme gerekirse onaylı model çağrısı eklenebiliyor. |
| n8n'in görevi ne? | Uygulamaları bağlamak ve işi gerektiğinde otomatik başlatmak. Forge işi işliyor ve kaydını tutuyor. |
| İş yarıda kalırsa ne oluyor? | İş kaydı PostgreSQL'de kalıyor. Güvenli işler yeniden sıraya alınabiliyor. Dış gönderimin sonucu belirsizse alıcıdaki kayıt kontrol ediliyor. |
| Çalıştığını nasıl doğruladınız? | Otomatik Python, Docker ve tarayıcı testleri geçti. Ayrıca Gemini'ye gerçek bir test isteği gönderdik ve yerel n8n onaylı bir HTTPS form gönderimini başarıyla aldı. |
| Müşteriye tam olarak ne sunuyorsun? | Hazır paneli ve iş altyapısını kullanarak müşterinin tekrar eden bir işini kurallar, girdi kaynağı ve çıktı hedefiyle birlikte hazırlayıp test ediyorum. |

[Teknik görüşme soruları](../PROJECT_GUIDE.md#technical-interview-questions) ve [doğrulama raporu](../DEVELOPMENT_REPORT.md).
