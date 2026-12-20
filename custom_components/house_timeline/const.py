"""Stałe integracji House Timeline."""

DOMAIN = "house_timeline"

CARD_URL = "/house_timeline/house-timeline-card.js"

# Tyle pełnych dni po dzisiejszym obejmuje prognoza na osi i w kalendarzu.
HORIZON_DAYS = 14
# Tyle dni trzymamy migawki prognozy do porównania planu z wykonaniem.
SNAPSHOT_DAYS = 14

CONF_DOMAINS = "domains"
# Domeny, których zmiany stanu trafiają na oś. Reszta to szum (czujniki, liczniki).
DEFAULT_DOMAINS = [
    "alarm_control_panel",
    "climate",
    "cover",
    "fan",
    "humidifier",
    "input_boolean",
    "input_button",
    "input_datetime",
    "input_number",
    "input_select",
    "input_text",
    "light",
    "lock",
    "media_player",
    "scene",
    "switch",
    "timer",
    "vacuum",
    "valve",
]
