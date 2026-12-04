# Amiral Battı test senaryoları

Windows’ta proje klasöründe iki ayrı PowerShell penceresi aç. Her pencerede `python main.py` komutunu çalıştır. Birinci pencerede portu `5050` seçip **Oyun Kur** düğmesine bas. İkinci pencerede IP adresini `127.0.0.1`, portu `5050` girip **Oyuna Katıl** düğmesine bas. Farklı bilgisayarlarla aynı yerel ağda oynarken katılan oyuncu, oyunu kuran bilgisayarın yerel IPv4 adresini girer.

Her senaryoya yeni bir oyunla başla. Oyunu kuran oyuncu ilk hamleyi yapar.

## 1. J10’da geçersiz radar

1. Oyunu kuran pencerede radar hakkının 3 olduğunu kontrol et.
2. **Radar (3)** düğmesine bas ve rakip tahtasında J10’a tıkla.
3. Hak sayısını, sıra göstergesini ve iki tahtayı kontrol et. Ardından aynı radar seçiliyken G7’ye tıkla.

**Beklenen sonuç**  
J10’daki 4×4 alan tahtanın dışına taşar. Sunucu hamleyi reddeder ve ekranda nedenini gösterir. Radar hakkı 3 olarak kalır, tahtalar değişmez ve sıra aynı oyuncudadır. G7’de alan G7–J10 arasına sığar. Radarı kullanan oyuncu o alandaki vurulmamış gemi karelerinin sayısını görür. Hakkı 2’ye iner ve sıra rakibe geçer.

## 2. H8’de geçerli 3×3 torpido

1. İlk hamlede **Torpido (2)** düğmesine bas ve rakip tahtasında H8’e tıkla.
2. H8–J10 arasındaki dokuz kareyi iki pencerede karşılaştır.

**Beklenen sonuç**  
Dokuz karenin her biri gemi varsa isabet, suysa ıska olarak işaretlenir. Atışı yapanın rakip tahtasındaki işaretler diğer oyuncunun kendi tahtasındakilerle eşleşir. Yeni isabet ve ıska sayılarının toplamı 9 olur. Atanın torpido hakkı 1’e iner, rakibinki 2 olarak kalır ve sıra rakibe geçer.

## 3. TCP üzerinden sırayla oynama

1. İlk pencerede oyunu kur. İkinci pencereyi bağlamadan önce bekleme mesajını ve pencerenin yanıt verdiğini kontrol et.
2. İkinci pencereden bağlan. İki oyuncunun kendi gemilerini gördüğünü ve rakip tahtalarının başlangıçta boş göründüğünü kontrol et.
3. Oyunu kuran pencerede **Ateş** ile B2’ye tıkla. Diğer pencerenin kendi tahtasında B2’yi kontrol et.
4. Katılan pencerede **Ateş** ile C3’e tıkla. İlk pencerenin kendi tahtasında C3’ü kontrol et.

**Beklenen sonuç**  
İlk atıştan sonra yalnızca katılan oyuncunun hamle düğmeleri etkinleşir. İkinci atıştan sonra sıra oyunu kuran oyuncuya döner. İki penceredeki isabet ve ıska işaretleri ilgili tahtalarda eşleşir. İki oyuncunun da 3 radar ve 2 torpido hakkı kalır.

## 4. Oyun sırasında bağlantının kesilmesi

1. Bağlantı kurulduktan sonra pencerelerden birini kapat.
2. Açık kalan pencerede durum mesajını ve hamle düğmelerini kontrol et.

**Beklenen sonuç**  
Kalan oyuncu bağlantının kesildiğini görür. Hamle düğmeleri kapanır ve **Oyun menüsü** düğmesiyle yeniden oyun seçilebilir.

Oyun kuralları ve TCP testlerini proje klasöründe `python -m unittest -v` komutuyla çalıştırabilirsin.
