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
    loading: "Wczytuję…",
    empty: "Brak zdarzeń w tym dniu.",
    failed: "Nie udało się wczytać osi czasu.",
    noHistory: "Historia jest niedostępna. Widać tylko prognozę.",
    noForecast: "Prognoza jest niedostępna. Widać tylko historię.",
    planned: "zaplanowane",
    conditional: "warunkowe",
    dependsOn: "zależy od",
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
    },
    every: (span) => `co ${span}`,
    series: (count, until) => `${count} razy, do ${until}`,
    cause: "Przyczyna",
    earlier: "wcześniej",
    noEffects: "bez zmian w obserwowanych urządzeniach",
    times: (count, until) => `${count} razy, ostatnio o ${until}`,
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
      "Pusty znacznik w ramce to uruchomienie zaplanowane. Ramka przerywana to uruchomienie warunkowe: zależy od stanu, którego nie da się przewidzieć, więc może się nie wydarzyć.",
      "Automatyzacje wyzwalane zmianą stanu, a nie zegarem, nie mają prognozy. Pojawiają się na osi dopiero po uruchomieniu.",
      "Dotknij wiersza, aby zobaczyć godziny uruchomień, przyczynę każdego z nich i urządzenia, które zmieniły stan. „Prawdopodobnie” przy urządzeniu znaczy, że zmieniło stan tuż po akcji, która w nie celowała, ale Home Assistant nie zapisał związku.",
      "Dotknij podkreślonej przyczyny, aby przejść do zdarzenia, które ją wywołało.",
      "„Ręcznie” to zmiany wywołane przez użytkownika. „Bez znanej przyczyny” to zmiany, dla których Home Assistant nie zapisał źródła, na przykład przycisk na urządzeniu albo inny system.",
      "Prążkowany znacznik to seria zwinięta w jeden wpis: w przeszłości uruchomienia, które niczego nie zmieniły, w prognozie uruchomienia częstsze niż co godzinę.",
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
    loading: "Loading…",
    empty: "No events on this day.",
    failed: "Could not load the timeline.",
    noHistory: "History is not available. Only the forecast is shown.",
    noForecast: "The forecast is not available. Only the history is shown.",
    planned: "planned",
    conditional: "conditional",
    dependsOn: "depends on",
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
    },
    every: (span) => `every ${span}`,
    series: (count, until) => `${count} times, until ${until}`,
    cause: "Cause",
    earlier: "earlier",
    noEffects: "no changes in tracked devices",
    times: (count, until) => `${count} times, last at ${until}`,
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
      "An empty framed mark is a planned run. A dashed frame is a conditional run: it depends on a state that cannot be predicted, so it may not happen.",
      "Automations triggered by a state change, not by the clock, have no forecast. They appear on the axis only after they run.",
      "Tap a row to see the run times, the cause of each run and the devices that changed state. “Probably” next to a device means it changed state right after an action aimed at it, but Home Assistant recorded no link.",
      "Tap an underlined cause to jump to the event that triggered it.",
      "“Manual” are changes made by a user. “No known cause” are changes for which Home Assistant recorded no source, for example a button on the device or another system.",
      "A striped mark is a series folded into one entry: in the past, runs that changed nothing; in the forecast, runs less than an hour apart.",
      "The arrows change the day. History goes back as far as the Home Assistant recorder, the forecast 14 days ahead.",
    ],
  },
};

/* Tyle dni naprzód sięga prognoza; ta sama wartość co HORIZON_DAYS w const.py. */
const HORIZON_DAYS = 14;

