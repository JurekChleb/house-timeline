# House Timeline – plan wdrożenia

Stan na 2026-12-20. Etap 0 wykonany. Etapy 1–4 napisane i sprawdzone na danych przykładowych, czekają na odbiór na danych właściciela.
Repozytorium jest publiczne od 2026-12-20: <https://github.com/JurekChleb/house-timeline>. CI (hassfest, walidacja HACS, testy) przechodzi.

**Skąd fakty.** Kod HA core czytany w wersji **2026.12.2** (linki niżej prowadzą do tego tagu). Zachowania oznaczone
„🧪” dodatkowo uruchomiono w izolowanym środowisku testowym na HA **2026.10.4**, bo to najnowsza wersja obsługiwana
przez `pytest-homeassistant-custom-component` (0.13.375). Scenariusze są w załączniku A.
Oznaczenia: **[F]** fakt ze źródłem, **[W]** wniosek, **[Z]** założenie niesprawdzone.

## 0. Najważniejsze wnioski

1. Architektura wyjściowa się broni: logika w backendzie, własne API, własna karta. Potrzebuje **pięciu korekt** (K1–K5).
2. **K1. Historii nie da się oprzeć na logbooku.** API logbooka jest dostępne dla nie-admina, ale wiersze zmian stanu nie
   zawierają własnego `context_id` ani `parent_id`. Publiczne API historii recordera gubi context całkowicie.
   Integracja musi czytać tabele recordera bezpośrednio (tylko odczyt, jeden moduł).
3. **K2. Pominięte uruchomienie nie wywołuje żadnego zdarzenia.** „Zapis w chwili zdarzenia” jest niemożliwy, trzeba cyklicznie
   czytać traces z pamięci. Wykryte pominięcie wysyłamy jako zdarzenie HA, a recorder sam je zapisze i sam usunie po retencji.
4. **K3. Łańcuch przez context jest niepełny.** `delay` i `wait_for_trigger` go nie zrywają, ale zrywają go timery i urządzenia
   odpowiadające po ponad 5 s. Takie powiązania pokazujemy jako „prawdopodobne”, osobno od pewnych.
5. **K4. API dla nie-admina musi filtrować treść.** HA celowo ukrywa dane wywołań akcji przed nie-adminem, bo mogą zawierać
   np. kody alarmu. Nasze API zwraca tylko pola z białej listy.
6. **K5. „Konflikt” to flaga, nie status**, a „plan vs wykonanie” wymaga codziennej migawki prognozy.

## 1. Weryfikacja założeń

