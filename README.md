# House Timeline

Integracja Home Assistant: jedna oś czasu dnia. Przed linią „teraz” to, co się wydarzyło,
za nią to, co jest zaplanowane.

**Stan:** oś pokazuje przeszłość: uruchomienia automatyzacji i skryptów, ich przyczyny
i urządzenia, które zmieniły stan, a osobno zmiany ręczne i zmiany bez znanej przyczyny.
Prognoza jest w przygotowaniu. Zakres i etapy opisuje [PLAN.md](PLAN.md).

## Użycie

1. Dodaj integrację: Ustawienia → Urządzenia i usługi → Dodaj integrację → House Timeline.
2. Odśwież stronę przeglądarki i dodaj do pulpitu kartę:

   ```yaml
   type: custom:house-timeline-card
   ```

Karta działa na koncie bez uprawnień administratora. Listę obserwowanych domen zmienisz
w opcjach integracji. Historia sięga tak daleko, jak recorder Home Assistanta.

Wymaga Home Assistanta 2026.10 lub nowszego.

## Testy

```bash
uv run ruff check .
uv run pytest -q
```
