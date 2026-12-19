# House Timeline

Integracja Home Assistant: jedna oś czasu dnia. Przed linią „teraz” to, co się wydarzyło,
za nią to, co jest zaplanowane.

**Stan:** szkielet. Integrację można dodać i usunąć, ale niczego jeszcze nie pokazuje.
Zakres i etapy opisuje [PLAN.md](PLAN.md).

Wymaga Home Assistanta 2026.10 lub nowszego.

## Testy

```bash
uv run ruff check .
uv run pytest -q
```
