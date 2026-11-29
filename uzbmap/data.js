// UZB Map — tekshirilgan qo'lda yig'ilgan ma'lumotlar.
// Joylar (oshxona, mehmonxona, bank, shifoxona...) ilova ichida OpenStreetMap'dan jonli olinadi.
// Bu yerda: shaharlar, taksi xizmatlari, tarixiy obidalar, favqulodda raqamlar.
// "src" — ma'lumot manbasi. "v:false" — mustaqil tasdiqlanmagan (foydalanuvchiga belgi bilan ko'rsatiladi).
window.UZ = {
  emergency: [
    { n: '112', k: 'em112' }, { n: '101', k: 'emFire' }, { n: '102', k: 'emPolice' },
    { n: '103', k: 'emAmb' }, { n: '104', k: 'emGas' }, { n: '1050', k: 'emRescue' },
    { n: '1173', k: 'emTourist' },
  ],
  emergencySrc: ['https://www.gov.uk/foreign-travel-advice/uzbekistan/getting-help', 'https://gov.uz/en/advice/75/document/1812'],

  // Butun O'zbekiston bo'ylab ishlaydigan taksi ilovalari
  taxiApps: [
    { name: 'Yandex Go', note: 'taxiYandex', url: 'https://go.yandex/en_uz/', android: 'com.yandex.taxi', ios: 'id472650686' },
    { name: 'MyTaxi', note: 'taxiTashkentMain', url: 'https://mytaxi.uz/' },
    { name: 'Uklon', note: 'taxiUklon', url: 'https://uklon.uz/' },
    { name: 'Maxim', note: 'taxiMaxim', url: 'https://taximaxim.com/uz/' },
    { name: 'Online Taxi', note: 'taxiShort', phone: '1189', url: 'https://onlinetaxi.uz/' },
  ],

  cities: [
    { id: 'tashkent', r: 'tashkent_c', hero: 'Tashkent', tag: ['Zamonaviy poytaxt', 'The modern capital'], uz: 'Toshkent', en: 'Tashkent', ru: 'Ташкент', c: [41.2995, 69.2401], z: 12, metro: true },
    { id: 'samarkand', r: 'samarkand', hero: 'Registan', tag: ['Sharq durdonasi', 'Pearl of the East'], uz: 'Samarqand', en: 'Samarkand', ru: 'Самарканд', c: [39.6542, 66.9597], z: 13 },
    { id: 'bukhara', r: 'bukhara', hero: 'Po-i-Kalyan', tag: ['Muqaddas Buxoro', 'Bukhara the Noble'], uz: 'Buxoro', en: 'Bukhara', ru: 'Бухара', c: [39.7747, 64.4286], z: 14 },
    { id: 'khiva', r: 'khorezm', hero: 'Itchan Kala', tag: ['Ochiq osmon ostidagi muzey', 'An open-air museum city'], uz: 'Xiva', en: 'Khiva', ru: 'Хива', c: [41.3780, 60.3600], z: 15 },
    { id: 'urgench', r: 'khorezm', uz: 'Urganch', en: 'Urgench', ru: 'Ургенч', c: [41.5500, 60.6333], z: 13 },
    { id: 'nukus', r: 'karakalpak', hero: 'Nukus Museum of Art', tag: ["Qoraqalpog'iston poytaxti", 'Capital of Karakalpakstan'], uz: 'Nukus', en: 'Nukus', ru: 'Нукус', c: [42.4619, 59.6003], z: 13 },
    { id: 'andijan', r: 'andijan', tag: ['Bobur vatani', 'Homeland of Babur'], uz: 'Andijon', en: 'Andijan', ru: 'Андижан', c: [40.7821, 72.3442], z: 13 },
    { id: 'namangan', r: 'namangan', tag: ['Gullar shahri', 'The city of flowers'], uz: 'Namangan', en: 'Namangan', ru: 'Наманган', c: [40.9983, 71.6726], z: 13 },
    { id: 'fergana', r: 'fergana', tag: ["Farg'ona vodiysi markazi", 'Heart of the Fergana Valley'], uz: "Farg'ona", en: 'Fergana', ru: 'Фергана', c: [40.3864, 71.7864], z: 13 },
    { id: 'kokand', r: 'fergana', hero: 'Palace of Khudayar Khan', tag: ['Xonlik poytaxti', 'Capital of the Khanate'], uz: "Qo'qon", en: 'Kokand', ru: 'Коканд', c: [40.5286, 70.9425], z: 13 },
    { id: 'margilan', r: 'fergana', tag: ['Ipak shahri', 'The city of silk'], uz: "Marg'ilon", en: 'Margilan', ru: 'Маргилан', c: [40.4711, 71.7246], z: 14 },
    { id: 'karshi', r: 'kashkadarya', uz: 'Qarshi', en: 'Karshi', ru: 'Карши', c: [38.8606, 65.7891], z: 13 },
    { id: 'shahrisabz', r: 'kashkadarya', hero: 'Ak-Saray Palace', tag: ['Amir Temur vatani', 'Birthplace of Amir Timur'], uz: 'Shahrisabz', en: 'Shahrisabz', ru: 'Шахрисабз', c: [39.0578, 66.8342], z: 14 },
    { id: 'termez', r: 'surkhandarya', tag: ['Buddaviylik va islom merosi', 'Buddhist and Islamic heritage'], uz: 'Termiz', en: 'Termez', ru: 'Термез', c: [37.2242, 67.2783], z: 13 },
    { id: 'jizzakh', r: 'jizzakh', uz: 'Jizzax', en: 'Jizzakh', ru: 'Джизак', c: [40.1158, 67.8422], z: 13 },
    { id: 'navoi', r: 'navoi', uz: 'Navoiy', en: 'Navoi', ru: 'Навои', c: [40.0844, 65.3792], z: 13 },
    { id: 'gulistan', r: 'syrdarya', uz: 'Guliston', en: 'Gulistan', ru: 'Гулистан', c: [40.4897, 68.7842], z: 13 },
    { id: 'nurafshon', r: 'tashkent_r', uz: 'Nurafshon', en: 'Nurafshon', ru: 'Нурафшан', c: [41.0410, 69.3577], z: 13 },
    { id: 'chirchiq', r: 'tashkent_r', uz: 'Chirchiq', en: 'Chirchiq', ru: 'Чирчик', c: [41.4689, 69.5822], z: 13 },
    { id: 'asaka', r: 'andijan', uz: 'Asaka', en: 'Asaka', ru: 'Асака', c: [40.6415, 72.2387], z: 14 },
    { id: 'uchquduk', r: 'navoi', uz: 'Uchquduq', en: 'Uchkuduk', ru: 'Учкудук', c: [42.1567, 63.5556], z: 14 },
  ],

  // Tarixiy obidalar (koordinatalar taxminiy: ~50–150 m aniqlikda). d = qisqa ma'lumot (uz / en)
  sites: [
    { city: 'tashkent', uz: 'Hazrati Imom majmuasi', en: 'Hazrati Imam Complex', c: [41.3378, 69.2405], y: 'XVI', d: ["Toshkentning diniy markazi; Usmon Mus'hafi saqlanadi.", 'Religious centre of Tashkent; houses the Uthman Quran.'] },
    { city: 'tashkent', uz: "Ko'kaldosh madrasasi", en: 'Kukeldash Madrasa', c: [41.3245, 69.2365], y: 'XVI', d: ['Chorsu yonidagi eng katta madrasalardan biri.', 'One of the largest madrasas, next to Chorsu bazaar.'] },
    { city: 'tashkent', uz: 'Chorsu bozori', en: 'Chorsu Bazaar', c: [41.3268, 69.2345], y: '', d: ["Ko'k gumbazli qadimiy bozor.", 'Historic bazaar under a blue dome.'] },
    { city: 'tashkent', uz: 'Amir Temur xiyoboni va muzeyi', en: 'Amir Timur Square & Museum', c: [41.3114, 69.2796], y: '', d: ['Shahar markazi; Temuriylar tarixi davlat muzeyi.', 'City centre; State Museum of Timurid History.'] },
    { city: 'tashkent', uz: "Minor masjidi", en: 'Minor Mosque', c: [41.3342, 69.2862], y: '2014', d: ["Bo'zsuv bo'yidagi oq marmar masjid.", 'White-marble mosque on the Bozsu canal.'] },
    { city: 'tashkent', uz: "O'zbekiston tarixi davlat muzeyi", en: 'State Museum of History of Uzbekistan', c: [41.3150, 69.2700], y: '', d: ["O'lka tarixiga oid eng boy kolleksiya.", 'The richest collection on the history of the region.'] },
    { city: 'samarkand', uz: 'Registon maydoni', en: 'Registan Square', c: [39.6547, 66.9758], y: 'XV–XVII', d: ["Ulug'bek, Sherdor va Tillakori madrasalari. UNESCO.", 'Ulugh Beg, Sher-Dor and Tilya-Kori madrasas. UNESCO.'] },
    { city: 'samarkand', uz: 'Go\'ri Amir maqbarasi', en: 'Gur-e-Amir Mausoleum', c: [39.6484, 66.9690], y: 'XV', d: ['Amir Temur va temuriylar maqbarasi.', 'Mausoleum of Amir Timur and his dynasty.'] },
    { city: 'samarkand', uz: 'Bibixonim masjidi', en: 'Bibi-Khanym Mosque', c: [39.6609, 66.9796], y: 'XV', d: ['Temur davrining eng ulkan masjidi.', 'The grandest mosque of the Timurid era.'] },
    { city: 'samarkand', uz: 'Shohi Zinda majmuasi', en: 'Shah-i-Zinda Necropolis', c: [39.6630, 66.9877], y: 'XI–XIX', d: ['Koshinlar bilan bezatilgan maqbaralar ko\'chasi.', 'An avenue of tiled mausoleums.'] },
    { city: 'samarkand', uz: "Ulug'bek rasadxonasi", en: 'Ulugh Beg Observatory', c: [39.6748, 67.0058], y: 'XV', d: ["Ulug'bekning mashhur astronomik rasadxonasi.", "Ulugh Beg's famous astronomical observatory."] },
    { city: 'samarkand', uz: 'Siyob bozori', en: 'Siyob Bazaar', c: [39.6627, 66.9813], y: '', d: ['Samarqandning asosiy dehqon bozori.', "Samarkand's main market."] },
    { city: 'samarkand', uz: 'Afrosiyob muzeyi', en: 'Afrasiyab Museum', c: [39.6695, 66.9935], y: 'VII', d: ['Qadimiy Samarqand xarobalari va devoriy rasmlar.', 'Ruins of ancient Samarkand and wall paintings.'] },
    { city: 'bukhara', uz: 'Ark qal\'asi', en: 'Ark Fortress', c: [39.7778, 64.4106], y: 'V–XX', d: ['Buxoro amirlarining qal\'asi.', 'Citadel of the Emirs of Bukhara.'] },
    { city: 'bukhara', uz: 'Poi Kalon (Minorai Kalon)', en: 'Po-i-Kalyan (Kalyan Minaret)', c: [39.7758, 64.4146], y: '1127', d: ['Buxoroning ramzi — 46 m minora, masjid va Mir Arab madrasasi.', 'Symbol of Bukhara — 46 m minaret, mosque and Mir-i-Arab madrasa.'] },
    { city: 'bukhara', uz: 'Labi Hovuz', en: 'Lyab-i Hauz', c: [39.7739, 64.4196], y: 'XVI–XVII', d: ["Hovuz atrofidagi madrasa va xonaqoh.", 'Pool ensemble with madrasa and khanaka.'] },
    { city: 'bukhara', uz: 'Somoniylar maqbarasi', en: 'Samanid Mausoleum', c: [39.7770, 64.4019], y: 'X', d: ["O'rta Osiyodagi eng qadimiy saqlangan maqbaralardan.", 'One of the oldest surviving mausoleums in Central Asia.'] },
    { city: 'bukhara', uz: 'Chor Minor', en: 'Chor Minor', c: [39.7766, 64.4232], y: '1807', d: ["To'rt minorali darvozaxona.", 'Gatehouse with four minarets.'] },
    { city: 'bukhara', uz: 'Sitorai Mohi Xosa', en: 'Sitorai Mokhi-Khosa Palace', c: [39.8094, 64.4369], y: 'XIX–XX', d: ['Oxirgi Buxoro amirining yozgi saroyi.', 'Summer palace of the last Emir.'] },
    { city: 'bukhara', uz: 'Bahouddin Naqshband majmuasi', en: 'Bahauddin Naqshband Complex', c: [39.8030, 64.5390], y: 'XVI', d: ['Naqshbandiya tariqati asoschisi ziyoratgohi.', 'Shrine of the founder of the Naqshbandi order.'] },
    { city: 'khiva', uz: 'Ichan Qal\'a', en: 'Itchan Kala', c: [41.3786, 60.3600], y: 'XVII–XIX', d: ["Devor bilan o'ralgan ichki shahar. UNESCO.", 'Walled inner city. UNESCO.'] },
    { city: 'khiva', uz: 'Kalta Minor', en: 'Kalta Minor', c: [41.3786, 60.3585], y: '1855', d: ['Tugallanmagan ko\'k koshinli minora.', 'Unfinished blue-tiled minaret.'] },
    { city: 'khiva', uz: 'Islom Xo\'ja minorasi', en: 'Islam Khoja Minaret', c: [41.3770, 60.3615], y: '1910', d: ['Xivaning eng baland minorasi.', 'The tallest minaret of Khiva.'] },
    { city: 'khiva', uz: 'Juma masjidi', en: 'Juma Mosque', c: [41.3786, 60.3611], y: 'X–XVIII', d: ["213 ta yog'och ustunli masjid.", 'Mosque with 213 carved wooden columns.'] },
    { city: 'khiva', uz: 'Pahlavon Mahmud maqbarasi', en: 'Pahlavon Mahmud Mausoleum', c: [41.3774, 60.3608], y: 'XIV–XIX', d: ['Xiva homiysi maqbarasi.', 'Mausoleum of the patron saint of Khiva.'] },
    { city: 'khiva', uz: "Ko'hna Ark", en: 'Kunya-Ark', c: [41.3788, 60.3580], y: 'XVII', d: ['Xiva xonlarining qal\'asi.', 'Fortress of the Khans of Khiva.'] },
    { city: 'shahrisabz', uz: "Oqsaroy", en: 'Ak-Saray Palace', c: [39.0614, 66.8303], y: 'XIV–XV', d: ['Amir Temur saroyi qoldiqlari. UNESCO.', "Remains of Timur's palace. UNESCO."] },
    { city: 'shahrisabz', uz: 'Dorut Tilovat majmuasi', en: 'Dorut Tilovat Complex', c: [39.0507, 66.8337], y: 'XIV–XV', d: ["Ko'k gumbaz masjidi va maqbaralar.", 'Kok-Gumbaz mosque and mausoleums.'] },
    { city: 'termez', uz: 'Al-Hakim at-Termiziy majmuasi', en: 'Al-Hakim at-Termizi Complex', c: [37.2683, 67.1636], y: 'IX–XV', d: ['Mutasavvif olim maqbarasi.', 'Mausoleum of the Sufi scholar.'] },
    { city: 'termez', uz: "Fayoztepa", en: 'Fayaz Tepa', c: [37.2580, 67.1760], y: 'I–III', d: ['Buddaviy monastir xarobalari.', 'Ruins of a Buddhist monastery.'] },
    { city: 'termez', uz: 'Sulton Saodat majmuasi', en: 'Sultan Saodat Ensemble', c: [37.2640, 67.2000], y: 'X–XVII', d: ['Termiz sayyidlari maqbaralari.', 'Mausoleums of the Termez sayyids.'] },
    { city: 'kokand', uz: "Xudoyorxon saroyi", en: 'Khudayar Khan Palace', c: [40.5408, 70.9417], y: '1871', d: ["Qo'qon xonining saroyi, muzey.", 'Palace of the Kokand Khan, now a museum.'] },
    { city: 'margilan', uz: "Yodgorlik ipak fabrikasi", en: 'Yodgorlik Silk Factory', c: [40.4646, 71.7257], y: '', d: ["Qo'lda atlas to'qish ko'rsatiladi.", 'Hand-woven ikat silk demonstrations.'] },
    { city: 'nukus', uz: 'Savitskiy muzeyi', en: 'Savitsky Museum', c: [42.4651, 59.6125], y: '1966', d: ['Rus avangard san\'atining dunyodagi ikkinchi kolleksiyasi.', 'World-class collection of Russian avant-garde art.'] },
    { city: 'andijan', uz: 'Bobur adabiy muzeyi', en: 'Babur Literary Museum', c: [40.7840, 72.3490], y: '', d: ["Zahiriddin Muhammad Boburga bag'ishlangan.", 'Dedicated to Zahiriddin Muhammad Babur.'] },
    { city: 'namangan', uz: "Mullo Qirg'iz madrasasi", en: 'Mullah Kyrgyz Madrasa', c: [40.9990, 71.6680], y: '1910', d: ['Namanganning mashhur madrasasi.', 'Famous madrasa of Namangan.'] },
    { city: 'karshi', uz: 'Odina masjidi', en: 'Odina Mosque', c: [38.8628, 65.7955], y: 'XVI', d: ['Qarshidagi qadimiy masjid.', 'Historic mosque of Karshi.'] },
    { city: 'navoi', uz: 'Rabati Malik karvonsaroyi', en: 'Rabat-i Malik Caravanserai', c: [40.1370, 65.1160], y: 'XI', d: ["Buyuk Ipak yo'lidagi karvonsaroy.", 'Silk Road caravanserai.'] },
  ],

  // 14 ta hudud (12 viloyat + Qoraqalpog'iston + Toshkent shahri). hero — fon rasmlari uchun Vikipediya (Wikimedia, erkin litsenziya) qidiruvlari
  regions: [
    { id: 'tashkent_c', uz: 'Toshkent shahri', en: 'Tashkent City', ru: 'город Ташкент', hero: ['Tashkent', 'Minor Mosque', 'Tashkent Tower', 'Amir Timur Square'] },
    { id: 'tashkent_r', uz: 'Toshkent viloyati', en: 'Tashkent Region', ru: 'Ташкентская область', hero: ['Chimgan', 'Charvak Reservoir', 'Chirchiq'] },
    { id: 'samarkand', uz: 'Samarqand viloyati', en: 'Samarkand Region', ru: 'Самаркандская область', hero: ['Registan', 'Shah-i-Zinda', 'Gur-e-Amir', 'Bibi-Khanym Mosque'] },
    { id: 'bukhara', uz: 'Buxoro viloyati', en: 'Bukhara Region', ru: 'Бухарская область', hero: ['Po-i-Kalyan', 'Lyab-i Hauz', 'Ark of Bukhara', 'Chor Minor'] },
    { id: 'khorezm', uz: 'Xorazm viloyati', en: 'Khorezm Region', ru: 'Хорезмская область', hero: ['Itchan Kala', 'Kalta Minor', 'Islam Khoja Minaret'] },
    { id: 'karakalpak', uz: "Qoraqalpog'iston Respublikasi", en: 'Republic of Karakalpakstan', ru: 'Республика Каракалпакстан', hero: ['Ayaz Kala', 'Mizdakhan', 'Nukus Museum of Art', 'Moynaq'] },
    { id: 'andijan', uz: 'Andijon viloyati', en: 'Andijan Region', ru: 'Андижанская область', hero: ['Andijan', 'Andijan Region'] },
    { id: 'namangan', uz: 'Namangan viloyati', en: 'Namangan Region', ru: 'Наманганская область', hero: ['Namangan', 'Namangan Region'] },
    { id: 'fergana', uz: "Farg'ona viloyati", en: 'Fergana Region', ru: 'Ферганская область', hero: ['Fergana Valley', 'Palace of Khudayar Khan', 'Rishton', 'Margilan'] },
    { id: 'kashkadarya', uz: 'Qashqadaryo viloyati', en: 'Kashkadarya Region', ru: 'Кашкадарьинская область', hero: ['Ak-Saray Palace', 'Shahrisabz', 'Karshi'] },
    { id: 'surkhandarya', uz: 'Surxondaryo viloyati', en: 'Surkhandarya Region', ru: 'Сурхандарьинская область', hero: ['Fayaz Tepa', 'Termez', 'Kara Tepe'] },
    { id: 'jizzakh', uz: 'Jizzax viloyati', en: 'Jizzakh Region', ru: 'Джизакская область', hero: ['Aydar Lake', 'Jizzakh', 'Zaamin National Park'] },
    { id: 'navoi', uz: 'Navoiy viloyati', en: 'Navoiy Region', ru: 'Навоийская область', hero: ['Rabati Malik', 'Navoiy', 'Sarmishsay'] },
    { id: 'syrdarya', uz: 'Sirdaryo viloyati', en: 'Syrdarya Region', ru: 'Сырдарьинская область', hero: ['Syr Darya', 'Gulistan, Uzbekistan'] },
  ],

  // Qisqa raqamli va mahalliy taksi xizmatlari (shahar / viloyat bo'yicha).
  // v:false — manba eski yoki faqat bitta ma'lumotnomada; qo'ng'iroqdan oldin tekshirish tavsiya qilinadi.
  taxi: {
    tashkent: [
      { name: 'Poytaxt taksi', phone: '1052', src: 'https://meros.uz/en/muhim-telefon-raqamlar' },
      { name: 'Prima Lux taksi', phone: '1053', src: 'https://meros.uz/en/muhim-telefon-raqamlar' },
      { name: '062 taksi', phone: '1062', src: 'https://meros.uz/en/muhim-telefon-raqamlar' },
      { name: 'Miraj taksi', phone: '1063', src: 'https://uzbekistan85.blogspot.com/2016/09/ekstrennie-nomera-telefona-tashkent.html', v: false },
      { name: 'Pioneer', phone: '+998712004004', src: 'https://stantours.uz/uzbekistan/taxi-services-in-uzbekistan', v: false },
      { name: 'Allo Taxi', phone: '+998711201010', src: 'https://stantours.uz/uzbekistan/taxi-services-in-uzbekistan', v: false },
    ],
    samarkand: [
      { name: 'Taxi OK', phone: '1222', alt: '+998782101111', src: 'https://taxiok.uz/en/kontakty' },
      { name: 'Taxi Grand', phone: '1053', alt: '+998662311414', src: 'https://www.goldenpages.uz/en/rubrics/?Id=3639', v: false },
      { name: 'TaxiOnline.uz', phone: null, url: 'https://play.google.com/store/apps/details?id=ru.taximaster.tmtaxicaller.id2598', src: 'https://play.google.com/store/apps/details?id=ru.taximaster.tmtaxicaller.id2598' },
      { name: 'Maroqand Taxi', phone: '+998955002828', src: 'https://www.gobytaxi.com/drivers/20137', v: false },
    ],
    bukhara: [
      { name: 'Yoko Taxi', phone: '1054', alt: '+998787701010', src: 'https://t.me/s/yokotaxi', note: 'Golden Pages: 1225' },
      { name: 'Eco Taxi (24/7)', phone: '+998999942888', src: 'https://www.goldenpages.uz/company/?Id=110176', v: false },
      { name: 'Prima Lux (Buxoro)', phone: '+998652375053', src: 'https://globalconnect.uz/uzbekistan/taxi-services', v: false },
    ],
    fergana: [
      { name: 'Taxi Real', phone: '1063', alt: '+998782298888', src: 'https://realtaxi.tvoe.taxi/' },
      { name: 'iTaxi', phone: '1303', src: 'https://www.sayohatqil.uz/transports', v: false },
    ],
    andijan: [
      { name: 'BizningTaxi', phone: '1177', src: 'https://play.google.com/store/apps/details?id=uz.royal.bizning.client' },
      { name: 'Biznes Taxi', phone: '1064', src: 'https://t.me/s/biznestaxi1064', v: false },
      { name: 'Online Taxi (Andijon)', phone: '+998902580058', src: 'https://www.estaxi.ru/taxi/57750', v: false },
    ],
    asaka: [{ name: 'Biznes Taxi (Asaka)', phone: '1061', src: 'https://t.me/s/biznestaxi1064', v: false }],
    namangan: [
      { name: 'Orient Taxi', phone: '1177', src: 'https://www.sayohatqil.uz/transports', v: false },
      { name: 'Namangan Taxi', phone: '1189', src: 'https://www.sayohatqil.uz/transports', v: false },
    ],
    urgench: [
      { name: 'Taxi 1062', phone: '1062', alt: '+998977920787', src: 'https://play.google.com/store/apps/details?id=uz.xm10624.client' },
      { name: 'Taxi 1083', phone: '1083', src: 'https://play.google.com/store/apps/details?id=uz.xm1083.client' },
      { name: 'Taxi 1066', phone: '1066', src: 'https://travelask.ru/questions/4596783_uz_vopros-a-v-urgenche-rabotaet-yandeks-taksi-ili-tolko-mestnoe', v: false },
    ],
    khiva: [{ name: 'Taxi 1062 (Xiva)', phone: '1062', src: 'https://play.google.com/store/apps/details?id=uz.xm10624.client', v: false }],
    uchquduk: [{ name: 'Taxi 1067', phone: '1067', src: 'https://play.google.com/store/apps/details?id=uz.ny1067.client' }],
  },

  // Shaharlararo qatnov: rasmiy chipta sotish joylari
  intercity: [
    { k: 'trains', ic: '🚆', name: 'eticket.railway.uz', url: 'https://eticket.railway.uz/' },
    { k: 'buses', ic: '🚌', name: 'avtoticket.uz', url: 'https://avtoticket.uz/' },
    { k: 'flights', ic: '✈️', name: 'uzairways.com', url: 'https://www.uzairways.com/' },
  ],
  // Aeroportlar (IATA kodlari)
  airports: { tashkent: 'TAS', samarkand: 'SKD', bukhara: 'BHK', urgench: 'UGC', khiva: 'UGC', nukus: 'NCU', andijan: 'AZN', namangan: 'NMA', fergana: 'FEG', margilan: 'FEG', karshi: 'KSQ', shahrisabz: 'KSQ', termez: 'TMJ', navoi: 'NVI' },

  // Jamoat transporti yo'l haqi (so'm). Toshkent: 2026-yil 1-oktyabrdan
  transitFare: {
    tashkent: { card: 2500, cash: 3000, transfer: 1500, src: 'https://zamin.uz/en/society/222794-bus-and-metro-fares-in-tashkent-to-change-drastically-starting-october-1.html' },
  },

  // Taksi narxi — TAXMINIY (ilovadagi aniq narxni tekshiring). so'm
  fare: { base: 6000, perKm: 1800, perMin: 250, min: 9000 },

  // Ilova orqa foni: har bir shahar uchun Wikimedia Commons fotolari (erkin litsenziya, muallif ko'rsatiladi).
  // f — qo'lda ko'rib tanlangan fayllar (2026-11 da mavjudligi va o'lchami tekshirilgan), c — qo'shimcha xilma-xillik uchun Commons kategoriyalari.
  // same — boshqa shaharning ro'yxatidan foydalanish. Ilova har bir faylni (≥1400 px) tekshiradi; hech biri topilmasa Vikipediya rasmlariga o'tadi.
  bg: {
    tashkent: { f: ["Minor masjidi 10.jpg", "Ташкентская телебашня вид на тень.JPG", "Tashkent Uzbekistan 2024.jpg", "Temuriylar tarixiy muzeyi binosi 05.jpg", "Temurids History 124.jpg", "20261015 172237 Музей Амира Темура.jpg"], c: ["Minor Mosque"] },
    samarkand: { f: ["Registan square 2014.JPG", "Bibi-Khanym Mosque, Samarkand.jpg", "Ulugh Beg Observatory 02.jpg", "Registan three madrasahs Samarkand.jpg", "Decorated walls of Registan Square in Samarkand, Uzbekistan - 18.jpg", "Registon majmuasi 12.jpg", "Shohi Zinda majmuasi 26.jpg", "Restoration works at Guri Amir 14.jpg", "Усыпальница Амира Темура 2.jpg"], c: ["Registan", "Gur-e Amir"] },
    bukhara: { f: ["View of Po-i-Kalyan.jpg", "Inner courtyard of Kalyan Mosque.jpg", "Kalon-Ensemble Buchara.jpg", "Poi Kalon Ensemble, Bukhara (4933989373).jpg", "Bukhara, uzbekistan, Sept 2002 (3571355648).jpg", "Buchara Uzbekistan (6133687879).jpg", "Chor Minor Madrasah 3.jpg", "Chor minor 4.jpg"], c: ["Po-i-Kalyan", "Chor Minor"] },
    khiva: { f: ["Early Morning Khiva (225686009).jpeg", "Jiva, Itchan Kala 17.jpg", "Khiva skyline.jpg", "Kalta minor 002.jpg", "Kalta Minor Khiva 2012.jpg", "KhivaWestGate.jpg", "Medrese Muhammad Amin Khan.jpg"], c: ["Kalta Minor", "Itchan Kala"] },
    urgench: { f: ["Shavat kanal.jpg", "New houses in Urgench near Shavat canal.jpg", "Statue of Muhammad ibn Musa al-Khwarizmi in Urgench.jpg", "Statue of Muhammad ibn Musa al-Khwarizmi in Urgench (2).jpg"], c: ["Urgench"] },
    nukus: { f: ["20230607 khiva035.jpg", "20230607 khiva066.jpg", "20230607 khiva075.jpg", "20230607 khiva080.jpg", "Ayaz Khala, yurt camp and Ayaz Kul lake, Khorezm (4933877117).jpg"], c: ["Nukus"] },
    andijan: { f: ["Eco Park in Andijan.jpg", "Bogʻishamoldagi charxfalak.jpg", "Bogʻishamol manzarasi (cropped).jpg"], c: ["Andijan"] },
    namangan: { f: ["Mulla Qirgʻiz madrasasi 02.jpg", "Mulla Qirgʻiz madrasasi 04.jpg", "Mulla Qirgʻiz madrasasi 27.jpg", "Mulla Qirgʻiz madrasasi 30.jpg"], c: ["Mullah Kyrgyz Madrasa"] },
    fergana: { same: 'kokand' },
    kokand: { f: ["Palace Entrance Khudayar Khan.jpg", "Khudayar Khan Palace 47.jpg", "Khudayar Khan Palace in Kokand 001.jpg", "Xudoyorxon arkasi.jpg", "Коканд, дворец Худаяр хана, парадный фасад (2).jpg", "Узбекистан, Коканд, дворец Худояр-хана (3).jpg"], c: ["Khudayar Khan Palace"] },
    margilan: { f: ["Margilan .jpg", "Ijodkorlar bog‘i.jpg"], c: ["Khudayar Khan Palace"] },
    karshi: { f: ["Adina mosque.jpg", "Adina mosque view from back.jpg", "Odina mosque, Karshi, Uzbekistan.jpg", "The dome of the Odina mosque 2.jpg"], c: ["Odina Mosque"] },
    shahrisabz: { f: ["Ak Sarai palace.JPG", "Oqsaroy qal’asi 3.jpg", "Oq Saroy (yodgorlik).jpg", "Oqsaroy image9.jpg", "Shakhrisabz(kuz).jpg"], c: ["Ak Sarai (Shahrisabz)"] },
    termez: { f: ["Fayoztepa majmuasi2.jpg", "Fayoztepa majmuasi 9.jpg", "Fayoztepa majmuasi 14.jpg"], c: ["Fayaz Tepe"] },
    jizzakh: { f: ["Aydar Lake.jpg", "Бухта - panoramio (39).jpg", "Все виды рельефа на Арнасайских озерах.jpg", "На берегу Айдаркуля.jpg", "Камышовые заросли.jpg"], c: ["Aydar Lake"] },
    navoi: { f: ["Malik sardoba 12-57.JPG", "Navoi Alisher Navoiy haykali.jpg", "Мавзолей Касым-шейха2.jpg"], c: ["Navoiy"] },
    gulistan: { f: ["Syr Darya.jpg"], c: [] },
    nurafshon: { same: 'chirchiq' },
    chirchiq: { f: ["Chorvoq Staumauer.JPG", "Chorvoq ko'li.jpg", "57 в Бостанлыкском районе Ташкентской области Узбекистана, расположен на берегу Чарвакского водохранилища.jpg", "Вид на Чарвак с горы Капырташ зимой.jpg", "Ugom-Chotkal state nature park bridge Tashkent.jpg", "Чарвакское водохранилище.jpg", "Чарвак,Узбекистан.jpg", "Chimgan 10.jpg"], c: ["Charvak Reservoir", "Chimgan"] },
    asaka: { same: 'andijan' },
    uchquduk: { f: ["Uchkuduk, Uzbekistan - panoramio (1).jpg", "Kyzylkum Desert in Uzbekistan.jpg", "Пески Кызылкума.jpg"], c: ["Uchkuduk"] },
  },
};