| # | Założenie | Wynik | Źródło | Wpływ na projekt |
|---|---|---|---|---|
| 1a | Logbook przez websocket dostępny dla nie-admina | ✅ **[F]** 🧪 `logbook/get_events` i `logbook/event_stream` nie mają `require_admin`. Ma je tylko `logbook/get_action_calls`, z uzasadnieniem „action data can contain secrets like alarm codes”. | [websocket_api.py#L453-L464][lb-ws], [#L523-L536][lb-adm] | Dostęp potwierdzony, ale patrz 1c |
| 1b | Traces niedostępne dla nie-admina | ✅ **[F]** 🧪 Wszystkie komendy `trace/*`, `automation/config` i `script/config` wymagają admina (test: `unauthorized`). | [trace/websocket_api.py#L82-L91][tr-ws], [automation/\_\_init\_\_.py#L212-L213][au-ws] | Traces czyta backend, nie karta |
| 1c | Logbook/historia wystarczą do grupowania przez context | ❌ **[F]** 🧪 Wiersz zmiany stanu ma tylko `state`, `entity_id`, `when` i opis **jednego** poziomu przyczyny. Publiczne `recorder.history` zwraca stany z pustym contextem. Tabele `states`/`events` mają `context_id_bin`, `context_parent_id_bin`, `context_user_id_bin`. | [processor.py#L382-L391][lb-row], [recorder/models/state.py#L60][lazy], [db_schema.py#L448][dbs] | **K1** |
| 2a | Da się legalnie odczytać konfigurację automatyzacji | ⚠️ **[F]** 🧪 Nie ma udokumentowanego API dla integracji. Jest atrybut `raw_config` encji, dostępny przez `hass.data["automation"].get_entity(...)`. Dla blueprintów zawiera konfigurację **po** podstawieniu wartości. Skrypty analogicznie (`hass.data["script"]`). | [entity.py#L302][raw], [config.py#L227-L231][bp] | Jeden punkt styku, w jednym module |
| 2b | Stabilność między wersjami | ✅ **[F]** `raw_config` i klucz `"automation"` są obecne w każdej z 8 sprawdzonych wersji: 2024.1, 2025.1, 2026.1, 2026.6, 2026.8, 2026.9, 2026.11, 2026.12. Klasa encji zmieniła jednak plik (od 2026.11 `entity.py`), więc **nie importujemy klas, czytamy `hass.data`**. | porównanie tagów | Ryzyko średnie, opanowane |
| 2c | Format `raw_config` jest jednolity | ❌ **[F]** 🧪 To tekst od użytkownika: `trigger`/`triggers`, `platform`/`trigger`, `"07:00"` jako string. Całość (wyzwalacze, warunki, akcje) normalizuje `automation.config.async_validate_config_item`, czyli walidator edytora automatyzacji; skrypty mają odpowiednik w `script.config`. Walidator **zmienia nazwy kluczy w przekazanym słowniku**, więc dostaje kopię. Błąd zgłasza jako `vol.Invalid` (2026.10) albo `ValidationErrors`, podklasę `HomeAssistantError` (2026.12). | [automation/config.py#L395-L441][val-item], [script/config.py#L345][val-script] | Prognoza zawsze pracuje na konfiguracji znormalizowanej przez HA, bez własnego parsera wariantów |
| 3 | Purpose-specific triggers: format i przewidywalność | ✅ **[F]** Domyślne od 2026.7. Format: `trigger: <domena>.<nazwa>`, `target:`, `options:`. Wyzwalacze ma 52 integracji, z czego przewidywalne w czasie są tylko `sun.*`, `schedule.*`, `calendar.*` i część `timer.*` (pkt 3). `sun.*` są w 2026.7, nie ma ich w 2026.6. | [ogłoszenie 2026.7][rel7], [sun/trigger.py][sun-tr], [schedule/trigger.py#L37-L40][sch-tr] | Nieznany typ = „nieprzewidywalny”. Nowy wyzwalacz HA nigdy nie da fałszywej pewności |
| 4 | Co zwraca `schedule.get_schedule` | ✅ **[F]** 🧪 Tygodniowy wzorzec, nie daty: `{encja: {monday: [{from, to, data?}], …}}`, zawsze 7 kluczy. W Pythonie `from`/`to` to `datetime.time`, a koniec dnia to `23:59:59.999999`. Akcja nie wymaga admina. | [schedule/entity.py#L97-L99][sch-get], [services.py#L56-L61][sch-svc] | Publiczne API, używamy wprost. Daty rozwijamy sami |
| 5 | Atrybuty scheduler-component (**poza zakresem**, decyzja D2) | ⚠️ **[F]** Atrybuty: `weekdays`, `timeslots`, `entities`, `actions`, `current_slot`, `next_slot`, `next_trigger`, `tags`. `actions` ma **tylko pierwszą akcję każdego slotu**. Brakuje warunków i dat początku/końca. Pełne dane daje wewnętrzne `coordinator.async_get_schedules()`. | [switch.py#L382-L435][sc-attr], [\_\_init\_\_.py#L283-L292][sc-get] (v3.3.9) | Brak, źródło usunięte z zakresu |
| 5b | Scheduler a święta (**poza zakresem**, D2) | ⚠️ **[F]** Czujnik workday bierze pod uwagę tylko dla **dzisiejszej** daty. Dla kolejnych dni używa listy dni tygodnia. | [timer.py#L284-L320][sc-wd] | Święta w naszej prognozie i tak sprawdzamy przez `workday.check_date` dla każdej daty |
| 6a | Liczba traces | ✅ **[F]** 🧪 Domyślnie **5 na automatyzację** (`stored_traces`). Od 2026.8 osobny kubełek ma „wyzwalacz sprawdzony, nie zadziałał”. Automatyzacja bez `id` **nie ma żadnych traces**. | [trace/const.py#L19][tr-const], [trace/util.py#L81-L100][tr-util] | Przy braku `id` nie wykryjemy pominięć. Karta to pokaże |
| 6b | Retencja recordera | ✅ **[F]** `purge_keep_days` = **10 dni**, czyszczenie o 04:12. | [recorder/\_\_init\_\_.py#L131][rec], [dokumentacja][rec-doc] | Przeszłość sięga tyle, ile recorder |
| 7a | Context przy `delay` / `wait_for_trigger` | ✅ **[F]** 🧪 Cały przebieg automatyzacji ma jeden context, także po `delay` i `wait_for_trigger`. Automatyzacja wywołana zmianą stanu dostaje `parent_id` = context przyczyny. Skrypt dziedziczy context wywołującego. | [entity.py#L488-L489][ctx], [script.py#L1544-L1553][wait] | Grupowanie: równe `context_id`, potem `parent_id` w górę |
| 7b | `parent_id` wystarcza zawsze | ❌ **[F]** 🧪 `timer.finished` wychodzi z nowym, pustym contextem. **[F]** Encja zapomina context po 5 s, więc późniejsza zmiana stanu nie ma przyczyny. **[F]** Zdarzenie kończące `wait_for_trigger` nie jest zapisywane jako przyczyna. | [timer/entity.py#L316][timer], [helpers/entity.py#L88][five] | **K3** |
| 8 | Powód pominięcia da się zapisać w chwili zdarzenia | ❌ **[F]** 🧪 Przy niespełnionych warunkach i przy „already running” HA nie wysyła `automation_triggered` ani żadnego sygnału. Ślad jest tylko w traces (`failed_conditions`, `failed_single`, `failed_max_runs`). | [entity.py#L545-L551][skip], [script.py#L2170-L2184][single] | **K2** |

### Sprostowanie o Automations Overview Card

Stan repozytorium z 2026-11-01 ([aef2fa5][card]). Część zarzutów jest już nieaktualna:

| Twierdzenie | Stan |
|---|---|
| Prognoza tylko na jutro | ✅ nadal (wczoraj / dziś / jutro) |
| Tylko time / sun / time_pattern | ❌ nieaktualne: obsługuje też `schedule`, `timer.finished`, `sun.dusk`, próg wysokości słońca i warunki AND/OR/NOT |
| Tylko `automation.*`, wymaga admina, logika w karcie | ✅ nadal (jeden plik JS, 237 KB) |
| Brak widoku per urządzenie i konfliktów | ✅ README ich nie wymienia |

**[W]** Własna integracja nadal ma sens. Horyzont 7–14 dni można by dorobić w tamtej karcie, ale dostępu bez admina i pełnego
łańcucha przyczyn z poziomu przeglądarki uzyskać się nie da. Z ich README bierzemy pomysły na przypadki brzegowe, nie kod.

## 2. Architektura docelowa

### 2.1 Komponenty

Jedno repozytorium i jedna instalacja jako „custom repository”. Od HA 2026.11 robi się to w **Ustawienia → Marketplace**, bo HACS
jest tam wbudowany i osobnego HACS nie da się już zainstalować **[F]** ([hacs.xyz][hacs-mp]); do 2026.10 w HACS. Format repozytorium
(`hacs.json`, `custom_components/<domena>/`) jest ten sam. Kartę serwuje integracja, więc nie ma drugiego repozytorium.

```
custom_components/house_timeline/
  __init__.py      start, odczyt pominięć co 60 s, rejestracja karty
  config_flow.py   ustawienia w UI
  model.py         model zdarzenia na osi, wspólny dla historii i prognozy
  sources.py       JEDYNE miejsce czytania wnętrza HA: konfiguracje, traces
  forecast.py      silnik prognozy: czyste funkcje, bez hass
  history.py       zapytania do recordera i składanie łańcuchów
  snapshot.py      migawka prognozy dnia i porównanie planu z wykonaniem
  devices.py       widok per urządzenie: przedziały włączenia, konflikty (czyste funkcje)
  calendar.py      encja calendar.house_timeline
  websocket.py     jedna komenda API dla karty
  brand/, translations/ (pl, en), manifest.json
  www/house-timeline-card.js
```

Rozdział `sources.py` / `forecast.py` nie jest warstwą na zapas. `sources.py` tłumaczy konfigurację HA na własny, mały opis
(wzorzec zegara, chwila, zdarzenie słoneczne, drzewo warunków, cele akcji), a `forecast.py` liczy z niego wystąpienia.
Dzięki temu silnik testuje się bez uruchamiania HA, a po aktualizacji HA psuje się najwyżej jeden plik.

### 2.2 Przepływ danych

```
raw_config, schedule.get_schedule, kalendarze, timery, workday
      └─ sources.py ─ forecast.py (na żądanie) ───────────┬─ calendar.house_timeline
                 │                        │               │
       cele akcji │               migawka dnia (Store)    ├─ websocket house_timeline/day ─ karta
                 ▼                                        │
recorder (states, events) ─────────── history.py ─────────┘
traces (pamięć HA) ─ co 60 s ─ zdarzenie house_timeline_skipped ─ recorder
```

- **Prognoza** jest liczona na żądanie (karta, kalendarz, migawka), zawsze z bieżącej konfiguracji i bieżących wartości encji.
  Nie ma koordynatora ani cyklu odświeżania. Jedyny kosztowny krok to walidacja konfiguracji, więc jej wynik jest pamiętany
  razem z obiektem `raw_config`. HA tworzy nowy obiekt przy każdej zmianie automatyzacji lub skryptu 🧪, więc pamięć unieważnia się
  sama, także po przeładowaniu skryptów, które nie wysyła zdarzenia **[F]**. Pierwotny plan (przeliczanie po zdarzeniach i co 15 minut)
  odpadł jako bardziej złożony i mniej dokładny.
- **Historia** czyta recorder wyłącznie na żądanie, dla jednego dnia i encji z białej listy. Zapytania korzystają z indeksów
  (encja + czas, typ zdarzenia + czas). Początek przebiegu i jego przyczynę sprzed północy znajdujemy po `context_id`, bez poszerzania okna.
- **Pominięcia:** co 60 s odczyt traces z pamięci (bez dysku i bazy), dla automatyzacji i skryptów. Bierzemy przebiegi zakończone
  jako `failed_conditions`, `failed_single` i `failed_max_runs` 🧪, które zaczęły się od poprzedniego odczytu. Pominięcia tego samego
  źródła z tym samym powodem łączymy w jedno zdarzenie `house_timeline_skipped` z licznikiem. Gdy kubełek traces jest pełen nowych
  wpisów (domyślnie 5), starsze mogły z niego wypaść: licznik jest wtedy dolnym ograniczeniem i karta pisze „co najmniej”.
  Zdarzenie niesie tylko: encję, nazwę, powód, licznik, czas pierwszego i ostatniego pominięcia, opis i encję wyzwalacza oraz rodzaj
  i encje warunku, który zatrzymał uruchomienie. HA sprawdza warunki po kolei i kończy na pierwszym niespełnionym 🧪, więc to
  dokładnie ten warunek. Treści warunków, szablonów i zmiennych w zdarzeniu nie ma.
  Traces wczytane z dysku po restarcie pomijamy (pochodzą sprzed startu integracji), więc nic nie trafia na oś dwa razy.
  Pominięcia z ostatniej minuty przed zatrzymaniem HA przepadają. Kubełka „wyzwalacz sprawdzony, nie zadziałał” nie czytamy.
- **Migawka:** tuż po północy prognoza bieżącego dnia trafia do `helpers.storage.Store` i jest trzymana 14 dni. Bez niej porównanie
  „plan vs wykonanie” liczyłoby przeszłość z dzisiejszej konfiguracji i dawałoby fałszywe wyniki po każdej edycji.
  Gdy HA nie działał o północy albo integracja jest nowa, migawka powstaje po starcie i obejmuje dzień od tej chwili (pole `from`).
  Zapisanego dnia nie nadpisujemy. Plik znika razem z integracją.
- **Plan vs wykonanie:** przy odczycie dnia zdarzenia z migawki są dopasowywane do faktów z recordera (reguła w pkt 2.4.6).
- **Przedziały włączenia** liczymy tylko wtedy, gdy karta o nie poprosi (widok „Urządzenia”), bo wymagają osobnego zapytania do recordera.
  Fakty daje [`recorder.history.get_significant_states`][rec-hist], czyli ta sama funkcja, z której korzysta natywna historia HA, więc
  wynik jest z nią zgodny z konstrukcji. Plan wynika ze skutków zdarzeń prognozy (reguły w pkt 2.5.9).

### 2.3 Model zdarzenia na osi

| Pole | Typ | Opis |
|---|---|---|
| `id` | str | przeszłość: `context_id`, przyszłość: `źródło + indeks wyzwalacza + czas` |
| `start` | datetime (UTC) | strefę nakłada karta |
| `end` | datetime / brak | np. blok harmonogramu |
| `source` | str | encja źródłowa: automatyzacja, skrypt, schedule, timer, kalendarz |
| `name` | str | nazwa przyjazna |
| `status` | enum | `executed`, `skipped` (wyzwalacz zadziałał, uruchomienia nie było), `missed` (było w planie dnia, nie ma śladu), `planned`, `conditional` |
| `conflict` | lista `{id, entity_id}` | z którym zdarzeniem i o którą encję koliduje, pusta = brak |
| `cause` | obiekt | `kind`: `user` / `automation` / `time` / `sun` / `state` / `unknown`, oraz `entity_id`, `event_id` rodzica i `description` (opis wyzwalacza z HA) |
| `effects` | lista | `{entity_id, state, at, link}`, gdzie `link` = `certain` / `probable`. W historii `probable` to powiązanie z pkt 2.4.3, w prognozie skutek zależny od przebiegu akcji. W prognozie `state` i `at` bywają puste |
| `reason` | obiekt / brak | `{conditions: [{kind, entities}]}`: warunki, których nie da się ocenić. Przy `skipped` dochodzi `skip`: `conditions` (warunek niespełniony) albo `running` (poprzednie uruchomienie trwało, limit trybu), a `conditions` to warunek, który zatrzymał uruchomienie |
| `repeat` | obiekt / brak | `{count, every_s}` dla serii zwiniętej w jeden wpis. `count` jest puste dla serii gęstszej niż co minutę. `at_least` przy pominięciach: licznik jest dolnym ograniczeniem |

**Dlaczego konflikt nie jest statusem (K5):** konflikt może dotyczyć zdarzenia zaplanowanego i warunkowego. Jako status zasłoniłby
informację, czy zdarzenie jest pewne, a to najważniejsze kryterium odbioru.

### 2.4 Reguły historii

1. Grupa = wpisy o tym samym `context_id`. Głowa grupy to `automation_triggered`, `script_started` albo
   działanie użytkownika. Grupy łączy `parent_id`.
2. **Ręczne** = context lub jego przodek ma `user_id`, a po drodze nie ma automatyzacji. **Nieznane** = brak rodzica, użytkownika
   i automatyzacji (np. przycisk na urządzeniu, zmiana z Homey). Nie nazywamy tego ręcznym, bo tego nie wiemy.
3. **Powiązanie prawdopodobne:** zmiana encji bez przyczyny, będącej celem akcji danej automatyzacji, najwyżej 60 s po spodziewanej
   chwili tej akcji (uruchomienie plus stałe `delay` przed akcją). Stan musi się zgadzać: akcja włączająca nie tłumaczy wyłączenia.
   Akcji po `wait_*` nie łączymy, bo jej czasu nie znamy. Karta oznacza takie skutki słowem „prawdopodobnie”. Próg 60 s jest **[Z]**.
   Łączenie następuje przed zwijaniem serii, więc uruchomienie z prawdopodobnym skutkiem nie znika w serii.
   W historii zwijamy tylko serie co najmniej 3 uruchomień, które niczego nie zmieniły.
4. Filtr szumu: domeny `light, switch, cover, climate, fan, lock, media_player, vacuum, valve, humidifier, input_*, timer,
   alarm_control_panel, scene`, do zmiany w ustawieniach. Encje wykluczone z recordera nie pojawią się wcale.
5. **Pominięcia** czytamy ze zdarzeń `house_timeline_skipped` w recorderze. Trafiają na dzień, w którym nastąpiły, także gdy odczyt
   traces wypadł już po północy. Zwijamy je tak jak uruchomienia bez skutków: co najmniej 3 kolejne pominięcia jednego źródła
   z tym samym powodem i wyzwalaczem to jeden wpis z sumą liczników. Uruchomienie albo inny powód przerywa serię.
   Migający czujnik daje więc jeden wpis, a nie setki.
6. **Plan vs wykonanie:** zaplanowane wystąpienie z migawki jest wykonane, jeśli to samo źródło uruchomiło się najwyżej 60 s od
   zaplanowanej chwili, a pominięte, jeśli w tym oknie jest pominięcie. Jeden fakt tłumaczy jedno wystąpienie. Pominięcie
   z licznikiem „co najmniej” tłumaczy dowolnie wiele. Seria liczy tyle wystąpień, ile miało nastąpić do tej chwili, a seria gęstsza
   niż co minutę jedno. Wystąpienie bez żadnego śladu dostaje status `missed`. Ostatnich 2 minut nie rozliczamy, bo pominięcie
   trafia do recordera dopiero przy następnym odczycie traces. Próg 60 s jest **[Z]**, zgodny z kryterium odbioru etapu 2.

### 2.5 Reguły prognozy

1. Każde wystąpienie liczymy tymi samymi funkcjami co HA: [`dt_util.find_next_time_expression_time`][dt-next]
   i [`helpers.sun.get_observer_astral_event_next`][sun-next].
2. Kolejne wystąpienia szukamy, **przesuwając czas w UTC**. 🧪 Przesuwanie czasu lokalnego zapętla się przy jesiennej zmianie czasu.
3. Warunki oceniamy trójwartościowo: prawda / fałsz / nieznane, z regułami AND, OR, NOT. Prawda → `planned`, nieznane → `conditional`,
   fałsz → wystąpienie znika z prognozy. 🧪 Oceniamy milisekundę po czasie wyzwalacza, bo HA uruchamia akcję ułamek sekundy
   po nim: warunek „przed zachodem” przy wyzwalaczu „o zachodzie” jest już niespełniony.
4. Wyłączona automatyzacja nie trafia do prognozy.
5. Akcje: cele rozwija `helpers.target` (obszary, piętra, etykiety), ograniczone do domeny usługi i do obserwowanych domen. Stały `delay`
   przesuwa skutek. Po `wait_*` i po `delay` z szablonu czas skutku jest nieznany. Skutki w `choose`, `if` i `repeat` oraz wszystko
   po kroku-warunku albo po gałęzi ze `stop` jest niepewne. Akcji i celów z szablonu nie zgadujemy. Wywołania skryptów rozwijamy do 5 poziomów:
   wywołanie wprost czeka na koniec skryptu, `script.turn_on` nie czeka. Stan podajemy tylko dla `turn_on` / `turn_off` w domenach,
   w których oznaczają „on” / „off”.
6. Konflikt: dwa różne źródła nadają tej samej encji przeciwny stan (włączone / wyłączone) w ciągu 10 minut. Próg jest w opcjach
   integracji (1–120 min). Szukamy go wśród zdarzeń prognozy jednego dnia, także warunkowych. Faktów nie oznaczamy: para „czujnik
   ruchu włącza, brak ruchu wyłącza” jest zamierzona, a w historii dawałaby konflikt przy każdym użyciu. Para przez północ nie jest wykrywana.
7. Serię z odstępem krótszym niż godzina zwijamy do jednego wpisu z `repeat` na każdy ciągły odcinek, w którym warunki ją dopuszczają.
   Bez tego wzorzec co minutę dałby 20 160 wpisów na 14 dni. Serii gęstszej niż co minutę (ponad 1500 uruchomień na dobę) nie rozwijamy
   wcale: jest jednym wpisem bez liczby uruchomień, a każdy warunek czyni ją warunkową.
8. Horyzont: dziś i 14 pełnych dni. Wartości z encji (`input_datetime`, czujnik czasu) bierzemy z chwili liczenia.
9. **Przedziały włączenia w prognozie.** Stan encji jest trójwartościowy: włączona, wyłączona, niepewna. Start to stan encji w tej chwili,
   a stan na początku przyszłego dnia wynika z planu dni poprzednich. Pewna akcja włączenia lub wyłączenia ustawia stan. Akcja niepewna
   (zdarzenie warunkowe, skutek zależny od przebiegu, nieznany czas, seria) zmienia stan na niepewny, chyba że już zgadza się z jej celem.
   Akcja o nieznanym wyniku (np. `toggle`) daje stan niepewny. Stan włączony to przedział `planned`, niepewny to `conditional`.
   **Przedział, który nie kończy się w danym dniu, ma koniec pusty: końca nie zgadujemy.** Encja włączona teraz i nieobjęta planem
   jest pokazana jako włączona do końca dzisiejszego dnia, a w dniach przyszłych pokazujemy tylko encje, których dotyczy plan.
   „Włączone” mają tylko domeny, w których to pojęcie ma sens (światła, przełączniki, rolety, zamki, klimatyzacja, odtwarzacze, odkurzacze
   i podobne). Lista stanów spoczynku jest wzorowana na frontendzie HA **[Z]**.

### 2.6 API i bezpieczeństwo (K4)

- Jedna komenda `house_timeline/day {date, intervals}`. Zwraca zdarzenia dnia: przeszłość z recordera, a od „teraz” prognozę.
  Z `intervals: true` dodaje `devices`: przedziały włączenia per encja, `{start, end, status, start_event, end_event}`, gdzie dwa ostatnie
  pola wskazują zdarzenia osi, które przedział zaczęły i zakończyły. Pole `anytime` wymienia włączone automatyzacje z wyzwalaczem,
  którego nie da się przewidzieć. Nie wymaga admina. Pole `unavailable` wymienia część, której nie udało się policzyć (`history`, `forecast`),
  a druga działa dalej.
- Odpowiedź nigdy nie zawiera: danych akcji, treści szablonów, zmiennych, surowej konfiguracji, nazw użytkowników.
- Encje bez prawa odczytu dla danego użytkownika są usuwane z odpowiedzi, także z listy niepewnych warunków.
- Pole `plan` to podsumowanie „plan vs wykonanie” dla dni, które mają migawkę: `{since, planned, executed, skipped, missed}`.
  Liczy się z tego, co użytkownik ma prawo widzieć, bo same liczby też zdradzają, co działa w domu.
- W encji kalendarza zdarzenia warunkowe mają tytuł zaczynający się od „Warunkowo:” („Conditional:” poza językiem polskim),
  bo natywna karta nie zna naszych statusów. Kalendarz pokazuje samą nazwę automatyzacji, od „teraz” do końca horyzontu.
  Serie gęstsze niż co godzinę do niego nie trafiają. Własny kalendarz będzie wykluczony ze źródeł prognozy (etap 5).

### 2.7 Karta

- Jeden plik JS, zwykły `HTMLElement`, bez frameworka i bez kroku budowania. HA nie udostępnia Lit jako wspieranego API dla kart **[Z]**,
  a dołączanie własnej kopii dla jednej karty nie jest potrzebne.
- Rejestracja: `async_register_static_paths` i `frontend.add_extra_js_url`, czyli funkcja opisana w kodzie HA jako przeznaczona dla
  integracji **[F]**. Adres zawiera wersję, żeby iPad nie trzymał starego pliku.
- Układ pod iPada i iPhone'a: duża oś i czcionka, kolory tła, tekstu i przycisków z motywu HA (jasny/ciemny), przycisk „Instrukcja”, polski i angielski.
- Kolor znacznika oznacza status: wykonane (niebieski), zaplanowane (turkusowa ramka), warunkowe (fioletowa ramka przerywana),
  pominięte (żółty, przekreślony), bez śladu (czerwony, przekreślony), ręcznie (zielony), bez znanej przyczyny (szary). Nad osią jest
  legenda z kolorami, które występują w wybranym dniu. Te kolory są stałe, w wariancie jasnym i ciemnym (`hass.themes.darkMode`), a nie
  z motywu: motyw domyślny daje „ręcznie” i „pominięte” prawie ten sam pomarańczowy. Każda para znaczników o tym samym kształcie
  przechodzi progi rozróżnialności także przy daltonizmie; pary o różnym kształcie (np. niebieski pełny i fioletowa ramka przerywana)
  rozróżnia kształt, bo sześciu barw nie da się dobrać tak, żeby każda para przechodziła samym kolorem.
- Dla dnia dzisiejszego karta odświeża się co 60 s i po powrocie do widoku.
- Dwa widoki: „Automatyzacje” (wiersz na źródło) i „Urządzenia” (wiersz na encję, paski włączenia). Widok startowy ustawia
  opcja karty `view: devices`. Konflikt to czerwona kropka przy zdarzeniu i przy pasku urządzenia. Pod osią jest lista
  „Mogą zadziałać w każdej chwili”.

## 3. Macierz wyzwalaczy i warunków

### 3.1 Wyzwalacze

| Wyzwalacz | Klasa | Uwagi |
|---|---|---|
| `time` ze stałą godziną, także z `weekday` | przewidywalny | ✅ etap 2 |
| `time` z `input_datetime` | przewidywalny* | ✅ etap 2. *przy obecnej wartości. Z datą: jednorazowy |
| `time` z czujnikiem timestamp i `offset` | przewidywalny* | ✅ etap 2. Tylko najbliższe wystąpienie |
| `time` z szablonem | nieprzewidywalny | w MVP nie renderujemy szablonów |
| `time_pattern` | przewidywalny | ✅ etap 2. Zwijany do serii |
| `sun` (wschód/zachód, `offset`) oraz `sun.sunrise`, `sunset`, `dawn`, `dusk`, `solar_noon`, `solar_midnight` | przewidywalny | ✅ etap 2 |
| `sun.golden_hour_*`, `sun.blue_hour_*` | przewidywalny | ✅ etap 2. Są w 2026.9, nie ma ich w 2026.8 |
| `sun.elevation_crossed_threshold`, `sun.elevation_changed`, dzień/noc polarna | nieprzewidywalny | poza MVP, patrz rozszerzenia |
| `schedule.block_started`, `block_ended`, `state` na `schedule.*` | przewidywalny | `for` przesuwa czas, ale zdarzenie staje się warunkowe |
| `calendar` i `calendar.event_started/ended` z `offset` | przewidywalny* | *kalendarz może się zmienić, HA odczytuje go co 15 minut |
| `timer.finished`, `timer.remaining_time_reached` | warunkowy | tylko gdy timer działa, jedno wystąpienie |
| `state`, `numeric_state`, `template`, `event`, `mqtt`, `webhook`, `zone`, `device`, `tag`, `homeassistant` i pozostałe purpose-specific | nieprzewidywalny | bez miejsca na osi. Karta wymienia takie automatyzacje na liście „Mogą zadziałać w każdej chwili” |

### 3.2 Warunki

| Warunek | Ocena dla przyszłej chwili |
|---|---|
| `time` (od/do, `weekday`) ze stałymi godzinami | pewna ✅ etap 2 |
| `time` z encją | pewna przy obecnej wartości encji ✅ etap 2. Gdy encja nie podaje godziny: nieznana |
| `sun` i `sun.is_up`, `is_set`, `is_night` | pewna ✅ etap 2 |
| `schedule.is_on` / `is_off`, `state` na `schedule.*`, bez `for` | pewna, od etapu 5. Do tego czasu nieznana |
| `state` na czujniku workday | pewna, przez `workday.check_date`, od etapu 5. Do tego czasu nieznana |
| `state`, `numeric_state`, `template`, `zone`, `device`, `trigger`, cokolwiek z `for`, nieznane typy | nieznana → `conditional`, z listą warunków i ich encji. Podpowiedzi „teraz spełniony / niespełniony” nie będzie (pkt 8) |
| warunek wyłączony (`enabled: false`) | pomijany, jak w HA. Włączenie z szablonu: nieznana |
| `and` / `or` / `not` | logika trójwartościowa z powyższych |

### 3.3 Zmiana czasu w Europe/Warsaw

🧪 Zachowanie HA, które prognoza ma odtworzyć: w marcu 2027 wyzwalacz `02:30` **nie odpala się** 28.03, a w październiku **odpala się
dwa razy** 31.10 (najpierw +02:00, potem +01:00).

## 4. Etapy wdrożenia

Nakład to czas pracy Claude Code łącznie z testami. Podstawa: ok. 7 s pisania na 1000 tokenów plus przebiegi testów i poprawki.
Nie obejmuje Twoich przeglądów ani obserwacji na żywym HA, a to one wyznaczą kalendarz.

### Etap 0 – szkielet i zabezpieczenia (wykonany 2026-12-19)
- **Zależności:** Twoje „działaj”.
- **Kroki:** `git init`, `AGENTS.md`, `pyproject.toml` (uv, Python 3.14, ruff), manifest, config flow, CI (hassfest, HACS, testy).
  Przeniesienie scenariuszy z załącznika A jako testów „czy HA nadal tak działa”.
- **Odbiór:** integracja dodaje się i usuwa z UI na testowym HA, CI jest zielone.
- **Wynik:** dodanie i usunięcie sprawdzone na uruchomionym HA 2026.12.2, testy i hassfest przechodzą lokalnie. CI na GitHubie i walidacja
  HACS uruchomią się dopiero po pierwszym pushu.

### Etap 1 – MVP: przeszłość na osi (napisany 2026-12-19, odbiór na danych właściciela otwarty)
- **Zależności:** etap 0.
- **Kroki:** `history.py`, komenda `house_timeline/day`, karta z osią dnia, linią „teraz” i nawigacją po dniach.
- **Odbiór:** dla 3 wybranych dni każde uruchomienie automatyzacji z logbooka ma wpis z przyczyną i listą zmienionych encji.
  Porównanie robi test, nie oko. Widok działa na koncie bez admina. Czas odpowiedzi zmierzony na Twojej bazie i zapisany.
- **Wynik na danych przykładowych** (HA 2026.12.2, 4 automatyzacje, skrypt, timer, konto bez admina): 73 wpisy z poprawnymi przyczynami,
  odpowiedź API w 4 ms, karta sprawdzona na zrzutach w szerokości iPada i iPhone'a, w motywie jasnym i ciemnym. Test porównuje oś z logbookiem.
- **Zostało do odbioru:** to samo porównanie i pomiar czasu na Twoim HA. Pola `conflict`, `reason` i `link` z pkt 2.3 dojdą w etapach, które je wypełniają.
- **Ustawienia:** lista obserwowanych domen jest w opcjach integracji.

### Etap 2 – prognoza czasu i słońca (napisany 2026-12-20, odbiór 7-dniowy na żywym HA otwarty)
- **Zależności:** etap 0, karta z etapu 1.
- **Kroki:** `sources.py`, `forecast.py` dla `time`, `time_pattern`, `sun.*`, warunki z pkt 3.2, rozwijanie celów, powiązania prawdopodobne w historii (pkt 2.4), encja kalendarza, migawka dnia.
- **Odbiór:** po **7 dniach** pracy na żywym HA każde wystąpienie `time` i `sun` z migawki ma uruchomienie (±60 s) albo
  pominięcie ze znanym powodem. Żadne zdarzenie z nieznanym warunkiem nie ma statusu `planned`.
- **Wynik w testach:** 19 automatyzacji (godziny, dni tygodnia, wzorce, `input_datetime` z przesunięciem, wschód, zachód, południe, zmierzch,
  złota i niebieska godzina, warunki czasu i słońca, także przez północ) uruchomionych w HA 2026.10.4 z zegarem przesuwanym przez 7 dni,
  w trzech tygodniach: zmiana czasu 28.03.2027, czerwiec bez nocy astronomicznej, zmiana czasu 31.10.2027. Lista uruchomień pokrywa się
  z prognozą co do sekundy. Test wykrywa celowo zepsutą logikę (krok w czasie lokalnym, ocenę warunku dokładnie w chwili wyzwalacza).
- **Wynik na danych przykładowych** (HA 2026.12.2 uruchomiony lokalnie, 8 automatyzacji, skrypt, konto bez admina): dziś 38 wpisów
  (historia i prognoza na jednej osi), jutro 20, dzień +14 ma prognozę, dzień +15 już nie. Uruchomienia zależne od stanu encji są
  warunkowe i podają warunek. Wartości z danych akcji nie ma w odpowiedzi. Odpowiedź API w 7 ms. Kalendarz zwraca wpisy kontu bez admina,
  migawka dnia zapisała się po starcie. Karta sprawdzona na zrzutach: szerokość iPada i iPhone'a, motyw jasny i ciemny, widok jutra.
- **Odstępstwa od pierwotnego planu:** prognoza na żądanie zamiast koordynatora (pkt 2.2). Warunki `schedule.*` i workday przechodzą do etapu 5
  razem ze swoimi źródłami, a do tego czasu dają `conditional`. Podpowiedź „teraz spełniony / niespełniony” przechodzi do etapu 3 (tam odpadła, pkt 8),
  lista automatyzacji nieprzewidywalnych do etapu 4.
- **Zostało do odbioru:** 7 dni migawek na Twoim HA i porównanie ich z uruchomieniami. Porównanie zrobi etap 3 (plan vs wykonanie),
  więc odbiór obu etapów wypada razem.

### Etap 3 – pominięcia i plan vs wykonanie (napisany 2026-12-20, odbiór na danych właściciela otwarty)
- **Zależności:** etapy 1 i 2.
- **Kroki:** odczyt traces, zdarzenie `house_timeline_skipped`, dopasowanie migawki do faktów.
- **Odbiór:** wywołane testowo niespełnienie warunku i „already running” pojawiają się na osi z powodem w ciągu 2 minut
  i nadal tam są po restarcie HA.
- **Wynik w testach** (HA 2026.10.4): odczyt pominięć z prawdziwych traces (niespełniony warunek w grupie `or`, „already running”,
  7 pominięć przy 5 traces, automatyzacja bez `id`), droga przez zdarzenie i recorder do API na koncie bez admina, ukrywanie encji
  bez prawa odczytu, pominięcie tuż przed północą, zepsute zdarzenie o naszej nazwie, awaria odczytu traces, 9 przypadków dopasowania
  planu do faktów. Testy wykrywają celowo zepsutą logikę (okno czasu, warunki zagnieżdżone, próg 60 s, podwójne dopasowanie, filtr uprawnień).
- **Wynik na danych przykładowych** (HA 2026.12.2 uruchomiony lokalnie, 9 automatyzacji, konto bez admina): „already running”
  i niespełniony warunek były na osi 60 s po wywołaniu, razem z warunkiem, który zatrzymał uruchomienie. 15 pominięć automatyzacji
  wyzwalanej co 5 s zwinęło się w jeden wpis „co najmniej 15 razy”. Po dwóch restartach HA wpisy zostały. Plan z migawki: 4 zaplanowane,
  1 wykonane, 2 pominięte, 1 bez śladu (automatyzacja wyłączona po zapisaniu planu). Wartości z danych akcji nie ma w odpowiedzi,
  odpowiedź API w 7 ms. Karta sprawdzona na zrzutach: szerokość iPada i iPhone'a, motyw jasny i ciemny, instrukcja po angielsku.
- **Odstępstwa od pierwotnego planu:** podpowiedź „teraz spełniony / niespełniony” przy zdarzeniach warunkowych odpadła (pkt 8).
  Pominięć automatyzacji bez planu czasowego nie ukrywamy, bo po zwinięciu serii (pkt 2.4.5) nie zalewają osi.
- **Zostało do odbioru:** to samo na Twoim HA, razem z 7-dniowym odbiorem etapu 2.

Pominięcia zbierają się tylko od chwili wdrożenia, wstecz się ich nie odtworzy.

### Etap 4 – widok per urządzenie i konflikty (napisany 2026-12-20, odbiór na danych właściciela otwarty)
- **Zależności:** etapy 1 i 2.
- **Kroki:** przedziały włączenia z historii i prognozy, przełącznik widoku, flaga konfliktu, lista automatyzacji nieprzewidywalnych.
- **Odbiór:** przedziały z przeszłości zgadzają się z natywną historią dla 5 wybranych encji. Przedział planowany bez znanego końca
  jest otwarty, a nie zgadnięty. Dwie testowe automatyzacje o przeciwnym skutku dają konflikt.
- **Wynik w testach** (HA 2026.10.4): przedziały 5 encji (w tym zniknięcie urządzenia w trakcie włączenia) równe przedziałom policzonym
  z odpowiedzi natywnej historii `history/history_during_period`. Plan: przedział zamknięty przez inną automatyzację, otwarty, niepewny,
  przeniesienie stanu na następny dzień. Konflikt dwóch automatyzacji i jego brak po zmianie progu. Lista nieprzewidywalnych.
  Filtr uprawnień dla każdej z tych części. Testy wykrywają celowo zepsutą logikę (9 prób).
- **Wynik na danych przykładowych** (HA 2026.12.2 uruchomiony lokalnie, 7 automatyzacji, konto bez admina): przedziały włączenia
  5 encji zgodne z natywną historią co do milisekundy. Lampa włączona teraz ma plan „do 22:05”, bo wtedy wyłącza ją automatyzacja.
  Wentylator zależny od warunku ma przedział niepewny z otwartym końcem. Dwie automatyzacje o przeciwnym skutku w odstępie 5 minut
  są oznaczone jako konflikt, a po ustawieniu progu na 3 minuty w opcjach integracji już nie. Odpowiedź API z przedziałami w 3 ms.
  Karta sprawdzona na zrzutach: oba widoki, szerokość iPada i iPhone'a, motyw jasny i ciemny, instrukcja po angielsku.
- **Odstępstwa od pierwotnego planu:** przedziały są liczone na życzenie karty, a nie przy każdym odczycie dnia. Konflikty dotyczą
  tylko prognozy (pkt 2.5.6). Przy okazji usunięta usterka z etapu 1: opis wyzwalacza z nazwą encji, której użytkownik nie ma prawa
  czytać, nie trafia już do odpowiedzi.
- **Zostało do odbioru:** porównanie z natywną historią dla 5 encji na Twoim HA.

### Etap 5 – pozostałe źródła (ok. 15 min)
- **Zależności:** etap 2.
- **Kroki:** `schedule.*`, kalendarze, timery, workday dla przyszłych dat.
- **Odbiór:** dla każdego źródła 7 dni zgodności jak w etapie 2. Święto wypadające w dzień roboczy jest prognozowane poprawnie.

### Etap 6 – wydanie (ok. 5 min)
- **Zależności:** wszystkie poprzednie, Twoja zgoda na push (publiczne repozytorium zaakceptowane, D5).
- **Kroki:** README, „Instrukcja” w karcie, ikona, release na GitHubie.
- **Odbiór:** czysta instalacja przez Marketplace (do HA 2026.10: HACS) jako custom repository działa na drugim HA.

Etapy 1 i 2 można prowadzić równolegle w osobnych gałęziach, jeśli najpierw ustalimy model zdarzenia z pkt 2.3.

## 5. Strategia testów

1. **Jednostkowe, silnik prognozy:** czas zamrożony, strefa Europe/Warsaw, współrzędne stałe. Obowiązkowo: 28.03.2027 i 31.10.2027,
   przełom roku, 29.02.2028, bloki do 24:00, okna przez północ, `offset` zmieniający dzień, logika trójwartościowa.
2. **Test zgodności z HA:** te same wyzwalacze uruchamiamy w prawdziwym HA z przesuwanym zegarem na 7 dni i porównujemy listę
   uruchomień z prognozą. To główny dowód pierwszego kryterium odbioru, bo nie opiera się na naszym rozumieniu reguł.
   Jest w `tests/test_forecast_matches_ha.py`.
3. **Testy styku z HA:** context, `raw_config`, traces (także odczyt pominięć w `tests/test_skipped.py`), kolumny recordera, uprawnienia. Uruchamiane w CI na najstarszej i najnowszej
   obsługiwanej wersji. Po nowej wersji HA to one pierwsze pokażą, co się zepsuło.
4. **Bezpieczeństwo:** konto bez admina, automatyzacja z kodem alarmu w danych akcji, sprawdzenie, że kodu nie ma nigdzie w odpowiedzi.
5. **Instancja testowa HA:** Docker z kopią Twojej konfiguracji automatyzacji, bez dostępu do prawdziwych urządzeń.
6. **Karta:** ręcznie na iPadzie i iPhonie, motyw jasny i ciemny.

**Ograniczenie:** pakiet testowy jest dziś na HA 2026.10.4, a wydanie HA to 2026.12.2. Do czasu jego aktualizacji wersję 2026.12
sprawdzamy na instancji testowej, nie w CI. Testy potrzebują też pakietu `home-assistant-frontend` w wersji z manifestu frontendu tego HA;
przy podnoszeniu wersji pakietu testowego trzeba podnieść obie.

## 6. Ryzyka i punkty kruche

| Punkt styku | Kruchość | Co może się stać | Ograniczenie |
|---|---|---|---|
| Tabele recordera (`db_schema`) | **wysoka** | zmiana schematu psuje historię | jeden moduł, tylko odczyt, test w CI. Przy błędzie karta pokazuje „historia niedostępna”, a prognoza działa dalej |
| `hass.data["trace"]` i układ trace (`condition/N`, wynik warunku) | **wysoka** | struktura zmieniła się już w 2026.8 | obsługujemy tylko układ od 2026.8 (minimum to 2026.10). Kod traces w 2026.12.2 i 2026.10.4 jest taki sam **[F]**. Przy błędzie odczyt wyłącza się z jednym wpisem w logu, znikają tylko nowe pominięcia, reszta osi działa |
| `hass.data["automation"]`, `raw_config` i walidatory `async_validate_config_item` | średnia | zmiana nazwy zatrzymuje prognozę | `raw_config` niezmienne od co najmniej 2024.1, jeden moduł, test w CI. Przy błędzie karta pokazuje „prognoza niedostępna”, a historia działa dalej. Zgłoszenie w „Naprawach” HA: etap 6 |
| Nowe wyzwalacze w HA | niska | brak w prognozie | nieznany = nieprzewidywalny, nigdy fałszywa pewność |
| `add_extra_js_url` | niska | karta się nie ładuje | ręczne dodanie zasobu, opis w README |

Ryzyka funkcjonalne:
1. **Urządzenia przez inne systemy (np. Homey, chmury)** mogą raportować stan bez contextu **[Z]**. Część zmian będzie „prawdopodobna” albo
   „nieznana”. To ograniczenie HA. Skalę zmierzymy w etapie 1 na Twoich danych.
2. **Czujniki, które migają,** mogą zalać oś pominięciami. Stąd łączenie w jeden wpis z licznikiem przy odczycie traces i zwijanie
   kolejnych pominięć na osi (pkt 2.4.5). W recorderze zostaje najwyżej jedno małe zdarzenie na minutę dla takiej automatyzacji.
3. **Restart HA** przerywa działające `delay`, więc plan może się nie wykonać mimo poprawnej prognozy. Wystąpienia z czasu, gdy HA
   nie działał, porównanie pokaże jako „brak śladu uruchomienia”.
4. **Krótka retencja recordera** skraca przeszłość. Nie tworzymy własnej kopii bazy.

## 7. Decyzje i otwarte pytania

Decyzje z 2026-12-19:

| # | Temat | Decyzja |
|---|---|---|
| D1 | Wersja HA | Działa u Ciebie 2026.12. Minimum integracji: 2026.10, żeby testy w CI mogły się uruchamiać (pkt 5) |
| D2 | scheduler-component | Poza zakresem. To osobny dodatek z HACS, a nie wbudowane harmonogramy `schedule.*`, które **zostają** w zakresie |
| D3 | Recorder | Zostaje obecna baza i retencja. Przeszłość sięga tak daleko, jak recorder |
| D4 | Konto bez admina | Widzi nazwy i skutki wszystkich automatyzacji, bez danych akcji |
| D5 | Repozytorium | Publiczne na GitHubie. Push dopiero po osobnej zgodzie |

Otwarte, nie blokują etapu 0:

1. Czy wszystkie automatyzacje mają `id`? Te z UI mają. Bez `id` nie poznamy powodów pominięć.
2. Czy mogę dostać kopię konfiguracji automatyzacji do instancji testowej? Pliku `secrets.yaml` nie potrzebuję. Potrzebna od etapu 1.
   Bez niej testuję na własnych przykładach, a zgodność z Twoim domem sprawdzamy dopiero na żywym HA.

## 8. Poza zakresem – pomysły na później

- Próg wysokości słońca w prognozie (`sun.elevation_crossed_threshold`).
- Renderowanie szablonów w `time: at`.
- Własny wpis w natywnym widoku Aktywność dla pominiętych uruchomień.
- Podpowiedź „warunek teraz spełniony / niespełniony” przy zdarzeniach warunkowych. Wymagałaby budowania warunków funkcjami HA,
  a ten fragment HA został przebudowany między 2026.10 a 2026.12 (z pliku na pakiet [`helpers/condition/`][cond-pkg]) i nowe warunki
  encji przy każdym utworzeniu podpinają nasłuch stanów i pytają recorder **[F]**. Koszt i kruchość są za duże jak na podpowiedź.
  Dokładny powód widać po fakcie w pominięciu.
- Ustawienie ukrywające pominięcia wybranych automatyzacji, jeśli na Twoich danych okaże się ich za dużo.
- Konflikt przez północ i konflikt między tym, co już się wydarzyło, a tym, co jest zaplanowane.
- Stan po akcjach innych niż `turn_on` / `turn_off` (np. `cover.open_cover`, `toggle` przy znanym stanie) w przedziałach włączenia.
- Błędy wykonania z traces jako osobne oznaczenie na osi.
- Harmonogramy z scheduler-component, jeśli kiedyś się pojawią (ustalenia: pkt 1, wiersze 5 i 5b).
- Wykluczone zgodnie ze zleceniem: edycja harmonogramów z karty, Homey, powiadomienia, LLM.

## Załącznik A – scenariusze uruchomione na HA 2026.10.4

| Scenariusz | Wynik |
|---|---|
| Akcja, `delay` 10 s, akcja, `wait_for_trigger`, akcja | wszystkie trzy zmiany stanu mają `context_id` automatyzacji |
| Automatyzacja B wywołana zmianą stanu z A | `parent_id` B = `context_id` A, także po odczycie z bazy |
| Timer uruchomiony przez automatyzację, potem `timer.finished` | nowy context, `parent_id` puste: łańcuch zerwany |
| 7 wyzwoleń z niespełnionym warunkiem | 0 zdarzeń, 5 traces `failed_conditions` |
| Drugie wyzwolenie w trybie `single` | 0 nowych zdarzeń, trace `failed_single` |
| Automatyzacja bez `id` | brak traces |
| Konto tylko do odczytu | `logbook/get_events` działa, `trace/list` i `automation/config` → `unauthorized` |
| Własne zdarzenie wysłane na szynę HA | recorder zapisuje je z treścią i contextem |
| `recorder.history` | context pusty |
| `find_next_time_expression_time` dla 02:30 w dniach zmiany czasu | marzec: pominięte, październik: dwa razy. Krok w czasie lokalnym powtarza wynik bez końca, krok w UTC działa |
| `raw_config` ze starą składnią | zwraca składnię użytkownika, konfiguracja po walidacji jest ujednolicona |
| Przeładowanie zmienionej automatyzacji | encja dostaje nowy obiekt `raw_config` |
| Walidator na `raw_config` bez kopii | zmienia w nim `trigger` na `triggers` i `action` na `actions` |
| 19 automatyzacji `time` / `sun`, 7 dni, trzy tygodnie (dwa ze zmianą czasu) | uruchomienia zgodne z prognozą co do sekundy |
| Wyzwalacz „o zachodzie” z warunkiem „przed zachodem” | nie uruchamia się nigdy; z warunkiem „po zachodzie” zawsze |
| Trzy warunki, pierwszy spełniony, drugi (grupa `or`) nie | trace ma wynik `false` tylko w `condition/1`; trzeci warunek nie jest sprawdzany |
| Wyzwalacz stanu z niespełnionym warunkiem | trace podaje encję wyzwalacza w `trigger.entity_id` |
| 7 pominięć w jednej minucie | odczyt widzi 5 ostatnich traces, licznik oznaczony jako dolne ograniczenie |
| Stany 5 encji z `get_significant_states` i z `history/history_during_period` | te same chwile zmian; zniknięcie urządzenia jest osobnym stanem |

Od etapu 0 scenariusze pilnuje `tests/test_ha_contract.py`, dodatkowo także utraty contextu po 5 s.

Nie uruchomiono: zachowania scheduler-component i blueprintów. Te wiersze opierają się na lekturze kodu.

[lb-ws]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/logbook/websocket_api.py#L453-L464
[cond-pkg]: https://github.com/home-assistant/core/tree/2026.12.2/homeassistant/helpers/condition
[hacs-mp]: https://www.hacs.xyz/docs/marketplace/
[rec-hist]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/recorder/history/__init__.py
[lb-adm]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/logbook/websocket_api.py#L523-L536
[lb-row]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/logbook/processor.py#L382-L391
[lazy]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/recorder/models/state.py#L60
[dbs]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/recorder/db_schema.py#L448
[tr-ws]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/trace/websocket_api.py#L82-L91
[au-ws]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/__init__.py#L212-L213
[raw]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/entity.py#L302
[bp]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/config.py#L227-L231
[val-item]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/config.py#L395-L441
[val-script]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/script/config.py#L345
[sun-next]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/helpers/sun.py#L83
[dt-next]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/util/dt.py#L484
[rel7]: https://www.home-assistant.io/blog/2026/07/01/release-20267/
[sun-tr]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/sun/trigger.py#L610
[sch-tr]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/schedule/trigger.py#L37-L40
[sch-get]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/schedule/entity.py#L97-L99
[sch-svc]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/schedule/services.py#L56-L61
[sc-attr]: https://github.com/nielsfaber/scheduler-component/blob/ea14e79b21994bbf778690c789bbb35757b2ecd3/custom_components/scheduler/switch.py#L382-L435
[sc-get]: https://github.com/nielsfaber/scheduler-component/blob/ea14e79b21994bbf778690c789bbb35757b2ecd3/custom_components/scheduler/__init__.py#L283-L292
[sc-wd]: https://github.com/nielsfaber/scheduler-component/blob/ea14e79b21994bbf778690c789bbb35757b2ecd3/custom_components/scheduler/timer.py#L284-L320
[tr-const]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/trace/const.py#L19
[tr-util]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/trace/util.py#L81-L100
[rec]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/recorder/__init__.py#L131
[rec-doc]: https://www.home-assistant.io/integrations/recorder/
[ctx]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/entity.py#L488-L489
[wait]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/helpers/script.py#L1544-L1553
[timer]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/timer/entity.py#L316
[five]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/helpers/entity.py#L88
[skip]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/automation/entity.py#L545-L551
[single]: https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/helpers/script.py#L2170-L2184
[card]: https://github.com/Lunaticasylum67/Automations-overview-card/tree/aef2fa54ef027ba52a2e18fb9e8cf6ef002dd517
