/* House Timeline: oś dnia. Jeden plik, bez zależności i bez kroku budowania. */

const TEXT = {
  pl: {
    today: "dziś",
    yesterday: "wczoraj",
    tomorrow: "jutro",
    goToday: "Dziś",
    help: "Instrukcja",
    prev: "Poprzedni dzień",
    next: "Następny dzień",
    manual: "Ręcznie",
    unknown: "Bez znanej przyczyny",
    viewRuns: "Automatyzacje",
    viewDevices: "Urządzenia",
    loading: "Wczytuję…",
    empty: "Brak zdarzeń w tym dniu.",
    noDevices: "Żadne urządzenie nie było i nie będzie włączone w tym dniu.",
    on: "włączone",
    staysOn: "włączone teraz, zostaje włączone",
    plannedOn: "zaplanowane włączenie",
    maybeOn: "może być włączone",
    noEnd: "bez zaplanowanego wyłączenia w tym dniu",
    until: (time) => `do ${time}`,
    onBy: "włączenie",
    offBy: "wyłączenie",
    conflict: "konflikt",
    anytime: (count) => `Mogą zadziałać w każdej chwili (${count})`,
    anytimeNote: "Automatyzacje z wyzwalaczem, którego nie da się przewidzieć, np. zmianą stanu. Nie mają miejsca w prognozie.",
    failed: "Nie udało się wczytać osi czasu.",
    noHistory: "Historia jest niedostępna. Widać tylko prognozę.",
    noForecast: "Prognoza jest niedostępna. Widać tylko historię.",
    ran: "wykonane",
    planned: "zaplanowane",
    conditional: "warunkowe",
    skipped: "pominięte",
    missed: "zaplanowane, brak śladu uruchomienia",
    noRecord: "bez śladu",
    willBeOn: "będzie włączone",
    now: "teraz",
    dependsOn: "zależy od",
    dependedOn: "zależało od",
    skip: {
      conditions: "warunek niespełniony",
      running: "poprzednie uruchomienie jeszcze trwało",
    },
    plan: (p) =>
      `Plan do tej chwili: zaplanowane ${p.planned}, wykonane ${p.executed}, pominięte ${p.skipped}, bez śladu ${p.missed}`,
    planSince: (time) => `plan zapisany o ${time}`,
    probable: "prawdopodobnie",
    maybe: "zależnie od przebiegu",
    condition: (kind) => `warunek „${kind}”`,
    conditions: {
      state: "stan",
      numeric_state: "wartość",
      template: "szablon",
      time: "godzina",
      trigger: "wyzwalacz",
      zone: "strefa",
      device: "urządzenie",
      sun: "słońce",
      and: "grupa „wszystkie”",
      or: "grupa „którykolwiek”",
      not: "grupa „żaden”",
    },
    every: (span) => `co ${span}`,
    count: (count) => (count === 1 ? "1 raz" : `${count} razy`),
    atLeast: (text) => `co najmniej ${text}`,
    series: (count, until) => `${count}, do ${until}`,
    cause: "Przyczyna",
    earlier: "wcześniej",
    noEffects: "bez zmian w obserwowanych urządzeniach",
    times: (count, until) => `${count}, ostatnio o ${until}`,
    byAutomation: (name) => `automatyzacja „${name}”`,
    byScript: (name) => `skrypt „${name}”`,
    byState: (name) => `zmiana stanu: ${name}`,
    byTrigger: (text) => `wyzwalacz: ${text}`,
    kinds: {
      user: "działanie użytkownika",
      time: "zegar",
      sun: "pozycja słońca",
      unknown: "nieznana",
    },
    helpText: [
      "Każdy wiersz to jedna automatyzacja lub skrypt. Znaczniki na osi pokazują, kiedy się uruchamiały. Liczba obok nazwy to liczba uruchomień w tym dniu.",
      "Czerwona linia to „teraz”. Na lewo od niej jest to, co się wydarzyło, na prawo prognoza na podstawie godzin i pozycji słońca. Liczba z plusem to uruchomienia, które dopiero nastąpią.",
      "Kolor znacznika mówi, co się stało z uruchomieniem. Legenda nad osią objaśnia kolory, które występują w wybranym dniu.",
      "Znacznik w turkusowej ramce to uruchomienie zaplanowane. Fioletowa ramka przerywana to uruchomienie warunkowe: zależy od stanu, którego nie da się przewidzieć, więc może się nie wydarzyć.",
      "Przekreślony znacznik to uruchomienie, które się nie odbyło, a liczba z krzyżykiem mówi, ile ich było. Żółty znaczy „pominięte”: wyzwalacz zadziałał, ale warunek nie był spełniony albo poprzednie uruchomienie jeszcze trwało. Powody pominięć zbierają się od instalacji integracji i tylko dla automatyzacji, które mają id.",
      "Czerwony przekreślony znacznik znaczy „brak śladu uruchomienia”: było w planie zapisanym o północy, a Home Assistant nie zapisał ani uruchomienia, ani pominięcia. Zwykle Home Assistant wtedy nie działał, automatyzacja była wyłączona lub zmieniona w ciągu dnia albo nie ma id.",
      "Wiersz „Plan do tej chwili” porównuje plan z północy z tym, co się wydarzyło. Uruchomienie liczy się jako wykonanie planu, jeśli nastąpiło najwyżej minutę od zaplanowanej chwili.",
      "Automatyzacje wyzwalane zmianą stanu, a nie zegarem, nie mają prognozy. Pojawiają się na osi dopiero po uruchomieniu.",
      "Dotknij wiersza, aby zobaczyć godziny uruchomień, przyczynę każdego z nich i urządzenia, które zmieniły stan. „Prawdopodobnie” przy urządzeniu znaczy, że zmieniło stan tuż po akcji, która w nie celowała, ale Home Assistant nie zapisał związku.",
      "Dotknij podkreślonej przyczyny, aby przejść do zdarzenia, które ją wywołało.",
      "„Ręcznie” to zmiany wywołane przez użytkownika. „Bez znanej przyczyny” to zmiany, dla których Home Assistant nie zapisał źródła, na przykład przycisk na urządzeniu albo inny system.",
      "Prążkowany znacznik to seria zwinięta w jeden wpis: w przeszłości uruchomienia, które niczego nie zmieniły, w prognozie uruchomienia częstsze niż co godzinę.",
      "Widok „Urządzenia” pokazuje, kiedy urządzenie było włączone (pełny pasek) i kiedy będzie (pasek w ramce). Liczba obok nazwy to łączny czas włączenia. Pasek w przerywanej ramce to stan niepewny: zależy od warunku albo od akcji, której wyniku nie da się przewidzieć. Pasek, który rozmywa się w prawo, nie ma zaplanowanego wyłączenia w tym dniu.",
      "Czerwona kropka to konflikt: dwie automatyzacje nadają temu samemu urządzeniu przeciwny stan w krótkim odstępie. Odstęp ustawisz w opcjach integracji.",
      "Lista „Mogą zadziałać w każdej chwili” pod osią wymienia automatyzacje, których nie da się przewidzieć.",
      "Strzałki zmieniają dzień. Historia sięga tak daleko, jak rejestrator (recorder) Home Assistanta, a prognoza 14 dni naprzód.",
    ],
  },
  en: {
    today: "today",
    yesterday: "yesterday",
    tomorrow: "tomorrow",
    goToday: "Today",
    help: "Guide",
    prev: "Previous day",
    next: "Next day",
    manual: "Manual",
    unknown: "No known cause",
    viewRuns: "Automations",
    viewDevices: "Devices",
    loading: "Loading…",
    empty: "No events on this day.",
    noDevices: "No device was or will be on this day.",
    on: "on",
    staysOn: "on now, stays on",
    plannedOn: "planned to turn on",
    maybeOn: "may be on",
    noEnd: "no planned turn-off this day",
    until: (time) => `until ${time}`,
    onBy: "turned on by",
    offBy: "turned off by",
    conflict: "conflict",
    anytime: (count) => `Can fire at any time (${count})`,
    anytimeNote: "Automations with a trigger that cannot be predicted, for example a state change. They have no place in the forecast.",
    failed: "Could not load the timeline.",
    noHistory: "History is not available. Only the forecast is shown.",
    noForecast: "The forecast is not available. Only the history is shown.",
    ran: "ran",
    planned: "planned",
    conditional: "conditional",
    skipped: "skipped",
    missed: "planned, no run recorded",
    noRecord: "no record",
    willBeOn: "will be on",
    now: "now",
    dependsOn: "depends on",
    dependedOn: "depended on",
    skip: {
      conditions: "condition not met",
      running: "the previous run was still in progress",
    },
    plan: (p) =>
      `Plan so far: planned ${p.planned}, ran ${p.executed}, skipped ${p.skipped}, no record ${p.missed}`,
    planSince: (time) => `plan saved at ${time}`,
    probable: "probably",
    maybe: "depending on the run",
    condition: (kind) => `condition “${kind}”`,
    conditions: {
      state: "state",
      numeric_state: "value",
      template: "template",
      time: "time",
      trigger: "trigger",
      zone: "zone",
      device: "device",
      sun: "sun",
      and: "group “all of”",
      or: "group “any of”",
      not: "group “none of”",
    },
    every: (span) => `every ${span}`,
    count: (count) => (count === 1 ? "once" : `${count} times`),
    atLeast: (text) => `at least ${text}`,
    series: (count, until) => `${count}, until ${until}`,
    cause: "Cause",
    earlier: "earlier",
    noEffects: "no changes in tracked devices",
    times: (count, until) => `${count}, last at ${until}`,
    byAutomation: (name) => `automation “${name}”`,
    byScript: (name) => `script “${name}”`,
    byState: (name) => `state change: ${name}`,
    byTrigger: (text) => `trigger: ${text}`,
    kinds: {
      user: "user action",
      time: "clock",
      sun: "sun position",
      unknown: "unknown",
    },
    helpText: [
      "Each row is one automation or script. Marks on the axis show when it ran. The number next to the name is the number of runs that day.",
      "The red line is “now”. To its left is what happened, to its right the forecast based on clock times and the position of the sun. A number with a plus is the runs still to come.",
      "The colour of a mark says what happened to the run. The legend above the axis explains the colours that appear on the selected day.",
      "A mark in a teal frame is a planned run. A dashed violet frame is a conditional run: it depends on a state that cannot be predicted, so it may not happen.",
      "A crossed-out mark is a run that did not happen, and the number with a cross says how many there were. Yellow means “skipped”: the trigger fired, but a condition was not met or the previous run was still in progress. Skip reasons are collected from the moment the integration is installed, and only for automations that have an id.",
      "A red crossed-out mark means “no run recorded”: it was in the plan saved at midnight, but Home Assistant recorded neither a run nor a skip. Usually Home Assistant was not running, the automation was disabled or changed during the day, or it has no id.",
      "The “Plan so far” line compares the midnight plan with what happened. A run fulfils the plan if it started within a minute of the planned time.",
      "Automations triggered by a state change, not by the clock, have no forecast. They appear on the axis only after they run.",
      "Tap a row to see the run times, the cause of each run and the devices that changed state. “Probably” next to a device means it changed state right after an action aimed at it, but Home Assistant recorded no link.",
      "Tap an underlined cause to jump to the event that triggered it.",
      "“Manual” are changes made by a user. “No known cause” are changes for which Home Assistant recorded no source, for example a button on the device or another system.",
      "A striped mark is a series folded into one entry: in the past, runs that changed nothing; in the forecast, runs less than an hour apart.",
      "The “Devices” view shows when a device was on (solid bar) and when it will be (framed bar). The number next to the name is the total time on. A dashed frame is an uncertain state: it depends on a condition or on an action whose result cannot be predicted. A bar that fades to the right has no planned turn-off that day.",
      "A red dot is a conflict: two automations give the same device opposite states a short time apart. The gap is set in the integration options.",
      "The “Can fire at any time” list under the axis names the automations that cannot be predicted.",
      "The arrows change the day. History goes back as far as the Home Assistant recorder, the forecast 14 days ahead.",
    ],
  },
};

