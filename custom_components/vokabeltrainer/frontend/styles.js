export const STYLES = `
:host {
  --vt-accent: var(--primary-color, #3f6ae0);
  --vt-on-accent: var(--text-primary-color, #fff);
  --vt-bg: var(--primary-background-color, #f4f5f8);
  --vt-card: var(--card-background-color, #fff);
  --vt-text: var(--primary-text-color, #1c1f26);
  --vt-muted: var(--secondary-text-color, #667085);
  --vt-line: var(--divider-color, rgba(120, 130, 150, 0.25));
  --vt-good: var(--success-color, #1f9d57);
  --vt-bad: var(--error-color, #d64545);
  --vt-gold: #e69a00;
  --vt-soft: color-mix(in srgb, var(--vt-accent) 12%, transparent);
  display: block;
  height: 100%;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  background: var(--vt-bg);
  color: var(--vt-text);
  font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif));
  font-size: 16px;
  line-height: 1.45;
  -webkit-text-size-adjust: 100%;
}
* { box-sizing: border-box; }
h1, h2, h3, p { margin: 0; }
h2 { font-size: 1.05rem; font-weight: 600; margin-top: 8px; }
h3 { font-size: 0.82rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: var(--vt-muted); margin-top: 18px; }
button, input, select, textarea { font: inherit; color: inherit; }
button { cursor: pointer; -webkit-tap-highlight-color: transparent; touch-action: manipulation; }
button:disabled { cursor: default; opacity: 0.45; }
:focus-visible { outline: 3px solid color-mix(in srgb, var(--vt-accent) 55%, transparent); outline-offset: 2px; }
.icon { width: 1.35em; height: 1.35em; flex: none; }
.muted { color: var(--vt-muted); }
.small, small { font-size: 0.85rem; }
.center { text-align: center; }
.grow { flex: 1; min-width: 0; }

.bar {
  position: sticky; top: 0; z-index: 5;
  display: flex; align-items: center; gap: 4px;
  min-height: 56px; padding: 0 12px 0 4px;
  padding-top: env(safe-area-inset-top);
  background: var(--app-header-background-color, var(--vt-card));
  color: var(--app-header-text-color, var(--vt-text));
  border-bottom: 1px solid var(--vt-line);
}
.bar h1 { font-size: 1.15rem; font-weight: 500; margin-left: 12px; flex: 1; }
ha-menu-button + h1 { margin-left: 4px; }
.bar nav { display: flex; gap: 2px; }
.tab {
  border: 0; background: none; padding: 8px 12px; min-height: 44px; border-radius: 999px;
  color: inherit; opacity: 0.75; font-weight: 500;
}
.tab.on { opacity: 1; background: color-mix(in srgb, currentColor 14%, transparent); }

.page {
  max-width: 600px; margin: 0 auto;
  padding: 20px 16px calc(32px + env(safe-area-inset-bottom));
  display: flex; flex-direction: column; gap: 14px;
}
.wide-page { max-width: 820px; }

.card {
  background: var(--vt-card); border-radius: 18px; padding: 16px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
  display: flex; flex-direction: column; gap: 10px;
}
.notice { background: var(--vt-soft); box-shadow: none; display: block; }
.notice.good { background: color-mix(in srgb, var(--vt-good) 14%, transparent); }
.notice.bad { background: color-mix(in srgb, var(--vt-bad) 14%, transparent); }

.row { display: flex; align-items: center; gap: 10px; }
.row.end { justify-content: flex-end; }
.row.between { justify-content: space-between; }
.stack { gap: 14px; }
.inline { display: flex; flex-direction: row; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.list { display: flex; flex-direction: column; gap: 10px; }

label { display: flex; flex-direction: column; gap: 4px; }
input[type="text"], input[type="number"], select, textarea {
  width: 100%; min-height: 46px; padding: 10px 12px;
  border: 1.5px solid var(--vt-line); border-radius: 12px;
  background: var(--vt-bg); color: var(--vt-text);
}
textarea { resize: vertical; line-height: 1.5; }
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--vt-accent); }

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  min-height: 46px; padding: 10px 18px; border-radius: 14px;
  border: 1.5px solid transparent; font-weight: 600; background: none; text-align: center;
}
.btn.primary { background: var(--vt-accent); color: var(--vt-on-accent); }
.btn.secondary { background: var(--vt-soft); color: var(--vt-accent); }
.btn.ghost { color: var(--vt-accent); padding-inline: 10px; }
.btn.danger { background: var(--vt-bad); color: #fff; }
.btn.danger-text { color: var(--vt-bad); align-self: flex-start; }
.btn.wide { width: 100%; }
.btn.big { width: 100%; flex-direction: column; gap: 2px; padding: 16px; border-radius: 20px; font-size: 1.2rem; }
.btn.big small { font-weight: 400; opacity: 0.9; }
.btn:active:not(:disabled) { transform: scale(0.98); }
.iconbtn {
  width: 44px; height: 44px; flex: none; border: 0; border-radius: 50%;
  background: none; display: grid; place-items: center; color: var(--vt-muted);
}
.iconbtn.solid { background: var(--vt-accent); color: var(--vt-on-accent); }
.link { border: 0; background: none; text-align: left; padding: 0; display: flex; flex-direction: column; gap: 2px; }

.hero { display: flex; align-items: center; gap: 16px; }
.hero > div:first-child { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.hello { font-size: 1.6rem; font-weight: 700; letter-spacing: -0.01em; }
.level { font-weight: 600; color: var(--vt-accent); }

.meter { display: block; height: 10px; border-radius: 99px; background: var(--vt-line); overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 99px; background: var(--vt-accent); transition: width 0.4s ease; }
.meter.thin { height: 6px; margin: 6px 0 2px; }

.ring {
  --share: 0;
  width: 104px; height: 104px; flex: none; border-radius: 50%;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  background:
    radial-gradient(closest-side, var(--vt-bg) 80%, transparent 81%),
    conic-gradient(var(--vt-gold) calc(var(--share) * 1turn), var(--vt-line) 0);
}
.ring.done { background: radial-gradient(closest-side, var(--vt-bg) 80%, transparent 81%), conic-gradient(var(--vt-good) 1turn, var(--vt-good) 0); }
.ring b { font-size: 1.7rem; line-height: 1; font-variant-numeric: tabular-nums; }
.ring span { font-size: 0.8rem; color: var(--vt-muted); }

.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(92px, 1fr)); gap: 10px; }
.stat { background: var(--vt-card); border-radius: 16px; padding: 12px 8px; text-align: center; display: flex; flex-direction: column; gap: 2px; }
.card .stat { background: var(--vt-bg); }
.stat b { font-size: 1.45rem; line-height: 1.1; font-variant-numeric: tabular-nums; }
.stat span { font-size: 0.8rem; color: var(--vt-muted); }
.stat.good b { color: var(--vt-good); }
.stat.bad b { color: var(--vt-bad); }

.lesson {
  display: flex; align-items: center; gap: 12px; width: 100%; text-align: left;
  background: var(--vt-card); border: 0; border-radius: 16px; padding: 14px 16px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}
.lesson .grow { display: flex; flex-direction: column; }
.badge {
  flex: none; padding: 4px 10px; border-radius: 99px; font-size: 0.8rem; font-weight: 600;
  background: color-mix(in srgb, var(--vt-gold) 22%, transparent); color: var(--vt-text);
}
.badge.calm { background: var(--vt-line); color: var(--vt-muted); font-weight: 500; }

.week { flex-direction: row; align-items: flex-end; gap: 6px; display: flex; }
.day { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 2px; min-width: 0; }
.day .col { position: relative; width: 100%; max-width: 30px; height: 64px; border-radius: 8px; background: var(--vt-bg); overflow: hidden; }
.week.tall .day .col { height: 84px; }
.day .col i { position: absolute; left: 0; right: 0; bottom: 0; border-radius: 8px 8px 0 0; background: color-mix(in srgb, var(--vt-accent) 55%, transparent); }
.day .col i.full { background: var(--vt-good); }
.day .col i.wrong { background: color-mix(in srgb, var(--vt-bad) 30%, transparent); }
.day b { font-size: 0.8rem; min-height: 1.2em; font-variant-numeric: tabular-nums; }
.day span { font-size: 0.72rem; color: var(--vt-muted); }

.session { min-height: 100%; padding-top: calc(12px + env(safe-area-inset-top)); gap: 18px; }
.row.top { gap: 8px; }
.count { font-variant-numeric: tabular-nums; color: var(--vt-muted); font-size: 0.9rem; }
.question {
  background: var(--vt-card); border-radius: 24px; padding: 28px 18px 16px;
  display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}
.word { font-size: clamp(1.9rem, 9vw, 2.8rem); font-weight: 700; line-height: 1.15; overflow-wrap: anywhere; }
.answer { display: flex; flex-direction: column; gap: 12px; align-items: stretch; }
.answer input { font-size: 1.3rem; min-height: 58px; text-align: center; background: var(--vt-card); }
.mic {
  --level: 0;
  align-self: center; width: 116px; height: 116px; border-radius: 50%; border: 0;
  background: var(--vt-accent); color: var(--vt-on-accent);
  display: grid; place-items: center; margin: 6px 0;
  box-shadow: 0 0 0 calc(6px + var(--level) * 26px) var(--vt-soft);
  transition: box-shadow 0.08s linear, background 0.2s;
}
.mic .icon { width: 48px; height: 48px; }
.mic.live { background: var(--vt-bad); }
.status { font-weight: 500; }
.hint { background: color-mix(in srgb, var(--vt-gold) 18%, transparent); border-radius: 12px; padding: 10px 12px; font-size: 0.92rem; }

.feedback { border-radius: 24px; padding: 18px; display: flex; flex-direction: column; gap: 8px; text-align: center; }
.feedback.good { background: color-mix(in srgb, var(--vt-good) 16%, var(--vt-card)); }
.feedback.bad { background: color-mix(in srgb, var(--vt-bad) 14%, var(--vt-card)); }
.verdict { display: flex; align-items: center; justify-content: center; gap: 8px; font-size: 1.25rem; }
.feedback.good .verdict { color: var(--vt-good); }
.feedback.bad .verdict { color: var(--vt-bad); }
.plus { background: var(--vt-gold); color: #fff; border-radius: 99px; padding: 2px 10px; font-size: 0.95rem; font-weight: 700; }
.solution { font-size: 1.7rem; font-weight: 700; overflow-wrap: anywhere; }
.meaning { font-size: 1.3rem; font-weight: 600; overflow-wrap: anywhere; }
.example { font-style: italic; color: var(--vt-muted); overflow-wrap: anywhere; }
.example::before { content: "„"; }
.example::after { content: "“"; }
.card .word .sentence { grid-column: 1 / -1; font-size: 0.88rem; padding-block: 6px; margin-bottom: 6px; }
.check { flex-direction: row; align-items: center; gap: 10px; cursor: pointer; }
.check input { width: 22px; height: 22px; flex: none; accent-color: var(--vt-accent); }
.extra { font-weight: 600; color: var(--vt-gold); }
.feedback .btn { margin-top: 8px; }

.result { align-items: center; text-align: center; gap: 12px; padding: 24px 16px; }
.result h2 { font-size: 1.4rem; margin: 0; }
.result .stats { width: 100%; }
.points { font-size: 3rem; font-weight: 800; line-height: 1; color: var(--vt-gold); font-variant-numeric: tabular-nums; }
.points span { font-size: 1rem; font-weight: 600; }

.reward { flex-direction: row; align-items: center; gap: 12px; }
.reward .grow { display: flex; flex-direction: column; }
.emoji { font-size: 2rem; line-height: 1; width: 44px; text-align: center; flex: none; }
.rows { display: flex; flex-direction: column; }
.line { display: flex; align-items: center; gap: 10px; padding: 10px 0; border-top: 1px solid var(--vt-line); }
.line:first-child { border-top: 0; }
.line.wrap { flex-wrap: wrap; }
.line .grow { display: block; }

.subtabs { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: none; }
.chip { flex: none; border: 1.5px solid var(--vt-line); background: none; border-radius: 99px; padding: 8px 14px; min-height: 42px; font-weight: 500; }
.chip.on { background: var(--vt-accent); border-color: var(--vt-accent); color: var(--vt-on-accent); }
.dot { background: var(--vt-bad); color: #fff; border-radius: 99px; padding: 0 7px; font-size: 0.78rem; margin-left: 4px; }
.lessonrow { flex-direction: row; align-items: center; gap: 12px; flex-wrap: wrap; }
.switch { flex-direction: row; align-items: center; gap: 8px; cursor: pointer; font-size: 0.88rem; color: var(--vt-muted); }
.switch input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.switch i { width: 44px; height: 26px; border-radius: 99px; background: var(--vt-line); position: relative; transition: background 0.2s; flex: none; }
.switch i::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,0.3); transition: transform 0.2s; }
.switch input:checked + i { background: var(--vt-good); }
.switch input:checked + i::after { transform: translateX(18px); }
.switch input:focus-visible + i { outline: 3px solid color-mix(in srgb, var(--vt-accent) 55%, transparent); outline-offset: 2px; }
.word.head, .card .word { display: grid; grid-template-columns: 1fr 1fr 44px; gap: 8px; align-items: center; font-size: 1rem; font-weight: 400; }
.word.head { font-size: 0.8rem; color: var(--vt-muted); font-weight: 600; }
.word.add { padding-top: 10px; border-top: 1px solid var(--vt-line); }
.rewardform { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 8px 0; border-top: 1px solid var(--vt-line); }
.rewardform:first-of-type { border-top: 0; }
.rewardform .emojiinput { width: 58px; text-align: center; flex: none; }
.rewardform .cost { width: 96px; flex: none; }
.rewardform .grow { min-width: 150px; flex: 1 1 60%; }
.learner h2 { font-size: 1.25rem; margin: 0; }

.scrim { position: fixed; inset: 0; z-index: 20; background: rgba(0, 0, 0, 0.45); display: grid; place-items: center; padding: 20px; }
.dialog { background: var(--vt-card); border-radius: 20px; padding: 20px; max-width: 380px; width: 100%; display: flex; flex-direction: column; gap: 18px; font-size: 1.05rem; }
.toast {
  position: fixed; left: 50%; bottom: calc(20px + env(safe-area-inset-bottom)); z-index: 30;
  transform: translate(-50%, 20px); opacity: 0; pointer-events: none;
  background: #23262d; color: #fff; padding: 12px 18px; border-radius: 14px;
  max-width: calc(100% - 32px); text-align: center; transition: opacity 0.2s, transform 0.2s;
}
.toast.show { opacity: 1; transform: translate(-50%, 0); }
.toast.bad { background: var(--vt-bad); }

@media (max-width: 480px) {
  .bar h1 { display: none; }
  .bar nav { flex: 1; justify-content: flex-end; }
  .hello { font-size: 1.4rem; }
  .ring { width: 92px; height: 92px; }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; }
}
`;