const STYLE = `
  :host { display: block; }
  .wrap { container-type: inline-size; padding: 12px 16px 16px; font-size: 16px; color: var(--primary-text-color); }
  button { font: inherit; color: inherit; background: none; border: 0; margin: 0; padding: 0; cursor: pointer; text-align: left; }
  button:disabled { opacity: 0.35; cursor: default; }
  .head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
  .head button { min-height: 44px; min-width: 44px; padding: 0 14px; border-radius: 22px; border: 1px solid var(--divider-color); text-align: center; }
  .head .arrow { padding: 0; font-size: 26px; line-height: 1; }
  .date { flex: 1 1 12rem; font-size: 1.3em; font-weight: 500; }
  .date span { margin-left: 10px; font-size: 0.7em; font-weight: 400; color: var(--secondary-text-color); }
  .help { margin: 0 0 14px; padding: 12px 12px 12px 32px; border-radius: 12px; background: var(--secondary-background-color); line-height: 1.45; }
  .help li + li { margin-top: 6px; }
  .note { margin: 24px 0; text-align: center; color: var(--secondary-text-color); }
  .note small { display: block; margin-top: 4px; }
  .warn { margin: 0 0 12px; padding: 8px 12px; border-radius: 8px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .axis, .row { display: grid; grid-template-columns: minmax(0, 30%) 4.5em minmax(0, 1fr); align-items: center; column-gap: 10px; width: 100%; }
  .scale { grid-column: 3; position: relative; height: 1.5em; font-size: 0.85em; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .scale span { position: absolute; transform: translateX(-50%); }
  .scale span:first-child { transform: none; }
  .lane { border-top: 1px solid var(--divider-color); }
  .row { min-height: 48px; padding: 6px 0; }
  .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 1.05em; }
  .count { text-align: right; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .track { position: relative; height: 28px; overflow: hidden; border-radius: 6px; background-color: var(--secondary-background-color);
    background-image: repeating-linear-gradient(to right, var(--divider-color) 0 1px, transparent 1px calc(300% / var(--hours))); }
  .mark { position: absolute; top: 5px; bottom: 5px; min-width: 5px; border-radius: 3px; background: var(--mark, var(--primary-color)); }
  .mark.rep { background: repeating-linear-gradient(135deg, var(--mark, var(--primary-color)) 0 3px, transparent 3px 6px); }
  .mark.planned, .mark.conditional { box-sizing: border-box; min-width: 9px; border: 2px solid var(--mark, var(--primary-color)); background: none; }
  .mark.conditional { border-style: dashed; }
  .mark.rep.planned, .mark.rep.conditional { background: repeating-linear-gradient(135deg, var(--mark, var(--primary-color)) 0 1px, transparent 1px 6px); }
  .lane.user { --mark: var(--accent-color); }
  .lane.unknown { --mark: var(--secondary-text-color); }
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
    .axis, .row { grid-template-columns: minmax(0, 1fr) 4.5em; }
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
    this._onVisible = () => {
      if (!document.hidden) this._refresh();
    };
    this.shadowRoot.addEventListener("click", (event) => this._click(event));
  }

  setConfig() {}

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
    this._followsToday = date === this._today();
    if (this._data?.date !== date) {
      this._data = null;
      this._error = null;
      this._render();
    }
    try {
      const data = await this._hass.callWS({ type: "house_timeline/day", date });
      if (date !== this._date) return;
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
      "[data-nav],[data-today],[data-help],[data-lane],[data-goto]"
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
    } else if (data.lane) {
      if (!this._open.delete(data.lane)) this._open.add(data.lane);
      this._render();
    } else if (data.goto) {
      event.preventDefault();
      const target = this._data.events.find((ev) => ev.id === data.goto);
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
      this._flash,
      this._lang(),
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
      const lanes = this._lanes();
      const missing = this._data.unavailable || [];
      const warn =
        (missing.includes("history") ? `<p class="warn">${esc(t.noHistory)}</p>` : "") +
        (missing.includes("forecast") ? `<p class="warn">${esc(t.noForecast)}</p>` : "");
      body =
        warn +
        (lanes.length
          ? this._axis(start, hours) +
            lanes.map((lane) => this._lane(lane, start, span)).join("")
          : `<p class="note">${esc(t.empty)}</p>`);
    }

    return `<ha-card><div class="wrap" style="--hours:${hours}">
      <div class="head">
        <button class="arrow" data-nav="-1" aria-label="${esc(t.prev)}">‹</button>
        <div class="date">${esc(label)}${tag ? `<span>${esc(tag)}</span>` : ""}</div>
        <button class="arrow" data-nav="1" aria-label="${esc(t.next)}" ${
          date >= this._shift(today, HORIZON_DAYS) ? "disabled" : ""
        }>›</button>
        <button data-today ${date === today ? "disabled" : ""}>${esc(t.goToday)}</button>
        <button data-help aria-expanded="${this._help}">${esc(t.help)}</button>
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
        return `<i class="mark${ev.repeat ? " rep" : ""}${kind}" style="left:${left}%;width:${width}%"></i>`;
      })
      .join("");
    const ahead = lane.ahead === null ? "+…" : lane.ahead ? `+${lane.ahead}` : "";
    const count = [lane.count || "", ahead].filter(Boolean).join(" ");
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
    const status = done ? "" : `<div class="cause"><b>${esc(t[ev.status])}</b>${this._reason(ev)}</div>`;
    let repeat = "";
    if (ev.repeat && done) {
      repeat = t.times(ev.repeat.count, this._time(ev.end));
    } else if (ev.repeat) {
      repeat = [
        ev.repeat.every_s ? t.every(this._span(ev.repeat.every_s)) : "",
        ev.repeat.count ? t.series(ev.repeat.count, this._time(ev.end)) : "",
      ]
        .filter(Boolean)
        .join(", ");
    }
    repeat = repeat ? `<div class="cause">${esc(repeat)}</div>` : "";
    const effects = ev.effects.length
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
    )}</time><div>${status}${cause}${repeat}${effects}</div></li>`;
  }

  /* Od czego zależy uruchomienie warunkowe: rodzaj warunku i jego encje. */
  _reason(ev) {
    const t = this._t();
    const parts = (ev.reason?.conditions || []).map((item) => {
      const kind = t.conditions[item.kind] || t.condition(item.kind);
      const names = item.entities.map((id) => this._name(id)).join(", ");
      return names ? `${kind} (${names})` : kind;
    });
    return parts.length ? esc(`, ${t.dependsOn}: ${[...new Set(parts)].join("; ")}`) : "";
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
