// Vokabeltrainer panel for Home Assistant.
import { Speech } from "./speech.js";
import { STYLES } from "./styles.js";

const ICONS = {
  mic: '<path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6.5 10h.01M10 10h.01M13.5 10h.01M17 10h.01M7 14h10"/>',
  speaker: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  mute: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
  check: '<path d="M4.5 12.5l5 5 10-11"/>',
  cross: '<path d="M6 6l12 12M18 6L6 18"/>',
  back: '<path d="M14.5 5l-7 7 7 7"/>',
  next: '<path d="M9.5 5l7 7-7 7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9L17.5 7M10 11v5M14 11v5"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="2"/>',
};

const icon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;

const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;

const LEVEL_NAMES = [
  "Neuling", "Wortsammler", "Sprachfuchs", "Vokabelprofi", "Wortakrobat",
  "Sprachtalent", "Vokabelheld", "Wortmeister", "Sprachgenie", "Legende",
];
const levelName = (level) => LEVEL_NAMES[Math.min(level, LEVEL_NAMES.length) - 1];

const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const dayLabel = (iso) => WEEKDAYS[new Date(`${iso}T12:00:00`).getDay()];
const dateLabel = (iso) =>
  new Date(iso).toLocaleDateString("de-DE", { day: "numeric", month: "short" });

// One pair per line: "deutsch = englisch", also with ; | tab or a spaced dash.
// A third part after another "=" or tab is the example sentence.
export function parsePairs(text) {
  const pairs = [];
  for (const line of text.split(/\r?\n/)) {
    const match = line.match(/^(.+?)\s*(?:=|;|\||\t|\s[–—-]\s)\s*(.+)$/);
    if (!match || !match[1].trim() || !match[2].trim()) continue;
    const [en, ...rest] = match[2].split(/\s*(?:=|\t)\s*/);
    const pair = { de: match[1].trim(), en: en.trim() };
    if (!pair.en) continue;
    const example = rest.join(" ").trim();
    if (example) pair.example = example;
    pairs.push(pair);
  }
  return pairs;
}

// What is read aloud: no bracket notes, no gap marks, first alternative only.
const speakable = (text) =>
  String(text || "")
    .replace(/\([^)]*\)|\[[^\]]*\]/g, " ")
    .split(/[;/|]/)[0]
    .replace(/→/g, ",")
    .replace(/…|\.{3}/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\s+([,.!?])/g, "$1")
    .trim();

class VokabeltrainerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.speech = new Speech();
    this.view = "home";
    this.adminTab = "lessons";
    this.openLesson = null;
    this.overview = null;
    this.admin = null;
    this.session = null;
    this.summary = null;
    this.dialog = null;
    this.error = null;
    this.turn = 0;
    this.sound = localStorage.getItem("vt-sound") !== "off";
    this.autoListen = localStorage.getItem("vt-auto-listen") !== "off";
    this.shadowRoot.innerHTML = `<style>${STYLES}</style><div class="app"></div><div class="toast" role="status"></div>`;
    this.app = this.shadowRoot.querySelector(".app");
    this.toastEl = this.shadowRoot.querySelector(".toast");
    this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.addEventListener("change", (event) => this._onChange(event));
    this.shadowRoot.addEventListener("submit", (event) => this._onSubmit(event));
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.speech.hass = hass;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    if (first) this.load();
  }

  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = value;
  }

  disconnectedCallback() {
    this.speech.stopSpeaking();
    this.speech.cancelListening();
  }

  // ------------------------------------------------------------------ data

  ws(type, data = {}) {
    return this._hass.connection.sendMessagePromise({ type: `vokabeltrainer/${type}`, ...data });
  }

  async run(task, success) {
    try {
      const result = await task();
      if (success) this.toast(success);
      return result;
    } catch (err) {
      this.toast(err && err.message ? err.message : "Das hat nicht geklappt.", true);
      return undefined;
    }
  }

  async load() {
    try {
      this.overview = await this.ws("overview");
      this.speech.config = this.overview.speech;
      this.error = null;
    } catch (err) {
      this.error = (err && err.message) || "Der Vokabeltrainer ist nicht erreichbar.";
    }
    this.render();
  }

  async loadAdmin() {
    const data = await this.run(() => this.ws("admin/get"));
    if (data) this.admin = data;
    this.render();
  }

  toast(text, bad = false) {
    this.toastEl.textContent = text;
    this.toastEl.className = `toast show${bad ? " bad" : ""}`;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this.toastEl.className = "toast";
    }, 3200);
  }

  // ---------------------------------------------------------------- events

  _onClick(event) {
    const el = event.target.closest("[data-act]");
    if (!el || el.disabled) return;
    const handler = this[`act_${el.dataset.act}`];
    if (handler) handler.call(this, el.dataset, el, event);
  }

  _onChange(event) {
    const el = event.target.closest("[data-change]");
    if (!el) return;
    const handler = this[`change_${el.dataset.change}`];
    if (handler) handler.call(this, el.dataset, el);
  }

  _onSubmit(event) {
    event.preventDefault();
    const form = event.target.closest("form[data-submit]");
    if (!form) return;
    const handler = this[`submit_${form.dataset.submit}`];
    if (handler) handler.call(this, new FormData(form), form);
  }

  confirm(text, yes, action, danger = false) {
    this.dialog = { text, yes, action, danger };
    this.render();
  }

  act_dialogYes() {
    const { action } = this.dialog;
    this.dialog = null;
    action();
  }

  act_dialogNo() {
    this.dialog = null;
    this.render();
  }

  act_nav(data) {
    if (this.session) return;
    this.view = data.view;
    this.openLesson = null;
    this.render();
    if (data.view === "admin") this.loadAdmin();
    else this.load();
  }

  act_adminTab(data) {
    this.adminTab = data.tab;
    this.openLesson = null;
    this.render();
  }

  // --------------------------------------------------------------- session

  get canListen() {
    return !this.speech.listenProblem;
  }

  act_start(data) {
    this.startSession(data.mode || "due", data.lesson ? [data.lesson] : undefined);
  }

  async startSession(mode, lessonIds) {
    this.speech.unlock();
    const payload = { mode };
    if (lessonIds) payload.lesson_ids = lessonIds;
    const result = await this.run(() => this.ws("session/start", payload));
    if (!result) return;
    if (!result.cards.length) {
      this.toast("Dafür gibt es gerade keine Vokabeln.");
      return;
    }
    this.session = {
      id: result.session_id,
      queue: result.cards,
      total: result.cards.length,
      done: 0,
      points: 0,
      phase: "ask",
      typing: !this.canListen,
      retries: 0,
      heard: "",
      hint: "",
      feedback: null,
      again: { mode, lessonIds },
    };
    this.view = "session";
    this.ask();
  }

  langFor(card, side) {
    const speech = this.overview.speech;
    const foreignAnswer = card.direction === "de_en";
    if (side === "answer") return foreignAnswer ? speech.foreign_language : speech.native_language;
    return foreignAnswer ? speech.native_language : speech.foreign_language;
  }

  promptParts(card) {
    const native = this.overview.speech.native_language;
    if (card.direction === "de_en") {
      // German notes in brackets are read out: "sie (Mehrzahl)".
      const prompt = card.prompt.replace(/→/g, ",").replace(/…|\.{3}/g, " ").replace(/\s+/g, " ").trim();
      return [{ text: `Was heißt auf Englisch: ${prompt}?`, lang: native }];
    }
    return [
      { text: "Was heißt auf Deutsch:", lang: native },
      { text: speakable(card.prompt), lang: this.langFor(card, "prompt") },
    ];
  }

  async ask() {
    const session = this.session;
    this.turn += 1;
    const turn = this.turn;
    session.phase = "ask";
    session.retries = 0;
    session.hint = "";
    session.feedback = null;
    const card = session.queue[0];
    if (card.intro && !card.introduced) {
      // A new word is shown and read out before it is asked.
      session.phase = "intro";
      this.render();
      if (this.sound) await this.speech.say(this.introParts(card));
      return;
    }
    this.render();
    if (this.sound) await this.speech.say(this.promptParts(card));
    if (turn !== this.turn || this.session !== session) return;
    if (this.autoListen && this.sound && !session.typing && session.phase === "ask") this.listen();
  }

  introParts(card) {
    const { native_language: native, foreign_language: foreign } = this.overview.speech;
    const parts = [
      { text: speakable(card.intro.en), lang: foreign },
      { text: speakable(card.intro.de), lang: native },
    ];
    if (card.intro.example && this.overview.settings.speak_examples) {
      parts.push({ text: card.intro.example, lang: foreign });
    }
    return parts.filter((part) => part.text);
  }

  act_introNext() {
    const session = this.session;
    if (!session || session.phase !== "intro") return;
    this.speech.unlock();
    this.speech.stopSpeaking();
    // Ask the word a few cards later, not straight after showing it.
    const card = session.queue.shift();
    card.introduced = true;
    session.queue.splice(Math.min(3, session.queue.length), 0, card);
    this.ask();
  }

  act_replay() {
    const session = this.session;
    if (!session || session.phase === "listening") return;
    this.speech.unlock();
    const card = session.queue[0];
    this.speech.say(session.phase === "intro" ? this.introParts(card) : this.promptParts(card));
  }

  act_mic() {
    const session = this.session;
    if (!session) return;
    if (session.phase === "listening") {
      this.speech.endListening();
      return;
    }
    this.listen();
  }

  async listen() {
    const session = this.session;
    const turn = this.turn;
    session.phase = "listening";
    session.hint = "";
    this.render();
    const meter = this.shadowRoot.querySelector(".mic");
    const result = await this.speech.listen(this.langFor(session.queue[0], "answer"), (level) => {
      if (meter) meter.style.setProperty("--level", level.toFixed(2));
    });
    if (turn !== this.turn || this.session !== session) return;
    if (result.text) {
      this.submit(result.text, true);
      return;
    }
    session.phase = "ask";
    if (result.problem === "denied") {
      session.typing = true;
      session.hint = "Ich darf das Mikrofon nicht benutzen. Tippe deine Antwort ein.";
    } else if (result.problem === "silent") {
      session.hint = "Ich habe nichts gehört. Tippe auf das Mikrofon und sprich noch einmal.";
    } else if (result.problem === "failed") {
      session.hint = "Die Spracherkennung antwortet gerade nicht. Versuch es noch einmal oder tippe.";
    }
    this.render();
  }

  act_typing() {
    const session = this.session;
    this.speech.cancelListening();
    this.speech.stopSpeaking();
    session.typing = true;
    session.phase = "ask";
    session.hint = "";
    this.render();
  }

  act_speaking() {
    this.session.typing = false;
    this.session.hint = "";
    this.render();
  }

  act_retry() {
    this.listen();
  }

  act_acceptHeard() {
    this.submit(this.session.heard, false);
  }

  act_dontKnow() {
    this.speech.cancelListening();
    this.turn += 1;
    this.submit("", false);
  }

  submit_answer(form) {
    const text = String(form.get("answer") || "").trim();
    if (text) this.submit(text, false);
  }

  async submit(text, spoken) {
    const session = this.session;
    const card = session.queue[0];
    this.turn += 1;
    const turn = this.turn;
    this.speech.stopSpeaking();
    session.phase = "checking";
    this.render();
    const result = await this.run(() =>
      this.ws("session/answer", {
        session_id: session.id,
        word_id: card.word_id,
        text,
        final: !spoken || session.retries >= 2,
      }),
    );
    if (this.session !== session || turn !== this.turn) return;
    if (!result) {
      session.phase = "ask";
      this.render();
      return;
    }
    if (!result.recorded) {
      session.retries += 1;
      session.heard = text;
      session.phase = "misheard";
      this.render();
      return;
    }
    session.feedback = { ...result, card };
    session.phase = "feedback";
    session.points += result.points;
    session.queue.shift();
    if (result.correct) session.done += 1;
    else if (result.repeat) session.queue.push({ ...card, repeat: true });
    if (result.stats) this.overview.stats = result.stats;
    this.render();
    if (this.sound) this.speech.beep(result.goal_reached ? "win" : result.correct ? "good" : "bad");
    const answerLang = this.langFor(card, "answer");
    if (this.sound) {
      const parts = result.correct
        ? [{ text: speakable(result.expected), lang: answerLang }]
        : [
            { text: "Richtig ist:", lang: this.overview.speech.native_language },
            { text: speakable(result.expected), lang: answerLang },
          ];
      if (result.example && this.overview.settings.speak_examples) {
        parts.push({ text: result.example, lang: this.overview.speech.foreign_language });
      }
      await new Promise((resolve) => setTimeout(resolve, 350));
      if (turn !== this.turn) return;
      await this.speech.say(parts.filter((part) => part.text));
    }
    if (turn !== this.turn || this.session !== session) return;
    if (result.correct && !result.goal_reached) {
      // Without sound the example sentence needs time to be read.
      const pause = this.sound ? 500 : result.example ? 2600 : 1100;
      setTimeout(() => {
        if (turn === this.turn && this.session === session) this.act_next();
      }, pause);
    }
  }

  act_next() {
    const session = this.session;
    if (!session || session.phase !== "feedback") return;
    this.speech.unlock();
    if (session.queue.length) this.ask();
    else this.finish();
  }

  async finish() {
    const session = this.session;
    this.turn += 1;
    this.speech.stopSpeaking();
    this.speech.cancelListening();
    const summary = await this.run(() => this.ws("session/finish", { session_id: session.id }));
    this.session = null;
    if (summary && (summary.correct || summary.wrong)) {
      this.summary = { ...summary, again: session.again };
      this.view = "summary";
      if (this.sound && summary.complete) this.speech.beep("win");
    } else {
      this.view = "home";
    }
    await this.load();
  }

  act_quit() {
    const session = this.session;
    if (session.done === 0 && session.phase !== "feedback") {
      this.finish();
      return;
    }
    this.confirm("Runde beenden? Deine Punkte bleiben erhalten.", "Beenden", () => this.finish());
  }

  act_allLessons() {
    this.allLessons = true;
    this.render();
  }

  act_sound() {
    this.sound = !this.sound;
    localStorage.setItem("vt-sound", this.sound ? "on" : "off");
    if (!this.sound) this.speech.stopSpeaking();
    this.render();
  }

  // --------------------------------------------------------------- rewards

  act_redeem(data) {
    const reward = this.overview.rewards.find((item) => item.id === data.id);
    this.confirm(
      `„${reward.name}“ für ${reward.cost} Punkte einlösen?`,
      "Einlösen",
      async () => {
        const done = await this.run(
          () => this.ws("reward/redeem", { reward_id: reward.id }),
          "Eingelöst! Deine Eltern bekommen Bescheid.",
        );
        if (done && this.sound) {
          this.speech.unlock();
          this.speech.beep("win");
        }
        this.load();
      },
    );
  }

  // ----------------------------------------------------------------- admin

  async adminCall(type, data, success) {
    const result = await this.run(() => this.ws(`admin/${type}`, data), success);
    await this.loadAdmin();
    return result;
  }

  submit_newLesson(form, el) {
    const name = String(form.get("name") || "").trim();
    if (!name) return;
    el.reset();
    this.adminCall("lesson/save", { name }, "Lektion angelegt.").then((lesson) => {
      if (lesson) {
        this.openLesson = lesson.id;
        this.render();
      }
    });
  }

  act_openLesson(data) {
    this.openLesson = data.id;
    this.render();
  }

  act_closeLesson() {
    this.openLesson = null;
    this.render();
  }

  change_lessonActive(data, el) {
    this.adminCall("lesson/save", { lesson_id: data.id, active: el.checked });
  }

  change_lessonName(data, el) {
    const name = el.value.trim();
    if (name) this.adminCall("lesson/save", { lesson_id: data.id, name }, "Gespeichert.");
  }

  act_deleteLesson(data) {
    const lesson = this.admin.lessons.find((item) => item.id === data.id);
    this.confirm(
      `Lektion „${lesson.name}“ mit ${plural(lesson.words.length, "Vokabel", "Vokabeln")} und dem Lernstand dazu löschen?`,
      "Löschen",
      () => {
        this.openLesson = null;
        this.adminCall("lesson/delete", { lesson_id: data.id }, "Lektion gelöscht.");
      },
      true,
    );
  }

  change_word(data, el) {
    const row = el.closest(".word");
    const de = row.querySelector('[name="de"]').value.trim();
    const en = row.querySelector('[name="en"]').value.trim();
    const example = row.querySelector('[name="example"]').value.trim();
    if (!de || !en) {
      this.toast("Deutsch und Englisch müssen ausgefüllt sein.", true);
      return;
    }
    this.adminCall(
      "words/save",
      { lesson_id: data.lesson, words: [{ id: data.id, de, en, example }] },
      "Gespeichert.",
    );
  }

  act_deleteWord(data) {
    this.adminCall("word/delete", { word_id: data.id });
  }

  async submit_addWord(form, el) {
    const de = String(form.get("de") || "").trim();
    const en = String(form.get("en") || "").trim();
    const example = String(form.get("example") || "").trim();
    if (!de || !en) return;
    el.reset();
    await this.adminCall("words/save", { lesson_id: this.openLesson, words: [{ de, en, example }] });
    const first = this.shadowRoot.querySelector('form[data-submit="addWord"] [name="de"]');
    if (first) first.focus();
  }

  async submit_bulk(form, el) {
    const pairs = parsePairs(String(form.get("text") || ""));
    if (!pairs.length) {
      this.toast("Keine Zeile im Format „deutsch = englisch“ gefunden.", true);
      return;
    }
    const result = await this.adminCall("words/save", { lesson_id: this.openLesson, words: pairs });
    if (result) {
      el.reset();
      this.toast(
        `${plural(result.added, "Vokabel", "Vokabeln")} hinzugefügt` +
          (result.updated ? `, ${result.updated} ergänzt` : "") +
          (result.skipped ? `, ${result.skipped} schon vorhanden.` : "."),
      );
    }
  }

  submit_reward(form, el) {
    const name = String(form.get("name") || "").trim();
    const cost = parseInt(form.get("cost"), 10);
    if (!name || !(cost > 0)) {
      this.toast("Bitte Name und Punkte angeben.", true);
      return;
    }
    const payload = { name, cost, icon: String(form.get("icon") || "").trim() };
    if (el.dataset.id) payload.reward_id = el.dataset.id;
    else el.reset();
    this.adminCall("reward/save", payload, "Gespeichert.");
  }

  act_deleteReward(data) {
    this.adminCall("reward/delete", { reward_id: data.id });
  }

  act_resolve(data) {
    this.adminCall(
      "redemption/resolve",
      { redemption_id: data.id, status: data.status },
      data.status === "fulfilled" ? "Als erledigt markiert." : "Abgelehnt, Punkte zurückgegeben.",
    );
  }

  submit_settings(form) {
    this.adminCall(
      "settings/save",
      {
        daily_goal: parseInt(form.get("daily_goal"), 10) || 1,
        session_size: parseInt(form.get("session_size"), 10) || 3,
        new_per_day: Math.max(0, parseInt(form.get("new_per_day"), 10) || 0),
        direction: form.get("direction"),
        speak_examples: form.get("speak_examples") === "on",
      },
      "Gespeichert.",
    );
  }

  submit_points(form, el) {
    const delta = parseInt(form.get("delta"), 10);
    if (!delta) return;
    this.adminCall("points/adjust", { user_id: el.dataset.user, delta }, "Punkte angepasst.");
  }

  // ---------------------------------------------------------------- render

  render() {
    const focus = this.shadowRoot.activeElement;
    const focusKey = focus && focus.dataset ? focus.dataset.focus : null;
    let body;
    if (this.error) body = `<div class="page"><div class="card notice bad">${esc(this.error)}</div></div>`;
    else if (!this.overview) body = '<div class="page"><p class="muted center">Lädt …</p></div>';
    else if (this.view === "session" && this.session) body = this.renderSession();
    else if (this.view === "summary" && this.summary) body = this.renderSummary();
    else if (this.view === "rewards") body = this.renderRewards();
    else if (this.view === "admin") body = this.renderAdmin();
    else body = this.renderHome();
    const inSession = this.view === "session" && this.session;
    this.app.innerHTML = `${inSession ? "" : this.renderBar()}${body}${this.renderDialog()}`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
    if (focusKey) {
      const again = this.shadowRoot.querySelector(`[data-focus="${focusKey}"]`);
      if (again) again.focus();
    }
    const auto = this.shadowRoot.querySelector("[data-autofocus]");
    if (auto && !focusKey) auto.focus();
  }

  renderBar() {
    const tabs = [["home", "Lernen"], ["rewards", "Belohnungen"]];
    if (this.overview && this.overview.is_admin) tabs.push(["admin", "Eltern"]);
    const current = this.view === "summary" ? "home" : this.view;
    return `<header class="bar">
      <ha-menu-button></ha-menu-button>
      <h1>Vokabeln</h1>
      <nav>${tabs
        .map(
          ([view, label]) =>
            `<button class="tab${current === view ? " on" : ""}" data-act="nav" data-view="${view}">${label}</button>`,
        )
        .join("")}</nav>
    </header>`;
  }

  renderDialog() {
    if (!this.dialog) return "";
    return `<div class="scrim"><div class="dialog" role="alertdialog" aria-modal="true">
      <p>${esc(this.dialog.text)}</p>
      <div class="row end">
        <button class="btn ghost" data-act="dialogNo">Abbrechen</button>
        <button class="btn ${this.dialog.danger ? "danger" : "primary"}" data-act="dialogYes">${esc(this.dialog.yes)}</button>
      </div></div></div>`;
  }

  renderHome() {
    const { stats, lessons, history, name } = this.overview;
    const goalShare = Math.min(1, stats.today_correct / stats.daily_goal);
    const span = stats.level_next - stats.level_floor;
    const levelShare = Math.min(1, (stats.points_total - stats.level_floor) / span);
    let cta;
    if (!stats.words) {
      cta = `<div class="card notice">Hier gibt es noch keine Vokabeln. ${
        this.overview.is_admin ? "Lege unter „Eltern“ die erste Lektion an." : "Bitte deine Eltern, welche einzutragen."
      }</div>`;
    } else if (stats.due) {
      const waiting =
        stats.reviews && stats.new_today
          ? `${plural(stats.reviews, "Wiederholung", "Wiederholungen")} und ${plural(stats.new_today, "neues Wort", "neue Wörter")}`
          : stats.new_today
            ? `${plural(stats.new_today, "neues Wort wartet", "neue Wörter warten")} auf dich`
            : `${plural(stats.reviews, "Vokabel wartet", "Vokabeln warten")} auf dich`;
      cta = `<button class="btn primary big" data-act="start" data-mode="due">
        <span>Jetzt lernen</span><small>${waiting}</small></button>`;
    } else {
      cta = `<div class="card notice good"><strong>Für heute ist alles gelernt.</strong> Morgen geht es weiter.</div>
        ${stats.new ? `<button class="btn secondary big" data-act="start" data-mode="new"><span>Noch mehr neue Wörter</span><small>${plural(stats.new, "Wort hast", "Wörter hast")} du noch nicht gelernt</small></button>` : ""}
        ${stats.seen ? `<button class="btn ${stats.new ? "ghost wide" : "secondary big"}" data-act="start" data-mode="all"><span>Extra üben</span>${stats.new ? "" : "<small>bringt 2 Punkte pro Vokabel</small>"}</button>` : ""}`;
    }
    // Lessons in progress first; untouched ones can be opened on demand.
    const begun = lessons.filter((lesson) => lesson.due || lesson.new < lesson.words);
    const untouched = lessons.filter((lesson) => !begun.includes(lesson));
    const shown = this.allLessons || !begun.length ? lessons : begun;
    const lessonButton = (lesson) => {
      const mode = lesson.due ? "due" : lesson.new ? "new" : "all";
      const badge = lesson.due
        ? `<span class="badge">${lesson.due} fällig</span>`
        : lesson.new === lesson.words
          ? '<span class="badge calm">neu</span>'
          : lesson.new
            ? `<span class="badge calm">${lesson.new} neu</span>`
            : '<span class="badge calm">erledigt</span>';
      return `<button class="lesson" data-act="start" data-mode="${mode}" data-lesson="${lesson.id}">
        <span class="grow"><strong>${esc(lesson.name)}</strong>
          <span class="meter thin"><i style="width:${lesson.progress * 100}%"></i></span>
          <small class="muted">${plural(lesson.words, "Vokabel", "Vokabeln")} · ${lesson.mastered} sicher</small></span>
        ${badge}
      </button>`;
    };
    const maxDay = Math.max(stats.daily_goal, ...history.map((day) => day.correct));
    return `<main class="page">
      <section class="hero">
        <div>
          <p class="hello">Hallo ${esc(name)}!</p>
          <p class="level">Level ${stats.level} · ${levelName(stats.level)}</p>
          <div class="meter" role="progressbar" aria-label="Fortschritt zum nächsten Level" aria-valuenow="${Math.round(levelShare * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${levelShare * 100}%"></i></div>
          <p class="muted small">Noch ${stats.level_next - stats.points_total} Punkte bis Level ${stats.level + 1}</p>
        </div>
        <div class="ring${stats.goal_reached ? " done" : ""}" style="--share:${goalShare}" aria-label="Tagesziel: ${stats.today_correct} von ${stats.daily_goal}">
          <b>${stats.today_correct}</b><span>von ${stats.daily_goal}</span>
        </div>
      </section>
      <section class="stats">
        <div class="stat"><b>${stats.points}</b><span>Punkte</span></div>
        <div class="stat"><b>${stats.streak}</b><span>${stats.streak === 1 ? "Tag" : "Tage"} in Folge</span></div>
        <div class="stat"><b>${stats.mastered}</b><span>von ${stats.words} sicher gelernt</span></div>
      </section>
      ${cta}
      ${stats.hard ? '<button class="btn ghost wide" data-act="start" data-mode="hard">Schwierige Wörter üben</button>' : ""}
      ${
        lessons.length
          ? `<h2>Deine Lektionen</h2><div class="list">${shown.map(lessonButton).join("")}</div>
             ${
               shown.length < lessons.length
                 ? `<button class="btn ghost wide" data-act="allLessons">${plural(untouched.length, "weitere Lektion", "weitere Lektionen")} zeigen</button>`
                 : ""
             }`
          : ""
      }
      <h2>Deine Woche</h2>
      <div class="card week">${history
        .map(
          (day) => `<div class="day"><div class="col"><i class="${day.correct >= stats.daily_goal ? "full" : ""}" style="height:${(day.correct / maxDay) * 100}%"></i></div>
            <b>${day.correct}</b><span>${dayLabel(day.day)}</span></div>`,
        )
        .join("")}</div>
    </main>`;
  }

  renderSession() {
    const session = this.session;
    const feedback = session.feedback;
    const card = session.phase === "feedback" ? feedback.card : session.queue[0];
    const toForeign = card.direction === "de_en";
    const share = session.done / session.total;
    let area;
    if (session.phase === "intro") {
      const intro = card.intro;
      return `<main class="page session">
        <div class="row top">
          <button class="iconbtn" data-act="quit" aria-label="Runde beenden">${icon("cross")}</button>
          <div class="meter grow" role="progressbar" aria-label="Fortschritt" aria-valuenow="${session.done}" aria-valuemin="0" aria-valuemax="${session.total}"><i style="width:${share * 100}%"></i></div>
          <span class="count">${session.done}/${session.total}</span>
          <button class="iconbtn" data-act="sound" aria-label="${this.sound ? "Ton ausschalten" : "Ton einschalten"}">${icon(this.sound ? "speaker" : "mute")}</button>
        </div>
        <section class="question intro">
          <p class="muted">Neues Wort – präg es dir ein</p>
          <p class="word" lang="en">${esc(intro.en)}</p>
          <p class="meaning" lang="de">${esc(intro.de)}</p>
          ${intro.example ? `<p class="example" lang="en">${esc(intro.example)}</p>` : ""}
          ${this.speech.canSpeak ? `<button class="btn ghost" data-act="replay">${icon("speaker")} Anhören</button>` : ""}
        </section>
        <div class="answer">
          <button class="btn primary wide" data-act="introNext" data-autofocus>Weiter</button>
          <p class="center muted small">Gleich wirst du danach gefragt.</p>
        </div>
      </main>`;
    }
    if (session.phase === "feedback") {
      const extras = [];
      if (feedback.mastered) extras.push("Sicher gelernt! +20");
      if (feedback.goal_reached) extras.push(`Tagesziel geschafft! +${feedback.goal_bonus}`);
      area = `<div class="feedback ${feedback.correct ? "good" : "bad"}" aria-live="assertive">
        <div class="verdict">${icon(feedback.correct ? "check" : "cross")}<strong>${feedback.correct ? "Richtig!" : "Leider falsch"}</strong>
          ${feedback.points ? `<span class="plus">+${feedback.points}</span>` : ""}</div>
        ${
          feedback.correct
            ? `<p class="solution">${esc(feedback.expected)}</p>`
            : `<p class="muted small">Richtig ist</p><p class="solution">${esc(feedback.expected)}</p>
               ${feedback.heard ? `<p class="muted small">Deine Antwort: ${esc(feedback.heard)}${feedback.close ? " – fast!" : ""}</p>` : ""}
               ${feedback.repeat ? '<p class="muted small">Das Wort kommt gleich noch einmal.</p>' : ""}`
        }
        ${feedback.example ? `<p class="example" lang="en">${esc(feedback.example)}</p>` : ""}
        ${extras.map((text) => `<p class="extra">${text}</p>`).join("")}
        <button class="btn primary wide" data-act="next" data-autofocus>${session.queue.length ? "Weiter" : "Fertig"}</button>
      </div>`;
    } else if (session.phase === "misheard") {
      area = `<div class="answer">
        <p class="center">Ich habe <strong>„${esc(session.heard)}“</strong> verstanden.</p>
        <button class="btn primary wide" data-act="retry">${icon("mic")} Nochmal sprechen</button>
        <button class="btn secondary wide" data-act="typing">${icon("keyboard")} Lieber tippen</button>
        <button class="btn ghost wide" data-act="acceptHeard">Das habe ich gesagt</button>
      </div>`;
    } else if (session.typing) {
      area = `<form class="answer" data-submit="answer">
        <label class="small muted" for="answer">Deine Antwort auf ${toForeign ? "Englisch" : "Deutsch"}</label>
        <input id="answer" name="answer" type="text" data-focus="answer" data-autofocus autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done" ${session.phase === "checking" ? "disabled" : ""}>
        ${session.hint ? `<p class="hint">${esc(session.hint)}</p>` : ""}
        <button class="btn primary wide" type="submit" ${session.phase === "checking" ? "disabled" : ""}>Prüfen</button>
        <div class="row between">
          ${this.canListen ? `<button class="btn ghost" type="button" data-act="speaking">${icon("mic")} Sprechen</button>` : "<span></span>"}
          <button class="btn ghost" type="button" data-act="dontKnow">Weiß ich nicht</button>
        </div>
        ${!this.canListen && this.speech.config.stt_entity ? `<p class="hint">${esc(this.speech.listenProblem)}</p>` : ""}
      </form>`;
    } else {
      const listening = session.phase === "listening";
      const checking = session.phase === "checking";
      area = `<div class="answer">
        <button class="mic${listening ? " live" : ""}" data-act="mic" ${checking ? "disabled" : ""} aria-label="${listening ? "Aufnahme beenden" : "Antwort sprechen"}">${icon(listening ? "stop" : "mic")}</button>
        <p class="center status" aria-live="polite">${
          listening ? "Ich höre zu …" : checking ? "Moment …" : `Tippe und sag es auf ${toForeign ? "Englisch" : "Deutsch"}`
        }</p>
        ${session.hint ? `<p class="hint">${esc(session.hint)}</p>` : ""}
        <div class="row between">
          <button class="btn ghost" data-act="typing">${icon("keyboard")} Tippen</button>
          <button class="btn ghost" data-act="dontKnow">Weiß ich nicht</button>
        </div>
      </div>`;
    }
    return `<main class="page session">
      <div class="row top">
        <button class="iconbtn" data-act="quit" aria-label="Runde beenden">${icon("cross")}</button>
        <div class="meter grow" role="progressbar" aria-label="Fortschritt" aria-valuenow="${session.done}" aria-valuemin="0" aria-valuemax="${session.total}"><i style="width:${share * 100}%"></i></div>
        <span class="count">${session.done}/${session.total}</span>
        <button class="iconbtn" data-act="sound" aria-label="${this.sound ? "Ton ausschalten" : "Ton einschalten"}">${icon(this.sound ? "speaker" : "mute")}</button>
      </div>
      <section class="question">
        <p class="muted">Was heißt auf ${toForeign ? "Englisch" : "Deutsch"}${card.repeat ? " – zweiter Versuch" : ""}</p>
        <p class="word" lang="${toForeign ? "de" : "en"}">${esc(card.prompt)}</p>
        ${this.speech.canSpeak ? `<button class="btn ghost" data-act="replay">${icon("speaker")} Anhören</button>` : ""}
      </section>
      ${area}
      <p class="center muted small">${session.points} Punkte in dieser Runde</p>
    </main>`;
  }

  renderSummary() {
    const summary = this.summary;
    const stats = summary.stats;
    const headline = !summary.complete
      ? "Runde beendet"
      : summary.perfect
        ? "Perfekt! Alles richtig."
        : summary.wrong <= summary.correct
          ? "Gut gemacht!"
          : "Geschafft – dranbleiben lohnt sich.";
    return `<main class="page summary">
      <section class="card result">
        <h2>${headline}</h2>
        <p class="points">+${summary.points}<span> Punkte</span></p>
        ${summary.bonus ? `<p class="extra">${summary.perfect ? "Fehlerfrei" : "Runde geschafft"}: +${summary.bonus} Bonus</p>` : ""}
        <div class="stats">
          <div class="stat good"><b>${summary.correct}</b><span>auf Anhieb richtig</span></div>
          <div class="stat bad"><b>${summary.wrong}</b><span>noch üben</span></div>
          <div class="stat"><b>${stats.streak}</b><span>${stats.streak === 1 ? "Tag" : "Tage"} in Folge</span></div>
        </div>
        <p class="muted">${
          stats.goal_reached
            ? "Tagesziel erreicht."
            : `Noch ${plural(Math.max(0, stats.daily_goal - stats.today_correct), "richtige Antwort", "richtige Antworten")} bis zum Tagesziel.`
        }</p>
      </section>
      ${stats.due ? `<button class="btn primary big" data-act="start" data-mode="due"><span>Weiterlernen</span><small>${plural(stats.due, "Vokabel wartet", "Vokabeln warten")} heute noch</small></button>` : ""}
      <button class="btn ${stats.due ? "ghost" : "primary"} wide" data-act="nav" data-view="home">Zur Übersicht</button>
    </main>`;
  }

  renderRewards() {
    const { stats, rewards, redemptions } = this.overview;
    const status = { pending: "wartet auf Bestätigung", fulfilled: "eingelöst", rejected: "abgelehnt, Punkte zurück" };
    return `<main class="page">
      <section class="hero"><div><p class="hello">${stats.points} Punkte</p><p class="muted">Sammle Punkte beim Lernen und tausche sie ein.</p></div></section>
      ${
        rewards.length
          ? `<div class="list">${rewards
              .map(
                (reward) => `<div class="card reward">
                  <span class="emoji" aria-hidden="true">${esc(reward.icon || "🎁")}</span>
                  <span class="grow"><strong>${esc(reward.name)}</strong>
                    <small class="muted">${reward.cost} Punkte${reward.affordable ? "" : ` · noch ${reward.cost - stats.points} sammeln`}</small>
                    ${reward.affordable ? "" : `<span class="meter thin"><i style="width:${(stats.points / reward.cost) * 100}%"></i></span>`}</span>
                  <button class="btn primary" data-act="redeem" data-id="${reward.id}" ${reward.affordable ? "" : "disabled"}>Einlösen</button>
                </div>`,
              )
              .join("")}</div>`
          : '<div class="card notice">Es gibt noch keine Belohnungen. Deine Eltern können welche anlegen.</div>'
      }
      ${
        redemptions.length
          ? `<h2>Eingelöst</h2><div class="card rows">${redemptions
              .map(
                (row) => `<div class="line"><span class="grow">${esc(row.icon)} ${esc(row.name)}<small class="muted"> · ${dateLabel(row.time)}</small></span>
                  <span class="badge ${row.status === "pending" ? "" : "calm"}">${status[row.status]}</span></div>`,
              )
              .join("")}</div>`
          : ""
      }
    </main>`;
  }

  renderAdmin() {
    if (!this.admin) return '<div class="page"><p class="muted center">Lädt …</p></div>';
    const tabs = [["lessons", "Lektionen"], ["progress", "Lernstand"], ["rewards", "Belohnungen"], ["settings", "Einstellungen"]];
    const pending = this.admin.redemptions.filter((row) => row.status === "pending").length;
    let body;
    if (this.adminTab === "progress") body = this.renderAdminProgress();
    else if (this.adminTab === "rewards") body = this.renderAdminRewards();
    else if (this.adminTab === "settings") body = this.renderAdminSettings();
    else body = this.openLesson ? this.renderAdminLesson() : this.renderAdminLessons();
    return `<main class="page wide-page">
      <div class="subtabs">${tabs
        .map(
          ([tab, label]) =>
            `<button class="chip${this.adminTab === tab ? " on" : ""}" data-act="adminTab" data-tab="${tab}">${label}${
              tab === "rewards" && pending ? ` <span class="dot">${pending}</span>` : ""
            }</button>`,
        )
        .join("")}</div>
      ${body}
    </main>`;
  }

  renderAdminLessons() {
    const lessons = this.admin.lessons;
    return `<form class="card inline" data-submit="newLesson">
        <label class="grow"><span class="small muted">Neue Lektion</span>
          <input name="name" type="text" data-focus="newLesson" placeholder="z. B. Unit 3 – At school" autocomplete="off"></label>
        <button class="btn primary" type="submit">${icon("plus")} Anlegen</button>
      </form>
      <div class="card notice">Vokabeln aus dem Heft: Foto an Claude schicken – die Wörter landen dann direkt hier in einer Lektion.</div>
      ${
        lessons.length
          ? `<div class="list">${lessons
              .map(
                (lesson) => `<div class="card lessonrow">
                  <button class="grow link" data-act="openLesson" data-id="${lesson.id}">
                    <strong>${esc(lesson.name)}</strong>
                    <small class="muted">${plural(lesson.words.length, "Vokabel", "Vokabeln")} · angelegt ${dateLabel(lesson.created)}</small></button>
                  <label class="switch"><input type="checkbox" data-change="lessonActive" data-id="${lesson.id}" ${lesson.active ? "checked" : ""}><i></i><span>${lesson.active ? "wird abgefragt" : "pausiert"}</span></label>
                </div>`,
              )
              .join("")}</div>`
          : '<p class="muted center">Noch keine Lektion vorhanden.</p>'
      }`;
  }

  renderAdminLesson() {
    const lesson = this.admin.lessons.find((item) => item.id === this.openLesson);
    if (!lesson) {
      this.openLesson = null;
      return this.renderAdminLessons();
    }
    return `<div class="row">
        <button class="btn ghost" data-act="closeLesson">${icon("back")} Alle Lektionen</button>
      </div>
      <div class="card inline">
        <label class="grow"><span class="small muted">Name der Lektion</span>
          <input type="text" value="${esc(lesson.name)}" data-change="lessonName" data-id="${lesson.id}" data-focus="lessonName"></label>
        <label class="switch"><input type="checkbox" data-change="lessonActive" data-id="${lesson.id}" ${lesson.active ? "checked" : ""}><i></i><span>${lesson.active ? "wird abgefragt" : "pausiert"}</span></label>
      </div>
      <div class="card">
        <div class="word head"><span>Deutsch</span><span>Englisch</span><span></span></div>
        ${lesson.words
          .map(
            (word) => `<div class="word">
              <input name="de" type="text" value="${esc(word.de)}" aria-label="Deutsch" data-change="word" data-id="${word.id}" data-lesson="${lesson.id}" data-focus="de-${word.id}">
              <input name="en" type="text" value="${esc(word.en)}" aria-label="Englisch" lang="en" autocapitalize="off" data-change="word" data-id="${word.id}" data-lesson="${lesson.id}" data-focus="en-${word.id}">
              <button class="iconbtn" data-act="deleteWord" data-id="${word.id}" aria-label="${esc(word.de)} löschen">${icon("trash")}</button>
              <input name="example" class="sentence" type="text" value="${esc(word.example)}" placeholder="Beispielsatz (optional)" aria-label="Beispielsatz zu ${esc(word.de)}" lang="en" data-change="word" data-id="${word.id}" data-lesson="${lesson.id}" data-focus="ex-${word.id}">
            </div>`,
          )
          .join("")}
        <form class="word add" data-submit="addWord">
          <input name="de" type="text" placeholder="deutsch" aria-label="Neues Wort auf Deutsch" data-focus="add-de" autocomplete="off">
          <input name="en" type="text" placeholder="englisch" aria-label="Neues Wort auf Englisch" lang="en" autocapitalize="off" data-focus="add-en" autocomplete="off">
          <button class="iconbtn solid" type="submit" aria-label="Vokabel hinzufügen">${icon("plus")}</button>
          <input name="example" class="sentence" type="text" placeholder="Beispielsatz (optional)" aria-label="Beispielsatz zum neuen Wort" lang="en" data-focus="add-ex" autocomplete="off">
        </form>
        <p class="muted small">Mehrere richtige Antworten mit Semikolon trennen, z. B. „colour; color“. Zusätze in Klammern werden nicht verlangt: „(to) go“.</p>
      </div>
      <form class="card" data-submit="bulk">
        <label><span class="small muted">Mehrere auf einmal – je Zeile „deutsch = englisch“, auf Wunsch mit „= Beispielsatz“</span>
          <textarea name="text" rows="5" data-focus="bulk" placeholder="das Haus = house = This is my house.&#10;gehen = (to) go" spellcheck="false"></textarea></label>
        <button class="btn secondary" type="submit">Alle hinzufügen</button>
      </form>
      <button class="btn ghost danger-text" data-act="deleteLesson" data-id="${lesson.id}">${icon("trash")} Lektion löschen</button>`;
  }

  renderAdminProgress() {
    const learners = this.admin.learners;
    if (!learners.length) {
      return '<div class="card notice">Noch hat niemand gelernt. Sobald die erste Runde gespielt ist, erscheint hier der Lernstand.</div>';
    }
    return learners
      .map((learner) => {
        const stats = learner.stats;
        const maxDay = Math.max(stats.daily_goal, ...learner.history.map((day) => day.correct + day.wrong));
        return `<section class="card learner">
          <h2>${esc(learner.name)} <small class="muted">Level ${stats.level}</small></h2>
          <div class="stats">
            <div class="stat"><b>${stats.today_correct}/${stats.daily_goal}</b><span>heute richtig</span></div>
            <div class="stat"><b>${stats.streak}</b><span>${stats.streak === 1 ? "Tag" : "Tage"} in Folge</span></div>
            <div class="stat"><b>${stats.due}</b><span>heute fällig</span></div>
            <div class="stat"><b>${stats.seen}/${stats.words}</b><span>begonnen</span></div>
            <div class="stat"><b>${stats.mastered}/${stats.words}</b><span>sicher gelernt</span></div>
            <div class="stat"><b>${stats.points}</b><span>Punkte</span></div>
          </div>
          <h3>Letzte 14 Tage</h3>
          <div class="week tall">${learner.history
            .map(
              (day) => `<div class="day" title="${dateLabel(day.day)}: ${day.correct} richtig, ${day.wrong} falsch">
                <div class="col"><i class="wrong" style="height:${((day.correct + day.wrong) / maxDay) * 100}%"></i><i class="${day.correct >= stats.daily_goal ? "full" : ""}" style="height:${(day.correct / maxDay) * 100}%"></i></div>
                <b>${day.correct || ""}</b><span>${dayLabel(day.day)}</span></div>`,
            )
            .join("")}</div>
          <p class="muted small">Balken: richtige Antworten, heller darüber die falschen. Kräftige Farbe = Tagesziel erreicht.</p>
          <h3>Lektionen</h3>
          <div class="rows">${learner.lessons
            .map(
              (lesson) => `<div class="line"><span class="grow">${esc(lesson.name)}${lesson.active ? "" : ' <small class="muted">(pausiert)</small>'}
                <span class="meter thin"><i style="width:${lesson.progress * 100}%"></i></span></span>
                <small class="muted">${lesson.mastered}/${lesson.words} sicher</small></div>`,
            )
            .join("")}</div>
          ${
            learner.hardest.length
              ? `<h3>Schwierige Wörter</h3><div class="rows">${learner.hardest
                  .map(
                    (word) => `<div class="line"><span class="grow">${esc(word.de)} – <span lang="en">${esc(word.en)}</span></span>
                      <small class="muted">${word.wrong}× falsch, ${word.correct}× richtig</small></div>`,
                  )
                  .join("")}</div>`
              : ""
          }
          <form class="inline" data-submit="points" data-user="${learner.user_id}">
            <label class="grow"><span class="small muted">Punkte schenken oder abziehen (z. B. 50 oder -20)</span>
              <input name="delta" type="number" step="1" data-focus="points-${learner.user_id}"></label>
            <button class="btn secondary" type="submit">Anwenden</button>
          </form>
        </section>`;
      })
      .join("");
  }

  renderAdminRewards() {
    const { rewards, redemptions } = this.admin;
    const pending = redemptions.filter((row) => row.status === "pending");
    const past = redemptions.filter((row) => row.status !== "pending").slice(0, 15);
    const rewardForm = (reward) => `<form class="rewardform" data-submit="reward" ${reward ? `data-id="${reward.id}"` : ""}>
        <input name="icon" type="text" class="emojiinput" maxlength="4" value="${esc(reward ? reward.icon : "")}" placeholder="🎁" aria-label="Symbol" data-focus="r-icon-${reward ? reward.id : "new"}">
        <input name="name" type="text" class="grow" value="${esc(reward ? reward.name : "")}" placeholder="Neue Belohnung, z. B. Filmabend" aria-label="Name" data-focus="r-name-${reward ? reward.id : "new"}">
        <input name="cost" type="number" min="1" step="1" class="cost" value="${reward ? reward.cost : ""}" placeholder="Punkte" aria-label="Punkte" data-focus="r-cost-${reward ? reward.id : "new"}">
        <button class="btn ${reward ? "ghost" : "primary"}" type="submit">${reward ? "Speichern" : "Anlegen"}</button>
        ${reward ? `<button class="iconbtn" type="button" data-act="deleteReward" data-id="${reward.id}" aria-label="${esc(reward.name)} löschen">${icon("trash")}</button>` : ""}
      </form>`;
    return `${
      pending.length
        ? `<section class="card"><h2>Wartet auf dich</h2><div class="rows">${pending
            .map(
              (row) => `<div class="line wrap"><span class="grow"><strong>${esc(row.icon)} ${esc(row.name)}</strong>
                <small class="muted">${esc(row.user_name)} · ${row.cost} Punkte · ${dateLabel(row.time)}</small></span>
                <button class="btn primary" data-act="resolve" data-id="${row.id}" data-status="fulfilled">Erledigt</button>
                <button class="btn ghost" data-act="resolve" data-id="${row.id}" data-status="rejected">Ablehnen</button></div>`,
            )
            .join("")}</div></section>`
        : ""
    }
      <section class="card"><h2>Belohnungen</h2>
        ${rewards.map(rewardForm).join("")}
        ${rewardForm(null)}
        <p class="muted small">Zur Orientierung: Eine Runde mit 10 Vokabeln bringt rund 100 Punkte, das Tagesziel 35 bis 65 Punkte extra.</p>
      </section>
      ${
        past.length
          ? `<section class="card"><h2>Verlauf</h2><div class="rows">${past
              .map(
                (row) => `<div class="line"><span class="grow">${esc(row.icon)} ${esc(row.name)} <small class="muted">· ${esc(row.user_name)} · ${dateLabel(row.time)}</small></span>
                  <small class="muted">${row.status === "fulfilled" ? "erledigt" : "abgelehnt"}</small></div>`,
              )
              .join("")}</div></section>`
          : ""
      }`;
  }

  renderAdminSettings() {
    const settings = this.admin.settings;
    const speech = this.overview.speech;
    const directions = [["mixed", "Gemischt (beide Richtungen)"], ["de_en", "Deutsch → Englisch"], ["en_de", "Englisch → Deutsch"]];
    return `<form class="card stack" data-submit="settings">
        <label><span>Tagesziel (richtige Antworten pro Tag)</span>
          <input name="daily_goal" type="number" min="1" max="200" value="${settings.daily_goal}" data-focus="goal"></label>
        <label><span>Vokabeln pro Runde</span>
          <input name="session_size" type="number" min="3" max="50" value="${settings.session_size}" data-focus="size"></label>
        <label><span>Neue Wörter pro Tag</span>
          <input name="new_per_day" type="number" min="0" max="100" value="${settings.new_per_day}" data-focus="newPerDay"></label>
        <p class="muted small">Wiederholungen kommen immer zuerst. Reichen sie für das Tagesziel nicht aus, kommen so viele neue Wörter dazu, dass es erreichbar ist.</p>
        <label><span>Abfragerichtung</span>
          <select name="direction" data-focus="direction">${directions
            .map(([value, label]) => `<option value="${value}" ${settings.direction === value ? "selected" : ""}>${label}</option>`)
            .join("")}</select></label>
        <label class="check"><input name="speak_examples" type="checkbox" ${settings.speak_examples ? "checked" : ""} data-focus="speakExamples">
          <span>Beispielsätze vorlesen</span></label>
        <button class="btn primary" type="submit">Speichern</button>
      </form>
      <div class="card stack">
        <h2>So wird wiederholt</h2>
        <p class="muted small">Nach jeder richtigen Antwort an einem fälligen Tag wächst der Abstand bis zur nächsten Abfrage: 1, 2, 4 und 7 Tage. Nach der fünften richtigen Antwort in Folge gilt das Wort als sicher gelernt und kommt nur noch nach 14, 30, 60 und zuletzt alle 120 Tage. Eine falsche Antwort setzt es an den Anfang zurück.</p>
      </div>
      <div class="card stack">
        <h2>Sprache</h2>
        <p>Spracherkennung: ${speech.stt_entity ? esc(speech.stt_entity) : "nicht eingerichtet – Antworten werden getippt"}</p>
        <p>Sprachausgabe: ${speech.tts_entity ? esc(speech.tts_entity) : "Stimme des Geräts"}</p>
        <p class="muted small">Ändern unter Einstellungen → Geräte &amp; Dienste → Vokabeltrainer → Konfigurieren. Das Mikrofon funktioniert nur über eine https-Adresse.</p>
        <p class="muted small">Version ${esc(this.overview.version)}</p>
      </div>`;
  }
}

if (!customElements.get("vokabeltrainer-panel")) {
  customElements.define("vokabeltrainer-panel", VokabeltrainerPanel);
}
