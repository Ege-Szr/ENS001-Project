# ENS001-Project: DSDE ile 2E-VRPLDTW (Ca1 örnekleri)

Bu klasör, aşağıdaki makaledeki **DSDE** algoritmasının (Decision Space Diversity
Enhancement constrained multi-objective hybrid Differential Evolution) Python
uygulamasıdır:

> F. Yu, C. Li, Q. Chen, Y. Li, Y. Chen, X. Yang. *Multi-objective two-echelon
> vehicle-drone routing with load-dependent drone under pickup delivery time
> windows.* Transportation Research Part E 217 (2027) 105195.

Kod, yazarların MATLAB/PlatEMO reposundan satır satır Python'a taşındı:
[Yu970623/DSDE-2EVRPLDTW](https://github.com/Yu970623/DSDE-2EVRPLDTW). Repodaki
**yalnızca Ca1 örnekleri** (12 örnek) kullanılıyor.

## Problem (kısa özet)

* **1. kademe:** Kamyonlar depodan uydulara (satellite) teslimat kolilerini taşır.
* **2. kademe:** Dronlar uydudan kalkar, sırayla müşterilere teslimat (delivery)
  veya toplama (pickup) yapar ve son müşteriye **en yakın** uyduya döner.
* **Kısıtlar:** Sert zaman pencereleri, dron kapasitesi (10 kg), batarya (550 Wh).
  Dronun güç tüketimi anlık yüke bağlı: `P = (W + y)^(3/2) · sqrt(g³ / (2ρζn))`.
  Erken gelen dron havada bekler (hover) ve bu da enerji harcar.
* **Amaçlar (ikisi de minimize):**
  * `f1` = aktivasyon maliyeti = 12.5 · (kamyon turu) + 3.36 · (dron turu)
  * `f2` = operasyon maliyeti = kamyon mesafe maliyeti + dron enerji maliyeti

## Arayüz

Tarayıcıda çalışan, kurulum gerektirmeyen bir arayüz var. Proje klasöründe:

```bash
python arayuz.py
```

Tarayıcıda `index.html` açılır. Algoritma tarayıcıda, `dsde/` klasöründeki Python kodunun aynısıyla
çalışır ([Pyodide](https://pyodide.org), `web/pyodide/` içinde; internet gerekmez). Sekmeler:

| Sekme | İçerik |
|---|---|
| Problem ve Veri | Örnek haritası, amaç fonksiyonları, kısıtlar, Tablo 2 parametreleri, mesafe/süre matrisleri (CSV indirilebilir) |
| DSDE (makale) / DSDE+SA / DSDE+VNS | Rota haritası ve animasyonu, kamyon turları, dron seferleri (talep, enerji), Pareto çözümleri, Pareto cephesi, HV yakınsaması |
| Karşılaştırma | Üç yöntemin aynı koşudaki sonuçları yan yana |
| Deney sonuçları | 12 Ca1 örneğinde önceden hesaplanmış sonuçlar (`web/data/deney.json`) |
| Hakkında | Yöntemler ve kaynaklar |

Tarayıcıdaki Python bilgisayardakinden yaklaşık 2–3 kat yavaş: 15 müşterili örnekte üç yöntem birlikte
yaklaşık 40 saniye sürer. 50 ve 100 müşterili örneklerin sonuçları *Deney sonuçları* sekmesindedir.
Bu sekmenin verisini yenilemek için:

```bash
python run_dsde.py -r 8
```

```bash
python web/deney_verisi.py results
```

Sayfa doğrudan dosyadan (`file://`) açılırsa tarayıcı Python'u yükleyemez; `arayuz.py` ile ya da
GitHub Pages üzerinden açılmalıdır.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
```

```bash
python run_dsde.py -i Ca1_23_15 --plot
```

```bash
python run_dsde.py -i all -r 8 -w 4 --plot -o results
```

```bash
python tests/test_dsde.py
```

| Parametre | Varsayılan | Açıklama |
|---|---|---|
| `-i` | `all` | Örnek adları ya da `all` (12 Ca1 örneği) |
| `-r` | 1 | Örnek başına bağımsız koşu (makalede 8) |
| `-w` | işlemci sayısı | Paralel süreç sayısı |
| `--ls` | `all` | Rötuş yöntemi: `reloc` (orijinal DSDE), `sa`, `vns` ya da `all` (üçü) |
| `--N` / `--maxFE` | 20 / 2000 | Popülasyon / değerlendirme bütçesi (makaledeki gibi) |
| `--de-params` | `repo` | `repo`: CR, F, proM, disM her nesil rastgele (DSDE.m); `paper`: CR=1, F=0.5 |
| `--theta` | 0 | Uyduda koli hazırlama süresi θ (dk). Makalede kıyaslamalar θ=0 ile |
| `--fix-truck-time` | kapalı | Kamyon varış zamanlarında repodaki hatayı düzeltir (aşağıya bakın) |
| `--plot` | açık | Rota, Pareto kümesi ve HV yakınsama grafikleri |

Örnek adı `Ca1_<depo><uydu>_<müşteri>` biçimindedir: `Ca1_23_15` = 2 depo,
3 uydu, 15 müşteri. Veri dosyaları `data/Ca1/` altında (repodaki `Instance/`
klasöründen alındı).

### Çıktılar (`-o` klasörü)

* `<örnek>_run<k>.json`: HV, süre, baskın olmayan çözümler (kamyon ve dron
  rotaları okunur biçimde, ör. `S2 -> C5 -> C9 -> S1`), nesil geçmişi
* `<örnek>_run<k>_routes.png`, `_front.png`, `_hv.png`: grafikler (`--plot` ile)
* `summary.csv`: örnek başına ortalama HV, yazarların repodaki HV'si ile birlikte

## DSDE+SA ve DSDE+VNS

Decoder'ın rötuş (yerel arama) adımı üç şekilde yapılabiliyor; DSDE'nin geri
kalanı (HDE, dinamik kısıt toleransı, niş seçimi) üçünde de aynı:

| Sürüm | Rötuş |
|---|---|
| DSDE | Orijinal: aynı rota içinde taşıma, ilk iyileşmede durur |
| DSDE+SA | Benzetimli tavlama: daha kötü planı sıcaklığa bağlı olasılıkla kabul eder |
| DSDE+VNS | Değişken komşuluk araması: takılınca daha büyük hamle türüne geçer |

SA ve VNS aynı beş hamleyi kullanır (`dsde/local_search.py`): rota içi taşıma,
rota içi yer değiştirme, rota içi 2-opt, rotalar arası taşıma (boşalan dron
seferi silinir) ve rotalar arası takas. İkisi de aynı başlangıç planından ve
aynı bütçeyle (x[8]'e göre 30, 50 ya da 100 plan değerlendirmesi) başlar.
Karşılaştırma kuralı her yerde aynı: önce toplam kısıt ihlali, eşitse f1 + f2.
SA kısıt ihlalini artıran planı kabul etmez. Aynı koşu numarasında üç sürüm de
aynı başlangıç popülasyonunu kullanır.

`summary.xlsx` içindeki **Karşılaştırma** sayfasında her örnek için üç sürümün
ve yazarların HV değeri, süreler, rötuş kazancı (rötuşun planı yüzde kaç
iyileştirdiği) ve Wilcoxon sıra toplamı testinin sonucu (DSDE'ye göre `+` daha
iyi, `-` daha kötü, `=` fark yok; en az 2 koşu gerekir) yer alır.

## Mesafe ve süre matrisleri

Her örnek için `matrisler/<örnek>_matris.xlsx` dosyası yazılır: düğümler,
mesafe (km = koordinat farkı / 10), kamyon süresi (60·d/30 dk), dron süresi
(60·d/10 dk) ve kademeli süre matrisi (depo/uydu arası kamyon, müşteri içeren
yaylar dron, izin verilmeyen yaylar "–"). Değerler Excel'deki formüllü matrisle
aynıdır.

## Kod yapısı ve MATLAB karşılıkları

| Python | Repodaki dosya | Görev |
|---|---|---|
| `dsde/instance.py` | `extractdata.m`, `Ca1_*_TW.m` (Setting) | CSV okuma, mesafeler, filo, T1/T2 süreleri |
| `dsde/decoder.py` | `aimFcn6.m`, `instert_cus.m` | Genotip → rota (öncelik skoru, en ucuz ekleme, rota silme, yerel arama) |
| `dsde/evaluation.py` | `insert_sat.m`, `mfirst.m`, `msecond.m`, `time_violate.m`, `cap_realtime.m` | 1. kademe kurulumu, maliyetler, enerji, zaman penceresi ihlali |
| `dsde/problem.py` | `Ca1_*_TW.m` (Evaluation) | Zaman penceresi gevşetme, elit güdümlü hibrit mutasyon (Denk. 52-53) |
| `dsde/ndsort.py` | PlatEMO `NDSort.m`, `NDSort_Mod.m` | CDP ve DSDN-CDP sıralaması (Denk. 48-49) |
| `dsde/selection.py` | `EnvironmentalSelection_M.m`, `ArchiveUpdate.m`, `OperatorDE.m` | Çevresel seçim, arşiv, DE operatörü |
| `dsde/algorithm.py` | `DSDE.m` | Ana döngü (makaledeki Algoritma 1) |
| `dsde/metrics.py` | PlatEMO `HV.m` | Hipervolüm (yazarların sonuçlarıyla aynı normalizasyon) |

### Kodlama (genotip): 10 gerçel değer, [0, 1]

* `x[0..5]`: 6 müşteri özelliğinin softmax ağırlıkları (zaman penceresi merkezi
  ve genişliği, en yakın uydu mesafesi, talep, zaman boşluğu, yük-enerji
  duyarlılığı). Skoru küçük olan müşteri önce eklenir.
* `x[6..7]`: skora eklenen küçük sinüs bozulmasının fazı
* `x[8]`: yerel arama yoğunluğu (3 / 5 / 10 tur)

## Makaledeki bileşenlerin koddaki yeri

| Makale | Kod |
|---|---|
| Dinamik kısıt toleransı ε (Denk. 51) | `algorithm.py`: ε eşiğinin altındaki CV seçim sırasında 0 sayılır |
| Zaman pencerelerinin dinamik gevşetilmesi (Şekil 5c) | `problem.py`: pencereler ±y kadar genişletilir; y, bütçenin %80'inde 0 olur |
| DSDN-CDP + dinamik niş yarıçapı N_R (Denk. 49-50) | `ndsort.nd_sort_mod`, `algorithm.py` (σ, durgunluk tespiti ile açılır) |
| Elit güdümlü / elite çekilen mutasyon (Denk. 52-53) | `problem.py` (`evaluate`) |
| DE mutasyonu (Denk. 54) + polinom mutasyon | `selection.operator_de` |
| Son %20'de katı uygunluk | `algorithm.py`: CDP, orijinal pencerelerle |

## Repoya göre bilinçli farklar

Kod repoyu birebir izliyor. Sadece aşağıdaki noktalarda farklı davranıyor:

1. **Çökme hatası:** `aimFcn6.m` içinde `All_routes2` hiç tanımlanmıyor.
   `[routes2_cell{:}]` olarak tanımlandı (amaçlanan buydu).
2. **ε hiç çalışmıyordu:** `DSDE.m` koşulu `Problem.maxFE <= Tc` (2000 ≤ 80)
   hiçbir zaman doğru olmadığı için ε hep 0 kalıyordu. Makaledeki nesil tabanlı
   kural (Denk. 51) kullanıldı. Kısıt değerleri kalıcı olarak sıfırlanmıyor,
   sadece seçimde 0 sayılıyor (Algoritma 1, satır 24-27).
3. **Gerçek uygunluk:** Repoda çözümler o neslin *gevşetilmiş* zaman
   pencereleriyle değerlendiriliyor ve bu değerler arşive giriyor. Bu yüzden
   gerçekte uygun olmayan çözümler (ör. Ca1_23_15'te f1 = 19.22) "uygun"
   görünebiliyor. Burada her çözüm ayrıca **orijinal** pencerelerle de
   değerlendiriliyor: seçim gevşetilmiş değerleri, arşiv/HV/raporlama ve son
   %20'deki katı CDP orijinal değerleri kullanıyor.
4. **σ:** `floor(|μ−t|/3)` 0 çıkabildiği için makaledeki `max(1, |μ−t|/3)`
   kullanıldı.
5. **θ:** `time_violate.m` içinde `tau_load = 5` sabit yazılmış (duyarlılık
   analizinden kalmış olmalı). Makaledeki kıyaslama ayarı θ = 0 varsayılan
   yapıldı. `--theta` ile değiştirilebilir.

Repoda olduğu gibi bırakılan ve bilinmesi gereken davranışlar:

* **Kamyon zamanları:** `time_violate.m` / `msecond.m`, birden fazla kamyon
  turu olduğunda indeks hatasına düşüyor ve `try/catch` tüm varış zamanlarını
  0 yapıyor. Ayrıca uydu→uydu süresi yanlış satırdan okunuyor. Varsayılan olarak
  bu davranış korunuyor (sonuçlar repoyla karşılaştırılabilsin diye).
  `--fix-truck-time` düzeltilmiş hesabı kullanır.
* `c1` (dron kapasite ihlali) `msecond.m`'de hiç güncellenmediği için hep 0.
  Kapasite, kod çözücüde ekleme sırasında zaten kontrol ediliyor.
* Kısıt vektörü `[c1, c2, c3, c4, c5]` ve `c5 = c1+c2+c3+c4` (repodaki gibi).
* Birim maliyetler koddaki gibi: kamyon 0.1286 / mesafe birimi (mesafe =
  koordinat/10), dron 0.001 / Wh.

## Doğrulama

* Ca1_23_15, seed 0: HV = **0.135585**. Yazarların repodaki 1. koşusu
  (`Data/DSDE/DSDE_Ca1_23_15_TW_M2_D10_1.mat`): HV = 0.1355849205602672.
  Bulunan çözüm (f1, f2) = (25.94, 1.611), makale Tablo 6 ile uyumlu (25.9, 1.6).
* Diğer örnekler için aşağıdaki tabloya bakın.

### Sonuçlar (N = 20, 2000 değerlendirme, seed 0'dan başlayarak)

HV, PlatEMO `HV.m` ile aynı biçimde hesaplanıyor (yalnızca orijinal zaman
pencerelerine göre uygun çözümler). "Repo" sütunu, yazarların
`Data/DSDE` klasöründeki 12 koşunun ortalaması.

| Örnek | Koşu | HV ort. (std) | Repo HV ort. (std) | Süre [s] | Baskın olmayan çözümler (f1, f2), 1. koşu |
|---|---|---|---|---|---|
| Ca1_23_15 | 4 | 0.1356 (0.0000) | 0.1358 (0.0002) | 21 | (25.94, 1.611) |
| Ca1_35_15 | 4 | 0.0727 (0.0001) | 0.0728 (0.0001) | 20 | (29.30, 1.565), (32.66, 1.450) |
| Ca1_64_15 | 4 | 0.1339 (0.0022) | 0.1374 (0.0015) | 18 | (25.94, 1.810), (29.30, 1.555) |
| Ca1_23_30 | 4 | 0.2044 (0.0137) | 0.2420 (0.0144) | 72 | (36.02, 2.722), (39.38, 2.491) |
| Ca1_35_30 | 4 | 0.1821 (0.0123) | 0.1850 (0.0153) | 68 | (39.38, 2.537) |
| Ca1_64_30 | 4 | 0.2092 (0.0013) | 0.2161 (0.0094) | 49 | (36.02, 2.831), (39.38, 2.606), (42.74, 2.498) |
| Ca1_35_50 | 1 | 0.1923 | 0.2055 (0.0105) | 95 | |

15 müşterili örnekler repoyla neredeyse aynı. 30 ve 50 müşteride HV biraz
düşük; en belirgin fark Ca1_23_30'da. Muhtemel nedenler: yukarıdaki farklar
(özellikle 3. madde: repo gevşetilmiş pencerelerle "uygun" sayılan çözümleri de
tutuyor) ve repodaki sonuçların hangi kod sürümü/θ ile üretildiğinin
bilinmemesi. 100 müşterili örnekler bu oturumda koşulmadı. Kod çözme süresine
göre tahmin: koşu başına yaklaşık 10-12 dk.
