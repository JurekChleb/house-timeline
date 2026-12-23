# House Timeline

Integracja Home Assistant: jedna oś czasu dnia. Przed linią „teraz” to, co się wydarzyło,
za nią to, co jest zaplanowane.

**Stan:**

- **Przeszłość:** uruchomienia automatyzacji i skryptów, ich przyczyny i urządzenia, które
  zmieniły stan, a osobno zmiany ręczne i zmiany bez znanej przyczyny.
- **Prognoza na 14 dni:** uruchomienia automatyzacji wyzwalanych godziną, wzorcem czasu
  i pozycją słońca. Uruchomienie zależne od warunku, którego nie da się przewidzieć (stan
  encji, szablon), jest oznaczone jako warunkowe, nigdy jako pewne.
- **Pominięte uruchomienia:** gdy wyzwalacz zadziałał, ale warunek nie był spełniony albo
  poprzednie uruchomienie jeszcze trwało, oś pokazuje to z powodem, najpóźniej po dwóch
  minutach. Powody zbierają się od instalacji integracji i tylko dla automatyzacji,
  które mają `id`.
- **Plan vs wykonanie:** prognoza dnia jest zapisywana o północy i porównywana z tym, co
  się wydarzyło. Zaplanowane uruchomienie bez żadnego śladu jest oznaczone osobno.
- **Widok „Urządzenia”:** kiedy urządzenie było włączone i kiedy będzie. Przedział bez
  zaplanowanego wyłączenia zostaje otwarty, a stan zależny od warunku jest oznaczony jako
  niepewny.
- **Konflikty:** dwie automatyzacje, które w krótkim odstępie nadają urządzeniu przeciwny
  stan, są oznaczone czerwoną kropką. Odstęp (domyślnie 10 minut) ustawisz w opcjach.
- **Kolory i legenda:** kolor znacznika oznacza status (wykonane, zaplanowane, warunkowe,
  pominięte, bez śladu, ręcznie, bez znanej przyczyny), a legenda nad osią objaśnia kolory
  użyte w wybranym dniu. Motyw jasny i ciemny mają osobne odcienie.
- **W przygotowaniu:** harmonogramy, kalendarze i timery. Zakres i etapy opisuje
  [PLAN.md](PLAN.md).

## Instalacja

1. W Home Assistancie 2026.11 lub nowszym otwórz **Ustawienia → Marketplace** (w 2026.10
   to samo robi HACS).
2. Menu z trzema kropkami → **Custom repositories**, wklej
   `https://github.com/JurekChleb/house-timeline`, wybierz typ **Integration** i dodaj.
3. Znajdź na liście „House Timeline” i pobierz. Jeśli integracji nie widać potem na liście
   „Dodaj integrację”, zrestartuj Home Assistanta i odśwież przeglądarkę.

## Użycie

1. Dodaj integrację: Ustawienia → Urządzenia i usługi → Dodaj integrację → House Timeline.
2. Odśwież stronę przeglądarki i dodaj do pulpitu kartę:

   ```yaml
   type: custom:house-timeline-card
   # opcjonalnie: karta otwiera się w widoku urządzeń
   view: devices
   ```

Karta działa na koncie bez uprawnień administratora. Listę obserwowanych domen zmienisz
w opcjach integracji. Historia sięga tak daleko, jak recorder Home Assistanta.

Prognoza jest też dostępna jako encja `calendar.house_timeline`, do użycia w natywnej
karcie kalendarza. Uruchomienia warunkowe mają tam tytuł zaczynający się od „Warunkowo:”,
a serie gęstsze niż co godzinę są pominięte.

Wymaga Home Assistanta 2026.10 lub nowszego.

## Testy

```bash
uv run ruff check .
uv run pytest -q
```