/* Tyle dni naprzód sięga prognoza; ta sama wartość co HORIZON_DAYS w const.py. */
const HORIZON_DAYS = 14;

const STYLE = `
  :host { display: block; }
  /* Kolory statusów są stałe, nie z motywu: zestaw sprawdzony na rozróżnialność osobno dla jasnego i ciemnego tła. */
  .wrap { container-type: inline-size; padding: 12px 16px 16px; font-size: 16px; color: var(--primary-text-color);
    --c-executed: #257de0; --c-planned: #00b894; --c-conditional: #6a4ce2; --c-skipped: #fbb315; --c-missed: #dc3c3d;
    --c-user: #008a17; --c-unknown: #666666; }
  .wrap.dark { --c-executed: #338ced; --c-planned: #00a888; --c-conditional: #9887ef; --c-user: #0aac23; --c-unknown: #9c9c9c; }
  button { font: inherit; color: inherit; background: none; border: 0; margin: 0; padding: 0; cursor: pointer; text-align: left; }
  button:disabled { opacity: 0.35; cursor: default; }
  .head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
  .head button { min-height: 44px; min-width: 44px; padding: 0 14px; border-radius: 22px; border: 1px solid var(--divider-color); text-align: center; }
  .head .arrow { padding: 0; font-size: 26px; line-height: 1; }
  .views { display: flex; margin-bottom: 12px; }
  .views button { min-height: 44px; padding: 0 16px; border: 1px solid var(--divider-color); text-align: center; }
  .views button:first-child { border-radius: 22px 0 0 22px; }
  .views button:last-child { border-radius: 0 22px 22px 0; border-left: 0; }
  .views button[aria-pressed="true"] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .date { flex: 1 1 12rem; font-size: 1.3em; font-weight: 500; }
  .date span { margin-left: 10px; font-size: 0.7em; font-weight: 400; color: var(--secondary-text-color); }
  .help { margin: 0 0 14px; padding: 12px 12px 12px 32px; border-radius: 12px; background: var(--secondary-background-color); line-height: 1.45; }
  .help li + li { margin-top: 6px; }
  .note { margin: 24px 0; text-align: center; color: var(--secondary-text-color); }
  .note small { display: block; margin-top: 4px; }
  .plan { margin: 0 0 12px; color: var(--secondary-text-color); }
  .warn { margin: 0 0 12px; padding: 8px 12px; border-radius: 8px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .axis, .row { display: grid; grid-template-columns: minmax(0, 30%) 6em minmax(0, 1fr); align-items: center; column-gap: 10px; width: 100%; }
  .scale { grid-column: 3; position: relative; height: 1.5em; font-size: 0.85em; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .scale span { position: absolute; transform: translateX(-50%); }
  .scale span:first-child { transform: none; }
  .lane { border-top: 1px solid var(--divider-color); }
  .row { min-height: 48px; padding: 6px 0; }
  .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 1.05em; }
  .count { text-align: right; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .track { position: relative; height: 28px; overflow: hidden; border-radius: 6px; background-color: var(--secondary-background-color);
    background-image: repeating-linear-gradient(to right, var(--divider-color) 0 1px, transparent 1px calc(300% / var(--hours))); }
  .mark { position: absolute; top: 5px; bottom: 5px; min-width: 5px; border-radius: 3px; background: var(--mark, var(--c-executed)); }
  .mark.rep { background: repeating-linear-gradient(135deg, var(--mark, var(--c-executed)) 0 3px, transparent 3px 6px); }
  .mark.planned, .mark.conditional { box-sizing: border-box; min-width: 9px; border: 2px solid var(--mark); }
  .mark.planned { --mark: var(--c-planned); background: color-mix(in srgb, var(--mark) 25%, transparent); }
  .mark.conditional { --mark: var(--c-conditional); border-style: dashed; background: none; }
  /* Żółty ma za mały kontrast na samą ramkę, dlatego to, co się nie odbyło, jest wypełnione. */
  .mark.skipped, .mark.missed { min-width: 11px;
    background: linear-gradient(to top right, transparent calc(50% - 1px), var(--ink) calc(50% - 1px) calc(50% + 1px), transparent calc(50% + 1px)), var(--mark); }
  .mark.skipped { --mark: var(--c-skipped); --ink: #0b0b0b; }
  .mark.missed { --mark: var(--c-missed); --ink: #fff; }
  .mark.rep.skipped, .mark.rep.missed { background: repeating-linear-gradient(135deg, var(--ink) 0 1px, transparent 1px 6px), var(--mark); }
  .mark.rep.planned, .mark.rep.conditional { background: repeating-linear-gradient(135deg, var(--mark) 0 1px, transparent 1px 6px); }
  .mark.open { border-right: 0; border-radius: 3px 0 0 3px; -webkit-mask-image: linear-gradient(to right, #000 55%, transparent); mask-image: linear-gradient(to right, #000 55%, transparent); }
  .mark.conflict::after, .clash { content: ""; position: absolute; top: 1px; width: 8px; height: 8px; border-radius: 50%; background: var(--error-color, #db4437); }
  .mark.conflict::after { top: -4px; right: -5px; }
  .clash { margin-left: -4px; }
  .alert { color: var(--error-color, #db4437); }
  .any { margin: 14px 0 0; color: var(--secondary-text-color); }
  .any button { min-height: 44px; }
  .any p { margin: 4px 0 0; line-height: 1.45; }
  .any b { font-weight: 500; color: var(--primary-text-color); }
  .user { --mark: var(--c-user); }
  .unknown { --mark: var(--c-unknown); }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0 0 10px; font-size: 0.85em; color: var(--secondary-text-color); text-transform: lowercase; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .legend .mark, .legend .clash { position: static; margin: 0; }
  .legend .mark { box-sizing: border-box; width: 14px; height: 14px; }
  .legend .tick { width: 2px; height: 14px; background: var(--error-color, #db4437); }
  .future { position: absolute; top: 0; bottom: 0; right: 0; background: var(--card-background-color); opacity: 0.6; }
  .now { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--error-color, #db4437); }
  .list { list-style: none; margin: 0; padding: 2px 0 12px; }
  .list li { display: grid; grid-template-columns: 4.2em minmax(0, 1fr); column-gap: 10px; padding: 6px 8px; border-radius: 8px; line-height: 1.4; }
  .list li.flash { background: var(--secondary-background-color); }
  .list time { font-variant-numeric: tabular-nums; font-weight: 500; }
  .list time small { display: block; font-weight: 400; color: var(--secondary-text-color); }
  .cause, .fx.none, .fx small { color: var(--secondary-text-color); }
  .cause b { font-weight: 500; color: var(--primary-text-color); }
  .list a { color: var(--primary-color); }
  @container (max-width: 560px) {
    .axis, .row { grid-template-columns: minmax(0, 1fr) 6em; }
    .scale, .track { grid-column: 1 / -1; }
    .scale .minor { display: none; }
  }
`;

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);

class HouseTimelineCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._open = new Set();
    this._help = false;
    this._view = "runs";
    this._any = false;
    this._onVisible = () => {
      if (!document.hidden) this._refresh();
    };
    this.shadowRoot.addEventListener("click", (event) => this._click(event));
  }

  setConfig(config) {
    this._view = config?.view === "devices" ? "devices" : "runs";
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  static getStubConfig() {
    return {};
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._date = this._today();
      this._load();
    }
  }

  connectedCallback() {
    this._timer = setInterval(() => this._refresh(), 60000);
    document.addEventListener("visibilitychange", this._onVisible);
    if (this._hass) this._refresh();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    document.removeEventListener("visibilitychange", this._onVisible);
  }

  /* Dzień bieżący odświeża się sam i po północy przechodzi na nowy. */
  _refresh() {
    if (!this._followsToday) return;
    this._date = this._today();
    this._load();
  }

  async _load() {
    const date = this._date;
    // Przedziały włączenia kosztują zapytanie do recordera: tylko w ich widoku.
    const intervals = this._view === "devices";
    this._followsToday = date === this._today();
    if (this._data?.date !== date || (intervals && !this._data.devices)) {
      this._data = null;
      this._error = null;
      this._render();
    }
    try {
      const data = await this._hass.callWS({
        type: "house_timeline/day",
        date,
        ...(intervals ? { intervals } : {}),
      });
      if (date !== this._date || intervals !== (this._view === "devices")) return;
      this._data = { ...data, date };
      this._error = null;
    } catch (err) {
      if (date !== this._date) return;
      this._error = err?.message || String(err);
    }
    this._render();
  }

  _click(event) {
    const el = event.target.closest(
      "[data-nav],[data-today],[data-help],[data-lane],[data-goto],[data-view],[data-any]"
    );
    if (!el || el.disabled) return;
    const data = el.dataset;
    if (data.nav) {
      this._date = this._shift(this._date, Number(data.nav));
      this._load();
    } else if ("today" in data) {
      this._date = this._today();
      this._load();
    } else if ("help" in data) {
      this._help = !this._help;
      this._render();
    } else if ("any" in data) {
      this._any = !this._any;
      this._render();
    } else if (data.view) {
      this._view = data.view;
      this._load();
    } else if (data.lane) {
      if (!this._open.delete(data.lane)) this._open.add(data.lane);
      this._render();
    } else if (data.goto) {
      event.preventDefault();
      const target = this._data.events.find((ev) => ev.id === data.goto);
      this._view = "runs";
      this._open.add(this._laneKey(target));
      this._flash = target.id;
      this._render();
      this.shadowRoot
        .getElementById(`ev-${target.id}`)
        ?.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }

  _lang() {
    return this._hass.locale?.language || this._hass.language || "en";
  }

  _t() {
    return TEXT[this._lang().startsWith("pl") ? "pl" : "en"];
  }

  /* Dzień liczymy w strefie czasowej Home Assistanta, nie przeglądarki. */
  _today() {
    return new Intl.DateTimeFormat("sv-SE", {
      timeZone: this._hass.config.time_zone,
    }).format(new Date());
  }

  _shift(date, days) {
    const moved = new Date(`${date}T12:00:00Z`);
    moved.setUTCDate(moved.getUTCDate() + days);
    return moved.toISOString().slice(0, 10);
  }

  _time(value) {
    return new Intl.DateTimeFormat(this._lang(), {
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
      timeZone: this._hass.config.time_zone,
    }).format(new Date(value));
  }

  _name(entityId) {
    return this._hass.states[entityId]?.attributes.friendly_name || entityId;
  }

  /* "co 15 min", "co 2 h": odstęp serii w najkrótszym zapisie. */
  _span(seconds) {
    if (seconds % 3600 === 0) return `${seconds / 3600} h`;
    if (seconds % 60 === 0) return `${seconds / 60} min`;
    return `${seconds} s`;
  }

  _state(effect) {
    const stateObj = this._hass.states[effect.entity_id];
    return stateObj && this._hass.formatEntityState
      ? this._hass.formatEntityState(stateObj, effect.state)
      : effect.state;
  }

  _laneKey(ev) {
    return ev.source || (ev.cause.kind === "user" ? "@user" : "@unknown");
  }

  _render() {
    const signature = JSON.stringify([
      this._date,
      this._data,
      this._error,
      [...this._open],
      this._help,
      this._view,
      this._any,
      this._flash,
      this._lang(),
      this._hass.themes?.darkMode,
    ]);
    if (signature !== this._signature) {
      this._signature = signature;
      this.shadowRoot.innerHTML = `<style>${STYLE}</style>${this._html()}`;
    }
    this._placeNow();
  }

  _placeNow() {
    if (!this._data) return;
    const start = Date.parse(this._data.start);
    const end = Date.parse(this._data.end);
    const now = Date.now();
    const at = Math.min(100, Math.max(0, ((now - start) / (end - start)) * 100));
    for (const el of this.shadowRoot.querySelectorAll(".future")) {
      el.style.left = `${at}%`;
    }
    for (const el of this.shadowRoot.querySelectorAll(".now")) {
      el.style.left = `${at}%`;
      el.hidden = now < start || now >= end;
    }
  }

  _html() {
    const t = this._t();
    const date = this._date;
    const today = this._today();
    const label = new Intl.DateTimeFormat(this._lang(), {
      weekday: "long",
      day: "numeric",
      month: "long",
      timeZone: "UTC",
    }).format(new Date(`${date}T12:00:00Z`));
    const tag =
      { [today]: t.today, [this._shift(today, -1)]: t.yesterday, [this._shift(today, 1)]: t.tomorrow }[
        date
      ] || "";

    let body;
    let hours = 24;
    if (this._error) {
      body = `<p class="note">${esc(t.failed)}<small>${esc(this._error)}</small></p>`;
    } else if (!this._data) {
      body = `<p class="note">${esc(t.loading)}</p>`;
    } else {
      const start = Date.parse(this._data.start);
      const span = Date.parse(this._data.end) - start;
      hours = Math.round(span / 3600000);
      const devices = this._view === "devices";
      const lanes = devices ? this._data.devices || [] : this._lanes();
      const missing = this._data.unavailable || [];
      const warn =
        (missing.includes("history") ? `<p class="warn">${esc(t.noHistory)}</p>` : "") +
        (missing.includes("forecast") ? `<p class="warn">${esc(t.noForecast)}</p>` : "");
      const plan = this._data.plan;
      const since =
        plan && Date.parse(plan.since) > start
          ? ` (${t.planSince(this._time(plan.since))})`
          : "";
      body =
        warn +
        (plan?.planned ? `<p class="plan">${esc(t.plan(plan) + since)}</p>` : "") +
        (lanes.length
          ? this._legend(lanes, devices) +
            this._axis(start, hours) +
            lanes
              .map((lane) =>
                devices ? this._device(lane, start, span) : this._lane(lane, start, span)
              )
              .join("")
          : `<p class="note">${esc(devices ? t.noDevices : t.empty)}</p>`) +
        (devices ? "" : this._anytime());
    }

    const dark = this._hass.themes?.darkMode ? " dark" : "";
    return `<ha-card><div class="wrap${dark}" style="--hours:${hours}">
      <div class="head">
        <button class="arrow" data-nav="-1" aria-label="${esc(t.prev)}">‹</button>
        <div class="date">${esc(label)}${tag ? `<span>${esc(tag)}</span>` : ""}</div>
        <button class="arrow" data-nav="1" aria-label="${esc(t.next)}" ${
          date >= this._shift(today, HORIZON_DAYS) ? "disabled" : ""
        }>›</button>
        <button data-today ${date === today ? "disabled" : ""}>${esc(t.goToday)}</button>
        <button data-help aria-expanded="${this._help}">${esc(t.help)}</button>
      </div>
      <div class="views">
        <button data-view="runs" aria-pressed="${this._view === "runs"}">${esc(t.viewRuns)}</button>
        <button data-view="devices" aria-pressed="${this._view === "devices"}">${esc(t.viewDevices)}</button>
      </div>
      ${
        this._help
          ? `<ul class="help">${t.helpText
              .map((line) => `<li>${esc(line)}</li>`)
              .join("")}</ul>`
          : ""
      }
      ${body}
    </div></ha-card>`;
  }

  /* Legenda wymienia tylko to, co widać w wybranym dniu. */
  _legend(lanes, devices) {
    const t = this._t();
    const names = devices
      ? { executed: t.on, planned: t.willBeOn, conditional: t.maybeOn }
      : {
          executed: t.ran,
          planned: t.planned,
          conditional: t.conditional,
          skipped: t.skipped,
          missed: t.noRecord,
          user: t.manual,
          unknown: t.unknown,
        };
    const seen = new Set();
    for (const lane of lanes) {
      for (const item of devices ? lane.intervals : lane.events) {
        seen.add(item.status === "executed" && lane.kind ? lane.kind : item.status);
      }
    }
    const clash = lanes.some((lane) =>
      devices
        ? this._clashes(lane.entity_id).length
        : lane.events.some((ev) => ev.conflict?.length)
    );
    const keys = Object.keys(names)
      .filter((key) => seen.has(key))
      .map((key) => `<span><i class="mark ${key}"></i>${esc(names[key])}</span>`);
    if (clash) keys.push(`<span><i class="clash"></i>${esc(t.conflict)}</span>`);
    if (this._date === this._today()) {
      keys.push(`<span><i class="tick"></i>${esc(t.now)}</span>`);
    }
    return `<div class="legend">${keys.join("")}</div>`;
  }

  /* Godziny liczymy od początku dnia w czasie bezwzględnym: dzień zmiany czasu
     ma 23 albo 25 godzin i etykiety muszą się wtedy przesunąć. */
  _axis(start, hours) {
    const hourOf = new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      hourCycle: "h23",
      timeZone: this._hass.config.time_zone,
    });
    let labels = "";
    for (let i = 0; i < hours; i += 1) {
      const hour = hourOf.format(new Date(start + i * 3600000));
      if (Number(hour) % 3 !== 0) continue;
      const minor = Number(hour) % 6 !== 0 ? ' class="minor"' : "";
      labels += `<span${minor} style="left:${(i / hours) * 100}%">${hour}</span>`;
    }
    return `<div class="axis"><div class="scale">${labels}</div></div>`;
  }

  _lanes() {
    const t = this._t();
    const lanes = new Map();
    for (const ev of this._data.events) {
      const key = this._laneKey(ev);
      if (!lanes.has(key)) {
        lanes.set(key, {
          key,
          events: [],
          count: 0,
          lost: 0,
          ahead: 0,
          kind: ev.source ? "" : key.slice(1),
          name: ev.source
            ? ev.name || this._name(ev.source)
            : key === "@user"
              ? t.manual
              : t.unknown,
        });
      }
      const lane = lanes.get(key);
      lane.events.push(ev);
      // Seria gęstsza niż co minutę nie ma policzonych uruchomień.
      const runs = ev.repeat ? ev.repeat.count : 1;
      if (ev.status === "executed") lane.count += runs;
      else if (ev.status === "skipped" || ev.status === "missed") lane.lost += runs || 1;
      else lane.ahead = runs === null || lane.ahead === null ? null : lane.ahead + runs;
    }
    // Automatyzacje w kolejności pierwszego uruchomienia, na końcu zmiany bez źródła.
    const rank = { "": 0, user: 1, unknown: 2 };
    return [...lanes.values()].sort((a, b) => rank[a.kind] - rank[b.kind]);
  }

  _lane(lane, start, span) {
    const open = this._open.has(lane.key);
    const at = (value) =>
      Math.min(100, Math.max(0, ((Date.parse(value) - start) / span) * 100));
    const marks = lane.events
      .map((ev) => {
        const left = at(ev.start);
        const width = ev.end ? at(ev.end) - left : 0;
        const kind = ev.status === "executed" ? "" : ` ${ev.status}`;
        const clash = ev.conflict?.length ? " conflict" : "";
        return `<i class="mark${ev.repeat ? " rep" : ""}${kind}${clash}" style="left:${left}%;width:${width}%"></i>`;
      })
      .join("");
    const ahead = lane.ahead === null ? "+…" : lane.ahead ? `+${lane.ahead}` : "";
    const lost = lane.lost ? `✕${lane.lost}` : "";
    const count = [lane.count || "", lost, ahead].filter(Boolean).join(" ");
    return `<section class="lane ${lane.kind}">
      <button class="row" data-lane="${esc(lane.key)}" aria-expanded="${open}">
        <span class="name">${esc(lane.name)}</span>
        <span class="count">${esc(count)}</span>
        <span class="track"><i class="future"></i>${marks}<i class="now"></i></span>
      </button>
      ${
        open
          ? `<ol class="list">${lane.events
              .map((ev) => this._event(ev, lane, start))
              .join("")}</ol>`
          : ""
      }
    </section>`;
  }

  _event(ev, lane, dayStart) {
    const t = this._t();
    const began = this._time(ev.start);
    const before =
      Date.parse(ev.start) < dayStart ? `<small>${esc(t.earlier)}</small>` : "";
    const cause = lane.kind
      ? ""
      : `<div class="cause">${esc(t.cause)}: ${this._cause(ev.cause)}</div>`;
    const done = ev.status === "executed";
    const skipped = ev.status === "skipped";
    const status = done ? "" : `<div class="cause"><b>${esc(t[ev.status])}</b>${this._reason(ev)}</div>`;
    let repeat = "";
    if (ev.repeat && (done || skipped)) {
      const count = t.count(ev.repeat.count);
      repeat = t.times(
        ev.repeat.at_least ? t.atLeast(count) : count,
        this._time(ev.end || ev.start)
      );
    } else if (ev.repeat) {
      repeat = [
        ev.repeat.every_s ? t.every(this._span(ev.repeat.every_s)) : "",
        ev.repeat.count ? t.series(t.count(ev.repeat.count), this._time(ev.end)) : "",
      ]
        .filter(Boolean)
        .join(", ");
    }
    repeat = repeat ? `<div class="cause">${esc(repeat)}</div>` : "";
    const clash = ev.conflict?.length
      ? `<div class="alert">${esc(t.conflict)}: ${ev.conflict
          .map((item) => this._rival(item))
          .join("; ")}</div>`
      : "";
    // Uruchomienie, które się nie odbyło, niczego nie zmieniło.
    const effects = skipped || ev.status === "missed"
      ? ""
      : ev.effects.length
      ? ev.effects
          .map((effect) => {
            const at = effect.at ? this._time(effect.at) : began;
            const state = effect.state === null ? "" : `: <b>${esc(this._state(effect))}</b>`;
            const notes = [
              at !== began ? at : "",
              effect.link === "probable" ? (done ? t.probable : t.maybe) : "",
            ].filter(Boolean);
            const note = notes.length ? ` <small>${esc(notes.join(", "))}</small>` : "";
            return `<div class="fx">→ ${esc(this._name(effect.entity_id))}${state}${note}</div>`;
          })
          .join("")
      : `<div class="fx none">${esc(t.noEffects)}</div>`;
    const flash = this._flash === ev.id ? ' class="flash"' : "";
    return `<li id="ev-${esc(ev.id)}"${flash}><time>${before}${esc(
      began
    )}</time><div>${status}${clash}${cause}${repeat}${effects}</div></li>`;
  }

  /* Nazwa wiersza, w którym leży zdarzenie: automatyzacja, "Ręcznie" itd. */
  _owner(ev) {
    const t = this._t();
    if (ev.source) return ev.name || this._name(ev.source);
    return ev.cause.kind === "user" ? t.manual : t.unknown;
  }

  _link(ev) {
    return `<a href="#" data-goto="${esc(ev.id)}">${esc(this._owner(ev))}</a>`;
  }

  /* Z kim i o co kłóci się zdarzenie. */
  _rival(item) {
    const other = this._data.events.find((ev) => ev.id === item.id);
    if (!other) return "";
    const effect = other.effects.find((fx) => fx.entity_id === item.entity_id);
    const about = `${this._name(item.entity_id)}, ${this._time(effect?.at || other.start)}`;
    return `${this._link(other)} (${esc(about)})`;
  }

  /* Wiersz urządzenia: paski, kiedy było i będzie włączone. */
  _device(device, start, span) {
    const t = this._t();
    const key = `dev:${device.entity_id}`;
    const open = this._open.has(key);
    const end = start + span;
    const at = (value) => Math.min(100, Math.max(0, ((value - start) / span) * 100));
    let total = 0;
    const bars = device.intervals
      .map((item) => {
        const from = Date.parse(item.start);
        const to = item.end ? Date.parse(item.end) : end;
        if (item.status === "executed") total += to - from;
        const kind = item.status === "executed" ? "" : ` ${item.status}`;
        return `<i class="mark${kind}${item.end ? "" : " open"}" style="left:${at(from)}%;width:${at(to) - at(from)}%"></i>`;
      })
      .join("");
    const clashes = this._clashes(device.entity_id);
    const dots = clashes
      .map((clash) => `<i class="clash" style="left:${at(Date.parse(clash.at))}%"></i>`)
      .join("");
    return `<section class="lane">
      <button class="row" data-lane="${esc(key)}" aria-expanded="${open}">
        <span class="name">${esc(this._name(device.entity_id))}</span>
        <span class="count">${esc(total ? this._duration(total) : "")}</span>
        <span class="track"><i class="future"></i>${bars}${dots}<i class="now"></i></span>
      </button>
      ${
        open
          ? `<ol class="list">${clashes
              .map(
                (clash) =>
                  `<li><time>${esc(this._time(clash.at))}</time><div class="alert">${esc(
                    t.conflict
                  )}: ${this._link(clash.ev)} ↔ ${this._link(clash.other)}</div></li>`
              )
              .join("")}${device.intervals.map((item) => this._interval(item)).join("")}</ol>`
          : ""
      }
    </section>`;
  }

  /* Konflikty o jedną encję, każda para raz. */
  _clashes(entityId) {
    const found = [];
    const seen = new Set();
    for (const ev of this._data.events) {
      for (const item of ev.conflict || []) {
        const pair = [ev.id, item.id].sort().join("|");
        if (item.entity_id !== entityId || seen.has(pair)) continue;
        seen.add(pair);
        const other = this._data.events.find((one) => one.id === item.id);
        const effect = ev.effects.find((fx) => fx.entity_id === entityId);
        if (other) found.push({ ev, other, at: effect?.at || ev.start });
      }
    }
    return found;
  }

  _interval(item) {
    const t = this._t();
    const label =
      item.status === "executed"
        ? t.on
        : item.status === "conditional"
          ? t.maybeOn
          : item.start_event
            ? t.plannedOn
            : t.staysOn;
    const until = item.end
      ? `${t.until(this._time(item.end))}${
          item.status === "executed"
            ? ` (${this._duration(Date.parse(item.end) - Date.parse(item.start))})`
            : ""
        }`
      : t.noEnd;
    const by = (text, id) => {
      const ev = id && this._data.events.find((one) => one.id === id);
      return ev ? `<div class="cause">${esc(text)}: ${this._link(ev)}</div>` : "";
    };
    return `<li><time>${esc(this._time(item.start))}</time><div><div class="cause"><b>${esc(
      label
    )}</b>, ${esc(until)}</div>${by(t.onBy, item.start_event)}${by(
      t.offBy,
      item.end_event
    )}</div></li>`;
  }

  /* "3 h 20 min", "45 min": czas włączenia. */
  _duration(ms) {
    const minutes = Math.max(1, Math.round(ms / 60000));
    const hours = Math.floor(minutes / 60);
    return [hours ? `${hours} h` : "", minutes % 60 ? `${minutes % 60} min` : ""]
      .filter(Boolean)
      .join(" ");
  }

  /* Automatyzacje, których nie da się umieścić w prognozie. */
  _anytime() {
    const t = this._t();
    const items = this._data.anytime || [];
    if (!items.length) return "";
    return `<div class="any">
      <button data-any aria-expanded="${this._any}">${esc(t.anytime(items.length))}</button>
      ${
        this._any
          ? `<p>${esc(t.anytimeNote)}</p><p><b>${items
              .map((item) => esc(item.name))
              .join("</b>, <b>")}</b></p>`
          : ""
      }
    </div>`;
  }

  /* Od czego zależy uruchomienie warunkowe albo dlaczego zostało pominięte:
     rodzaj warunku i jego encje. */
  _reason(ev) {
    const t = this._t();
    const parts = (ev.reason?.conditions || []).map((item) => {
      const kind = t.conditions[item.kind] || t.condition(item.kind);
      const names = item.entities.map((id) => this._name(id)).join(", ");
      return names ? `${kind} (${names})` : kind;
    });
    const list = [...new Set(parts)].join("; ");
    if (ev.status === "skipped") {
      return esc(`: ${t.skip[ev.reason.skip]}${list ? `: ${list}` : ""}`);
    }
    const lead = ev.status === "missed" ? t.dependedOn : t.dependsOn;
    return list ? esc(`, ${lead}: ${list}`) : "";
  }

  _cause(cause) {
    const t = this._t();
    let text;
    if (cause.kind === "automation") {
      const name = this._name(cause.entity_id);
      text = cause.entity_id.startsWith("script.")
        ? t.byScript(name)
        : t.byAutomation(name);
    } else if (cause.kind === "state") {
      text = t.byState(this._name(cause.entity_id));
    } else if (cause.kind === "unknown" && cause.description) {
      text = t.byTrigger(cause.description);
    } else {
      text = t.kinds[cause.kind];
      // Godzina wzięta z pomocnika, np. input_datetime.
      if (cause.entity_id) text += ` (${this._name(cause.entity_id)})`;
    }
    const known =
      cause.event_id && this._data.events.some((ev) => ev.id === cause.event_id);
    return known
      ? `<a href="#" data-goto="${esc(cause.event_id)}">${esc(text)}</a>`
      : esc(text);
  }
}

customElements.define("house-timeline-card", HouseTimelineCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "house-timeline-card",
  name: "House Timeline",
  description: "A timeline of the day: what happened at home, why, and what is planned.",
});
