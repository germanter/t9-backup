# T9 Backup · 0.1.0

Python + PySide6 ile yazılmış, tek exe olarak çalışan yerel backup uygulaması. Motorları:
**PostgreSQL** (Supabase, Neon, herhangi bir sunucu) ve **S3-Compatible Storage** (R2, Sevalla,
Supabase Storage, AWS S3, B2, MinIO…).

## Çalıştırma / build

```bat
pip install -r requirements.txt
python main.py                 :: kaynaktan çalıştır
build.bat                      :: test + dist\T9.exe
```

## Proje düzeni

| Klasör | İçerik |
|---|---|
| `central/config.py` | **Tek merkez.** Versiyon `{major, minor, patch}`, feature anahtarları, tema kilidi, kök imzası, klasör adları, şema versiyonları, tool kaynak URL'leri |
| `core/` | Motordan bağımsız mantık: imzalı kök, path guard, şifreleme, vault, DPAPI credential'lar, item'lar, backup kayıtları, tool yöneticisi, runner, migration'lar. Qt import etmez |
| `features/<motor>/` | Her motor tek klasör: `feature.py`, `presets.json`, gerekiyorsa `tool.py` ve `exports.py`. Qt import etmez, formunu bildirimsel olarak tanımlar |
| `ui/theme/` | `tokens.py` (renk, boyut ve köşe değerlerinin tek kaynağı), token'lardan **üretilen** QSS, tema yöneticisi |
| `ui/components/` | Her bileşen tek dosya: `dropdown.py`, `button.py`, `input.py`, `dialog.py`, `list_row.py`… İkon + yazı yan yana duran her yer `icon_label.py` kullanır, aradaki boşluk tek token'dan gelir (`SPACE["gap"]`) |
| `ui/pages/` | Her sayfa tek dosya: `settings.py`, `item.py`, `tools.py`, `add_item.py`, `home.py`, `vault.py` |
| `ui/shell/` | Pencere ve geçmişli yönlendirme (geri/ileri, Alt+←/→, fare yan tuşları), title bar, sidebar, job takibi |
| `assets/` | `lucide_icons.py` (Lucide 1.96, 2537 ikon), fontlar, logo |
| `tests/` | Core, uçtan uca motor testleri ve ev kuralları (`test_style.py`) |

## Ev kuralları (`tests/test_style.py` ile zorunlu)
- `ui/pages` ve `ui/shell` içinde `setStyleSheet` veya ham renk kodu olamaz. Görünüm sadece bileşenlerden gelir.
- `core/` ve `features/` Qt import etmez.
- Versiyon numarası `central/` dışında yazılmaz.

## Yeni motor eklemek
1. `features/mysql/feature.py`: `Feature` sınıfını genişlet, `fields`, `presets`, `test_connection`, `backup` tanımla, `FEATURE = …` olarak dışa aç.
2. `central/config.py` → `FEATURES["mysql"] = {"enabled": True, "module": "features.mysql.feature"}`.
3. UI'a dokunmak gerekmez: form, ana sayfa kartı, sidebar grubu ve export menüsü otomatik oluşur.

Bir motoru kapatmak için `"enabled": False` yeter. Item'ları silinmez, gri görünür ve backup'ları raw olarak decrypt edilmeye devam eder.

## Veri kökü (`%LOCALAPPDATA%`)
```
T9_n/
├── LziOWEDN8283BDmxk0T9     boş imza dosyası: "burası T9'un"
├── sys/tools/pg/<ver>/       senin kurduğun pg_dump & co.
├── sys/tmp/
├── secr/vault.json           Argon2id salt + parametreler + doğrulayıcı (şifre yok)
├── secr/creds.json           DPAPI ile mühürlenmiş, alan başına rastgele salt
├── data/settings.json
├── data/items/<uuid>/item.json · logs.jsonl · backups/<tarih>_<id>/{manifest.json, *.t9enc}
└── logs/app.log
```
`T9`, `T9_1` … `T9_999` taranır. İmzası olan ilk klasör kullanılır. İmzasız ve dolu bir klasöre asla dokunulmaz.
Her silme işlemi `core/fs.py` üzerinden geçer: hedef imzalı kökün içinde değilse işlem reddedilir.

## Şifreleme
- Her backup dosyası kendi rastgele AES-256-GCM anahtarıyla (DEK) şifrelenir. DEK, master anahtarla sarılır (KEK = Argon2id).
- Dosya başlığı salt'ı ve KDF parametrelerini taşır. Yani şifre + dosya her makinede yeterli: PC ölse de backup açılır.
- Şifre değiştirmek sadece başlıkları yeniden sarar (journal ile güvenli). GB'larca veri yeniden şifrelenmez.
- Decrypt işlemi, uygulama açıkken bile her seferinde master şifreyi sorar.

## Private / Public item'lar
- Item oluşturulurken seçilir, sonradan değiştirilemez (`core/items.py` bunu reddeder).
- **Private** (varsayılan): backup master şifreyle şifrelenir (`*.t9enc`), açarken şifre sorulur.
- **Public**: backup şifrelenmeden saklanır, açarken şifre sorulmaz.

## Draft'lar
Yeni bir item formu açıldığı anda bir draft olur ve yazdıkça kaydedilir (`data/drafts/<motor>.json`,
şifre alanları `secr/creds.json` içinde DPAPI ile). Her motor için en fazla 1 draft vardır ve sidebar'da durur.
"New" yeni bir draft açar ve eskisinin yerine yazar; draft satırına tıklamak yarım kalanı geri getirir.
Item oluşturulunca draft silinir.

## Ask password on login
Varsayılan açık. Kapatılırsa master anahtar DPAPI ile bu Windows kullanıcısına ve PC'ye bağlı olarak
`secr/session.json` içinde saklanır ve T9 şifre sormadan açılır. Tekrar açılınca o dosya silinir.
Private bir backup'ı açmak (decrypt) her zaman şifre ister.

## pg_dump
Exe'nin içinde gelmez. Tools sayfasından kurulur, güncellenir, doğrulanır ve kaldırılır. Uzaktan kurulum,
EDB'nin resmi Windows zip'inin içinden HTTP Range ile **sadece** pg_dump/pg_restore/psql/pg_dumpall'ı
ve PE import tablosundan çıkarılan DLL bağımlılıklarını çeker (330 MB yerine ~5 MB).
Güncel minor sürüm postgresql.org'un `versions.json` dosyasından okunur. Yeni sürüm çıktığında "Update to x.y" butonu görünür.

## Testler
```
pytest -q            # yerel PostgreSQL varsa uçtan uca pg testi de çalışır
```
