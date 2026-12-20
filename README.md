# House Timeline

Integracja Home Assistant: jedna oś czasu dnia. Przed linią „teraz” to, co się wydarzyło,
za nią to, co jest zaplanowane.

**Stan:**

- **Przeszłość:** uruchomienia automatyzacji i skryptów, ich przyczyny i urządzenia, które
  zmieniły stan, a osobno zmiany ręczne i zmiany bez znanej przyczyny.
- **Prognoza na 14 dni:** uruchomienia automatyzacji wyzwalanych godziną, wzorcem czasu
  i pozycją słońca. Uruchomienie zależne od warunku, którego nie da się przewidzieć (stan
  encji, szablon), jest oznaczone jako warunkowe, nigdy jako pewne.
- **W przygotowaniu:** powody pominiętych uruchomień, porównanie planu z wykonaniem, widok
  per urządzenie, harmonogramy, kalendarze i timery. Zakres i etapy opisuje
  [PLAN.md](PLAN.md).

## Użycie

1. Dodaj integrację: Ustawienia → Urządzenia i usługi → Dodaj integrację → House Timeline.
2. Odśwież stronę przeglądarki i dodaj do pulpitu kartę:

   ```yaml
   type: custom:house-timeline-card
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
