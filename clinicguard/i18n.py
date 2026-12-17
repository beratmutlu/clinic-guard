"""UI strings in Turkish (G2). English text is the key, so the English UI needs no table and a missing
translation falls back to English. Clinic data, model findings and values sent to the agent stay as they are."""

import json
from pathlib import Path

# picker order as chosen by the product owner; names shown in their own language
LANGS = {"en": "English", "de": "Deutsch", "tr": "Türkçe", "ru": "Русский", "es": "Español", "zh": "中文"}
LOCALES_DIR = Path(__file__).resolve().parent / "locales"  # de/ru/es/zh tables, same English keys as TR
# after adding a string to TR, refresh the other tables with: python tools/translate_ui.py

TR = {
    # navigation and hero
    "How it works": "Nasıl çalışır",
    "What the colours mean": "Renkler ne anlama gelir",
    "Methodology": "Yöntem",
    "Independent pre-booking check": "Rezervasyon öncesi bağımsız kontrol",
    "Check another clinic or surgeon": "Başka bir klinik veya cerrahı kontrol edin",
    "Is this clinic safe? Know before you book surgery abroad.":
        "Bu klinik güvenli mi? Yurt dışında ameliyat ayırtmadan önce bilin.",
    "ClinicGuard checks a clinic or surgeon against government licence registries, international accreditation, "
    "malpractice news and patient complaints, then links every claim to the page it came from.":
        "ClinicGuard bir kliniği veya cerrahı devlet ruhsat kayıtları, uluslararası akreditasyon, malpraktis "
        "haberleri ve hasta şikâyetleriyle karşılaştırır; her iddiayı geldiği sayfaya bağlar.",
    # search form
    "Clinic or surgeon": "Klinik veya cerrah",
    "e.g. Acibadem Maslak Hospital, or Op. Dr. Jane Doe": "ör. Acıbadem Maslak Hastanesi veya Op. Dr. Ayşe Yılmaz",
    "City": "Şehir",
    "Country": "Ülke",
    "Procedure": "İşlem",
    "Run safety check": "Güvenlik kontrolünü başlat",
    "Government registry connected: the Ministry of Health health-tourism licence is checked first.":
        "Devlet kaydı bağlı: önce Sağlık Bakanlığı sağlık turizmi yetki belgesi kontrol edilir.",
    "No government registry connected for {country} yet: licences are checked through official websites and "
    "other public sources found in search.":
        "{country} için henüz bağlı bir devlet kaydı yok: ruhsat, resmî siteler ve aramada bulunan diğer açık "
        "kaynaklar üzerinden kontrol edilir.",
    "Try an example": "Bir örnek deneyin",
    "📄 See a sample report": "📄 Örnek raporu görün",
    "A real recorded check. No API key needed.": "Gerçek, kaydedilmiş bir kontrol. API anahtarı gerekmez.",
    "Enter a clinic or surgeon name first.": "Önce bir klinik veya cerrah adı girin.",
    "Operator settings": "Operatör ayarları",
    "Model": "Model",
    "Fresh check (ignore saved evidence)": "Taze kontrol (kayıtlı kanıtı yok say)",
    # progress
    "Saved evidence": "Kayıtlı kanıt",
    "Government registry": "Devlet kaydı",
    "Searching sources": "Kaynaklar taranıyor",
    "Reading primary sources": "Birincil kaynaklar okunuyor",
    "Checking every citation": "Her atıf kontrol ediliyor",
    "Scoring": "Puanlama",
    "{n} searches · {m} pages read": "{n} arama · {m} sayfa okundu",
    "reused": "yeniden kullanıldı",
    # report
    "← New check": "← Yeni kontrol",
    "Low risk": "Düşük risk",
    "Ask before booking": "Rezervasyondan önce sorun",
    "Serious concerns": "Ciddi endişeler",
    "Low risk on the checks we could run.": "Yapabildiğimiz kontrollerde düşük risk.",
    "Some key evidence is missing; ask the clinic before booking.":
        "Bazı önemli kanıtlar eksik; rezervasyondan önce kliniğe sorun.",
    "Serious concerns found; review the sources carefully.": "Ciddi endişeler bulundu; kaynakları dikkatle inceleyin.",
    "{n} verified": "{n} doğrulandı",
    "{n} sources read": "{n} kaynak okundu",
    "🏛 government registry": "🏛 devlet kaydı",
    "🏛 practice authorised": "🏛 muayenehane yetkili",
    "{n} reused": "{n} yeniden kullanıldı",
    "Sample report recorded {date} with {model}. Run your own check above for fresh results.":
        "{date} tarihinde {model} ile kaydedilmiş örnek rapor. Güncel sonuç için yukarıdan kendi kontrolünüzü "
        "başlatın.",
    "Report text comes from the sources and is shown in English.":
        "Rapor metni kaynaklardan gelir ve İngilizce gösterilir.",
    "Checks": "Kontroller",
    "Why this score": "Bu puan neden",
    "Questions for the clinic": "Kliniğe sorulacaklar",
    "Sources ({n})": "Kaynaklar ({n})",
    "Before you book": "Rezervasyondan önce",
    "Verified": "Doğrulandı",
    "No evidence found": "Kanıt bulunamadı",
    "Concern": "Endişe",
    "low": "düşük", "medium": "orta", "high": "yüksek",
    "Start at 100. Below 75 is yellow; below 45 or any high concern is red. The model reports evidence; this fixed "
    "rule, not the model, sets the colour.":
        "100'den başlanır. 75'in altı sarı; 45'in altı veya yüksek bir endişe kırmızıdır. Model kanıtı raporlar; "
        "rengi model değil bu sabit kural belirler.",
    "Credentials start at 100 and lose points for missing evidence and problems. With 50 or more Google reviews, a weak rating pulls the score down; a good one never raises it. Green needs 75 or more with licence and surgeon confirmed; below 45 or any high concern is red. The model reports evidence; this fixed rule, not the model, sets the colour.":
        "Kimlik kontrolleri 100 puandan başlar; eksik kanıt ve sorunlar puan düşürür. 50 veya daha fazla Google yorumu varsa zayıf bir puan ortalaması skoru aşağı çeker, iyi bir ortalama ise asla yükseltmez. Yeşil için 75 veya üzeri ve lisans ile cerrahın doğrulanmış olması gerekir; 45'in altı veya yüksek bir endişe kırmızıdır. Model kanıtı raporlar; rengi model değil bu sabit kural belirler.",
    "{r} stars from {n} reviews on Google Maps":
        "Google Haritalar'da {n} yorumdan {r} yıldız",
    "too few reviews to count":
        "sayılamayacak kadar az yorum",
    "Google reviews":
        "Google yorumları",
    "No points deducted: every core check was verified and no concern was found.":
        "Puan düşülmedi: temel kontrollerin hepsi doğrulandı ve endişe bulunmadı.",
    "Which surgeon will operate, and what is their specialist registration number?":
        "Ameliyatı hangi cerrah yapacak ve uzmanlık tescil numarası nedir?",
    "General checklist for any procedure abroad. Not medical advice.":
        "Yurt dışındaki her işlem için genel kontrol listesi. Tıbbi tavsiye değildir.",
    "Get the operating surgeon's full name in writing and check it here, not only the clinic.":
        "Ameliyatı yapacak cerrahın tam adını yazılı alın ve yalnızca kliniği değil onu da burada kontrol edin.",
    "Ask for a written, itemised quote: surgery, anaesthesia, stay, aftercare and revisions.":
        "Yazılı ve kalem kalem bir teklif isteyin: ameliyat, anestezi, konaklama, bakım ve revizyonlar.",
    "Ask who handles complications after you fly home, and what it costs.":
        "Eve döndükten sonra komplikasyonlarla kimin ilgileneceğini ve maliyetini sorun.",
    "Plan enough recovery days before flying; ask the clinic for their minimum.":
        "Uçmadan önce yeterli iyileşme günü planlayın; kliniğe önerdikleri en az süreyi sorun.",
    "Check that your travel or medical insurance covers complications abroad.":
        "Seyahat veya sağlık sigortanızın yurt dışındaki komplikasyonları kapsadığını kontrol edin.",
    "Keep copies of every message, consent form and invoice.":
        "Her mesajın, onam formunun ve faturanın kopyasını saklayın.",
    "Time": "Süre", "Cost": "Maliyet", "Tokens": "Token", "Cited & read": "Atıf ve okunma",
    "⬇ Report (Markdown)": "⬇ Rapor (Markdown)",
    "⬇ Report (HTML, printable)": "⬇ Rapor (HTML, yazdırılabilir)",
    "Investigation log": "Araştırma kaydı",
    "Practice authorisation": "Muayenehane yetkisi",
    "Surgeon credentials": "Cerrah yeterliliği",
    "Ministry licence": "Bakanlık ruhsatı",
    "International accreditation": "Uluslararası akreditasyon",
    "Malpractice & news": "Malpraktis ve haberler",
    "Patient reviews": "Hasta yorumları",
    "Price check": "Fiyat kontrolü",
    "Other": "Diğer",
    "🔗 Share this check: the link in your address bar opens it with the same clinic and procedure; while the "
    "evidence is fresh it loads instantly and free.":
        "🔗 Bu kontrolü paylaşın: adres çubuğundaki bağlantı aynı klinik ve işlemle açılır; kanıt güncelken "
        "anında ve ücretsiz yüklenir.",
    # errors
    "API keys are missing.": "API anahtarları eksik.",
    "Add them to `.env` (see `.env.example`), or open a sample report.":
        "`.env` dosyasına ekleyin (`.env.example`'a bakın) veya örnek raporu açın.",
    "The model provider is rate limiting us.": "Model sağlayıcısı istekleri sınırlıyor.",
    "Wait a minute and try again, or switch model.": "Bir dakika bekleyip tekrar deneyin.",
    "The API key was rejected.": "API anahtarı reddedildi.",
    "Check the key in `.env` for the selected model.": "Seçili model için `.env` dosyasındaki anahtarı kontrol edin.",
    "A network request timed out.": "Bir ağ isteği zaman aşımına uğradı.",
    "Check the connection and try again.": "Bağlantıyı kontrol edip tekrar deneyin.",
    "The investigation ran out of steps.": "Araştırma adım sınırına ulaştı.",
    "Try again, or add the city to narrow the search.": "Tekrar deneyin veya aramayı daraltmak için şehri ekleyin.",
    "The check could not finish.": "Kontrol tamamlanamadı.",
    "Try again. Details are below.": "Tekrar deneyin. Ayrıntılar aşağıda.",
    "Technical details": "Teknik ayrıntılar",
    "Meanwhile, open the sample report to see what a result looks like.":
        "Bu arada bir sonucun nasıl göründüğünü görmek için örnek raporu açın.",
    # advisor
    "Ask the advisor": "Danışmana sorun",
    "Clear": "Temizle",
    "Answers come only from this report and clinics already checked. No new research, not medical advice.":
        "Cevaplar yalnızca bu rapordan ve daha önce kontrol edilen kliniklerden gelir. Yeni araştırma yapılmaz, "
        "tıbbi tavsiye değildir.",
    "The advisor needs a model key ({missing} in `.env`). The report above is complete without it.":
        "Danışman için bir model anahtarı gerekir (`.env` içinde {missing}). Yukarıdaki rapor onsuz da tamdır.",
    "Ask a follow-up question": "Bir takip sorusu sorun",
    "Ask": "Sor",
    "Thinking…": "Düşünüyor…",
    "The advisor is unavailable right now ({err}).": "Danışman şu anda kullanılamıyor ({err}).",
    "What should I ask about the surgeon?": "Cerrah hakkında ne sormalıyım?",
    "Is there a safer option?": "Daha güvenli bir seçenek var mı?",
    # landing sections
    "<b>{n}</b><span>licensed facilities from the Turkish Ministry of Health{updated}</span>":
        "<b>{n}</b><span>Sağlık Bakanlığı'ndan yetkili tesis{updated}</span>",
    ", updated {date}": ", güncelleme {date}",
    "<b>🏛</b><span>Government licence registries checked first where available</span>":
        "<b>🏛</b><span>Mümkün olan yerde önce devlet ruhsat kayıtları kontrol edilir</span>",
    "<b>100%</b><span>of cited sources must be pages the agent actually read; others are removed</span>":
        "<b>%100</b><span>atıf yapılan kaynakların ajanın gerçekten okuduğu sayfalar olması zorunlu; diğerleri "
        "çıkarılır</span>",
    "<b>Fixed rules</b><span>set the colour, not the AI, so every score is explainable</span>":
        "<b>Sabit kurallar</b><span>rengi yapay zekâ değil kurallar belirler; her puan açıklanabilir</span>",
    "<b>Independent</b><span>No clinic commissions, no paid placements</span>":
        "<b>Bağımsız</b><span>Klinik komisyonu yok, ücretli öne çıkarma yok</span>",
    "Four steps, usually under three minutes. A clinic checked recently opens instantly.":
        "Dört adım, genellikle üç dakikadan kısa. Yakın zamanda kontrol edilen bir klinik anında açılır.",
    "1. Licence": "1. Ruhsat",
    "The government registry is checked first (Turkey today).": "Önce devlet kaydı kontrol edilir (şimdilik Türkiye).",
    "The government registry is checked first (Turkey and Poland today).":
        "Önce devlet kaydı kontrol edilir (şimdilik Türkiye ve Polonya).",
    "Government registry connected: Poland's Ministry of Health register of healthcare providers (RPWDL) is "
    "checked first.":
        "Devlet kaydı bağlı: önce Polonya Sağlık Bakanlığı'nın sağlık hizmeti sağlayıcıları kaydı (RPWDL) kontrol "
        "edilir.",
    "2. Research": "2. Araştırma",
    "Accreditation, surgeon credentials, malpractice news, complaints and price.":
        "Akreditasyon, cerrah yeterliliği, malpraktis haberleri, şikâyetler ve fiyat.",
    "3. Verify": "3. Doğrulama",
    "Every claim must cite a page that was really read. Unsupported claims are dropped.":
        "Her iddia gerçekten okunmuş bir sayfaya dayanmalı. Desteksiz iddialar çıkarılır.",
    "4. Score": "4. Puan",
    "Fixed rules turn the evidence into green, yellow or red.": "Sabit kurallar kanıtı yeşil, sarı veya kırmızıya çevirir.",
    "Missing evidence is not proof of wrongdoing; it is a question to ask the clinic.":
        "Eksik kanıt bir kusurun kanıtı değildir; kliniğe sorulacak bir sorudur.",
    "🟢 Low risk": "🟢 Düşük risk",
    "Licence and surgeon verified, no serious concerns found.": "Ruhsat ve cerrah doğrulandı, ciddi endişe yok.",
    "🟡 Ask before booking": "🟡 Rezervasyondan önce sorun",
    "Key evidence missing or minor concerns. Ask the clinic the suggested questions.":
        "Önemli kanıt eksik veya küçük endişeler var. Kliniğe önerilen soruları sorun.",
    "🔴 Serious concerns": "🔴 Ciddi endişeler",
    "A serious, sourced concern or too little evidence to trust. Review the sources.":
        "Kaynaklı ciddi bir endişe veya güvenmek için çok az kanıt. Kaynakları inceleyin.",
    "Recently checked": "Son kontrol edilenler",
    "Open instantly from saved evidence.": "Kayıtlı kanıttan anında açın.",
    "Compare two clinics you have checked": "Kontrol ettiğiniz iki kliniği karşılaştırın",
    "Clinic A": "Klinik A", "Clinic B": "Klinik B", "Compare": "Karşılaştır", "Check": "Kontrol",
    "Verdict": "Sonuç", "no saved evidence": "kayıtlı kanıt yok",
    "An AI agent plans the research and reads public sources; code rejects any citation it did not actually "
    "retrieve; a fixed scoring rule sets the colour. Findings are reused for 3 to 90 days depending on the check, "
    "then researched again. Accreditation bodies that block automated access (such as JCI) are checked through "
    "cited pages instead.":
        "Bir yapay zekâ ajanı araştırmayı planlar ve açık kaynakları okur; kod, gerçekten getirilmemiş her atıfı "
        "reddeder; rengi sabit bir puanlama kuralı belirler. Bulgular kontrole göre 3 ila 90 gün yeniden "
        "kullanılır, sonra tekrar araştırılır. Otomatik erişimi engelleyen akreditasyon kuruluşları (JCI gibi) "
        "atıf yapılan sayfalar üzerinden kontrol edilir.",
    "🛡️ ClinicGuard · independent, no clinic commissions": "🛡️ ClinicGuard · bağımsız, klinik komisyonu yok",
    "Summarises public sources. Not medical advice.": "Açık kaynakları özetler. Tıbbi tavsiye değildir.",
    # public deploy
    "Today's free checks are used up. Clinics checked recently still open instantly, and the sample report "
    "shows a full result. New checks reopen tomorrow.":
        "Bugünkü ücretsiz kontroller doldu. Yakın zamanda kontrol edilen klinikler yine anında açılır, örnek rapor "
        "da tam bir sonuç gösterir. Yeni kontroller yarın yeniden açılır.",
    "<b>🏛</b><span>Downloading the Turkish Ministry registry, ready in about a minute</span>":
        "<b>🏛</b><span>Sağlık Bakanlığı kaydı indiriliyor, yaklaşık bir dakikada hazır</span>",
    # countries and procedures (display only; the agent receives the English value)
    "Turkey": "Türkiye", "Hungary": "Macaristan", "Poland": "Polonya", "Czechia": "Çekya", "Croatia": "Hırvatistan",
    "Lithuania": "Litvanya", "Latvia": "Letonya", "Albania": "Arnavutluk", "Serbia": "Sırbistan",
    "Georgia": "Gürcistan", "Greece": "Yunanistan", "Spain": "İspanya", "Portugal": "Portekiz",
    "Germany": "Almanya", "United Kingdom": "Birleşik Krallık", "Mexico": "Meksika", "Colombia": "Kolombiya",
    "Costa Rica": "Kosta Rika", "Dominican Republic": "Dominik Cumhuriyeti", "Brazil": "Brezilya",
    "Argentina": "Arjantin", "Thailand": "Tayland", "South Korea": "Güney Kore", "Malaysia": "Malezya",
    "Singapore": "Singapur", "India": "Hindistan", "Iran": "İran", "United Arab Emirates": "Birleşik Arap Emirlikleri",
    "Jordan": "Ürdün", "Egypt": "Mısır", "Tunisia": "Tunus", "Morocco": "Fas",
    "Hair transplant": "Saç ekimi", "Rhinoplasty": "Burun estetiği", "Breast augmentation": "Göğüs büyütme",
    "Breast lift": "Göğüs dikleştirme", "Breast reduction": "Göğüs küçültme", "Liposuction": "Liposuction",
    "Tummy tuck": "Karın germe", "BBL": "BBL (Brezilya popo kaldırma)", "Mommy makeover": "Anne estetiği",
    "Facelift": "Yüz germe", "Eyelid surgery": "Göz kapağı estetiği", "Dental veneers": "Diş kaplama",
    "Dental implants": "Diş implantı", "Gastric sleeve": "Tüp mide",
    # search form: separate clinic and surgeon fields, city picks the country
    "Clinic": "Klinik",
    "Surgeon": "Cerrah",
    "e.g. Acibadem Maslak Hospital": "örn. Acıbadem Maslak Hastanesi",
    "e.g. Jane Doe": "örn. Ayşe Yılmaz",
    "Enter both. Many surgeons share a name, so the clinic tells us which one you mean.":
        "İkisini de girin. Aynı adı taşıyan çok sayıda cerrah olabilir; klinik, hangisini kastettiğinizi belirler.",
    "Press Enter: a known city selects its country.": "Enter'a basın: bilinen bir şehir ülkeyi kendiliğinden seçer.",
    "Enter both the clinic and the surgeon's name.": "Hem kliniği hem de cerrahın adını girin.",
    "Title": "Unvan",
    "⬇ Run log (cost, time, tokens)": "⬇ Çalıştırma kaydı (maliyet, süre, token)",
    "Pick the surgeon's title as the clinic writes it.": "Cerrahın unvanını kliniğin yazdığı gibi seçin.",
    "Dr.": "Dr.",
    "Prof. Dr.": "Prof. Dr.",
    "Assoc. Prof. Dr.": "Doç. Dr.",
    "Asst. Prof. Dr.": "Dr. Öğr. Üyesi",
    "Op. Dr. (surgeon, Turkey)": "Op. Dr.",
    "Uzm. Dr. (specialist, Turkey)": "Uzm. Dr.",
    "Dr. med. (Germany, Switzerland)": "Dr. med. (Almanya, İsviçre)",
    "Mr. (surgeon, UK and Ireland)": "Mr. (cerrah, İngiltere ve İrlanda)",
    "Ms. (surgeon, UK and Ireland)": "Ms. (cerrah, İngiltere ve İrlanda)",
    "Translating the report…": "Rapor çevriliyor…",
    "Translated automatically from the English report. Names and sources are unchanged.": "İngilizce rapordan otomatik olarak çevrildi. İsimler ve kaynaklar değiştirilmedi.",
    "Looking for the surgeon at this clinic…": "Cerrah bu klinikte aranıyor…",
    "We found {n} doctors with this name. Which one do you mean?": "Bu isimde {n} doktor bulduk. Hangisini kastediyorsunuz?",
    "Check this surgeon": "Bu cerrahı kontrol et",
    "None of these: check the name as I typed it": "Hiçbiri değil: yazdığım ismi kontrol et",
    "No match found": "Eşleşme bulunamadı",
    "We could not find {name} in the government registries or in public sources. Check the spelling of the "
    "clinic and the surgeon, and add the city.": "{name} devlet kayıtlarında ve kamuya açık kaynaklarda "
                                                 "bulunamadı. Klinik ve cerrah adının yazımını kontrol edin, şehri "
                                                 "de ekleyin.",
    "What was searched": "Nelere bakıldı",
    # access gate (auth.py)
    "🔒 New checks are invite-only during the beta. The sample report and clinics checked recently stay open to "
    "everyone.": "🔒 Beta sürecinde yeni kontroller davetle yapılabiliyor. Örnek rapor ve yakın zamanda kontrol edilen "
                 "klinikler herkese açık.",
    "Access password": "Erişim şifresi",
    "Sign in": "Giriş yap",
    "Sign out": "Çıkış yap",
    "Wrong password.": "Şifre yanlış.",
    "Too many wrong passwords. Wait a minute and try again.": "Çok fazla yanlış şifre girildi. Bir dakika bekleyip "
                                                             "tekrar deneyin.",
    "Sign in to run a new check. Clinics checked recently open without signing in, and the sample report shows a "
    "full result.": "Yeni kontrol başlatmak için giriş yapın. Yakın zamanda kontrol edilen klinikler girişsiz açılır, "
                    "örnek rapor da tam bir sonucu gösterir.",
    "🔒 Sign in above to ask the advisor. The report itself is open to everyone.": "🔒 Danışmana soru sormak için "
                                                                                   "yukarıdan giriş yapın. Rapor "
                                                                                   "herkese açık.",
}


def _load(code: str) -> dict:
    try:
        return json.loads((LOCALES_DIR / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


TABLES = {"tr": TR, **{code: _load(code) for code in LANGS if code not in ("en", "tr")}}


def translate(text: str, lang: str, **values) -> str:
    out = TABLES.get(lang, {}).get(text, text) if lang != "en" else text
    return out.format(**values) if values else out
