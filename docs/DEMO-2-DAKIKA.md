# Automation Forge · 2 dakikalık portföy demosu

Bu akış, Automation Forge'un bir geliştiricinin farklı müşteriler için tekrar kullanabileceği altyapıyı nasıl sağladığını iki örnekle gösterir. Hazır bir iade e-postasını sınıflandır ve taranmış bir faturayı yapılandırılmış JSON'a dönüştür.

## Çekimden önce

1. [Kurulum adımlarını](../README.md#quick-start) tamamla. Varsayılan panel adresi `http://127.0.0.1:8080`. Yerel kurulumun 8081 kullanıyorsa `http://127.0.0.1:8081` adresini aç.
2. `FORGE_PROVIDER=mock` ayarını kullan ve kayda başlamadan giriş yap. Görüntüde yalnızca sentetik iş kayıtları olan bir kurulum kullan.
3. [Taranmış örnek faturayı](../tests/fixtures/scanned-invoice.pdf) dosya seçim ekranına hazırla. Bir prova yap ve iki çalıştırmanın sonucunu kontrol et.
4. Tarayıcıda **Workflows** sekmesini aç. Sırada bekleme uzarsa kesip aynı işin **Succeeded** durumundan devam et. Ekranda durum geçişini göstermek için bir iki saniye bırak.

## Çekim planı ve konuşma metni

| Süre | Ekranda ne yap | Ne söyle |
| --- | --- | --- |
| **0:00–0:15** | **Workflows** ekranında akış listesini ve üstteki başarı istatistiklerini göster. | “Automation Forge, şirketlerde tekrar eden işleri otomatikleştirmek için geliştirdiğim bir araç. Farklı müşteriler için aynı paneli, API’yi ve arka plan servislerini kullanabiliyorum.” |
| **0:15–0:42** | **Email classification** akışını aç. `Refund request` örneğini göster ve **Run workflow** düğmesine bas. **Executions** açılınca gerekirse **Refresh** yap. En yeni `email` satırında **View → Result** bölümünü göster. | “Bu örnekte bir müşteri iki kez ödeme yaptığını söylüyor. Akışı çalıştırınca iş kuyruğa giriyor. Sonuçta e-postanın faturalandırma kategorisine alındığını ve bir özet üretildiğini görüyoruz.” |
| **0:42–1:20** | **Workflows → PDF invoice extraction → Load a PDF** yolunu izle ve `scanned-invoice.pdf` dosyasını seç. **Run workflow** düğmesine bas, yeni `invoice` kaydında **View**’a gir. Gerekirse **Input** bölümünü daralt ve **Result** altında `INV-204`, `Cedar Supply` ve `USD 825.50` değerlerini göster. **Download result JSON** düğmesini işaret et. | “Bu fatura taranmış bir PDF. Sistem OCR ile metni okuyor ve fatura numarası, satıcı ve toplam tutarı ayrı alanlara çıkarıyor. Sonucu JSON olarak indirebiliyorum. Farklı fatura düzenlerinde alanları kullanmadan önce kontrol etmek gerekiyor.” |
| **1:20–1:43** | Aynı kayıtta **Configuration snapshot** bölümünü aç. Ardından **Usage** sekmesindeki `mock` satırını ve tahmini maliyeti göster. | “Her çalıştırmanın girdisi, ayarları ve sonucu geçmişte duruyor. Burada çevrimdışı örnekleri çalıştırdığım için model tokenı ve tahmini model maliyeti sıfır. Harici bir modele veri gönderilmesi veya formun webhook’a teslimi için yönetici onayı gerekiyor.” |
| **1:43–2:00** | GitHub README’sine geç ve demo ile Türkçe rehber bağlantılarını göster. | “Arka planda FastAPI, PostgreSQL, Redis ve Celery var. Akışlar panelden, API’den veya n8n üzerinden başlatılabiliyor. Kurulum ve örnekler GitHub deposunda.” |

## Prova kontrolü

- E-posta sonucunda `category` değeri `billing` ve `summary` alanı dolu.
- Fatura sonucunda `invoice_number`, `vendor` ve `total` alanları yukarıdaki örnek değerlerle eşleşiyor.
- **Usage** altında `mock` satırı sıfır token gösteriyor. Tahmini maliyet gösterimi model çağrılarını kapsar.
- Çekimdeki işlem JSON indirmeye kadar gidiyor.

[Beş dakikalık teknik demo](DEMO.md) · [Türkçe kurulum ve proje rehberi](TURKCE-REHBER.md)
