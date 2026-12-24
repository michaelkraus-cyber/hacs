// Speech input and output for the Vokabeltrainer panel.
// Speaking uses a Home Assistant TTS entity, listening an STT entity.

const TARGET_RATE = 16000;

export class Speech {
  constructor() {
    this.hass = null;
    this.config = {};
    this.ctx = null;
    this.cache = new Map();
    this.playing = null;
    this.recording = null;
    this.playToken = 0;
  }

  get canSpeak() {
    return Boolean(this.config.tts_entity) || "speechSynthesis" in window;
  }

  // Why listening is impossible, or null if it should work.
  get listenProblem() {
    if (!this.config.stt_entity) return "Es ist keine Spracherkennung eingerichtet.";
    if (!window.isSecureContext) {
      return "Das Mikrofon geht nur über die sichere Adresse (https).";
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return "Diese App gibt das Mikrofon nicht frei.";
    }
    return null;
  }

  // Must be called from a tap so the browser allows sound afterwards.
  unlock() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    if (!this.ctx) this.ctx = new Ctx();
    if (this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
  }

  beep(kind) {
    if (!this.ctx) return;
    const notes = kind === "good" ? [660, 880] : kind === "win" ? [523, 659, 784, 1047] : [220, 196];
    const start = this.ctx.currentTime;
    notes.forEach((freq, i) => {
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = kind === "bad" ? "triangle" : "sine";
      osc.frequency.value = freq;
      const at = start + i * 0.11;
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(0.18, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.22);
      osc.connect(gain).connect(this.ctx.destination);
      osc.start(at);
      osc.stop(at + 0.25);
    });
  }

  stopSpeaking() {
    this.playToken += 1;
    if (this.playing) {
      try {
        this.playing.stop();
      } catch (_err) {
        /* already stopped */
      }
      this.playing = null;
    }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  // Speak the parts one after another. Each part is {text, lang}.
  async say(parts) {
    this.stopSpeaking();
    const token = this.playToken;
    for (const part of parts) {
      if (token !== this.playToken) return;
      const text = part.text.replace(/[()[\]]/g, " ").replace(/\s+/g, " ").trim();
      if (!text) continue;
      try {
        await this._sayOne(text, part.lang, token);
      } catch (_err) {
        await this._sayWithBrowser(text, part.lang);
      }
    }
  }

  async _sayOne(text, lang, token) {
    if (!this.config.tts_entity || !this.ctx) {
      await this._sayWithBrowser(text, lang);
      return;
    }
    const key = `${lang}|${text}`;
    let buffer = this.cache.get(key);
    if (!buffer) {
      const info = await this.hass.callApi("POST", "tts_get_url", {
        engine_id: this.config.tts_entity,
        message: text,
        language: lang,
      });
      const response = await fetch(info.path);
      if (!response.ok) throw new Error("tts");
      const data = await response.arrayBuffer();
      buffer = await new Promise((resolve, reject) => {
        this.ctx.decodeAudioData(data, resolve, reject);
      });
      if (this.cache.size > 200) this.cache.clear();
      this.cache.set(key, buffer);
    }
    if (token !== this.playToken) return;
    await new Promise((resolve) => {
      const source = this.ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(this.ctx.destination);
      source.onended = resolve;
      this.playing = source;
      source.start();
    });
    this.playing = null;
  }

  _sayWithBrowser(text, lang) {
    return new Promise((resolve) => {
      if (!("speechSynthesis" in window)) {
        resolve();
        return;
      }
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = lang;
      utterance.onend = resolve;
      utterance.onerror = resolve;
      window.speechSynthesis.speak(utterance);
      setTimeout(resolve, 8000);
    });
  }

  cancelListening() {
    if (this.recording) this.recording.finish("cancel");
  }

  // Stop recording now and use what was said so far.
  endListening() {
    if (this.recording) this.recording.finish("done");
  }

  // Record until the speaker pauses and return the recognized text.
  // Resolves with {text} or {problem: "silent" | "denied" | "failed" | "cancel"}.
  async listen(lang, onLevel = () => {}) {
    this.stopSpeaking();
    this.unlock();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
    } catch (_err) {
      return { problem: "denied" };
    }
    const samples = await this._record(stream, onLevel);
    stream.getTracks().forEach((track) => track.stop());
    if (samples.reason === "cancel") return { problem: "cancel" };
    if (!samples.data) return { problem: "silent" };
    try {
      const response = await this.hass.fetchWithAuth(`/api/stt/${this.config.stt_entity}`, {
        method: "POST",
        headers: {
          "X-Speech-Content": `format=wav; codec=pcm; sample_rate=${TARGET_RATE}; bit_rate=16; channel=1; language=${lang}`,
        },
        body: encodeWav(samples.data),
      });
      if (!response.ok) return { problem: "failed" };
      const result = await response.json();
      const text = (result.text || "").trim();
      if (result.result !== "success" || !text) return { problem: "silent" };
      return { text };
    } catch (_err) {
      return { problem: "failed" };
    }
  }

  _record(stream, onLevel) {
    return new Promise((resolve) => {
      const ctx = this.ctx;
      const source = ctx.createMediaStreamSource(stream);
      const node = ctx.createScriptProcessor(2048, 1, 1);
      const mute = ctx.createGain();
      mute.gain.value = 0;
      const chunks = [];
      const chunkMs = (2048 / ctx.sampleRate) * 1000;
      let noise = 0;
      let heard = 0;
      let speechStart = -1;
      let silentMs = 0;
      let elapsed = 0;
      let finished = false;

      const finish = (reason) => {
        if (finished) return;
        finished = true;
        this.recording = null;
        node.onaudioprocess = null;
        source.disconnect();
        node.disconnect();
        mute.disconnect();
        onLevel(0);
        if (reason !== "done" || speechStart < 0) {
          resolve({ reason, data: null });
          return;
        }
        const from = Math.max(0, speechStart - 6);
        resolve({ reason, data: downsample(chunks.slice(from), ctx.sampleRate) });
      };
      this.recording = { finish };

      node.onaudioprocess = (event) => {
        const input = event.inputBuffer.getChannelData(0);
        chunks.push(new Float32Array(input));
        let sum = 0;
        for (let i = 0; i < input.length; i += 1) sum += input[i] * input[i];
        const rms = Math.sqrt(sum / input.length);
        elapsed += chunkMs;
        if (elapsed < 250) {
          noise = Math.max(noise, rms);
          return;
        }
        const threshold = Math.max(0.012, noise * 2.5);
        onLevel(Math.min(1, rms / 0.15));
        if (rms > threshold) {
          heard += 1;
          silentMs = 0;
          if (heard >= 2 && speechStart < 0) speechStart = chunks.length - 2;
        } else if (speechStart >= 0) {
          silentMs += chunkMs;
          if (silentMs > 900) finish("done");
        } else {
          heard = 0;
          if (elapsed > 6000) finish("silent");
        }
        if (elapsed > 10000) finish("done");
      };
      source.connect(node);
      node.connect(mute);
      mute.connect(ctx.destination);
    });
  }
}

function downsample(chunks, rate) {
  const length = chunks.reduce((total, chunk) => total + chunk.length, 0);
  const input = new Float32Array(length);
  let offset = 0;
  for (const chunk of chunks) {
    input.set(chunk, offset);
    offset += chunk.length;
  }
  const ratio = rate / TARGET_RATE;
  if (ratio <= 1) return input;
  const output = new Float32Array(Math.floor(length / ratio));
  for (let i = 0; i < output.length; i += 1) {
    const start = Math.floor(i * ratio);
    const end = Math.min(length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j += 1) sum += input[j];
    output[i] = sum / Math.max(1, end - start);
  }
  return output;
}

function encodeWav(samples) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset, value) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i));
  };
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, TARGET_RATE, true);
  view.setUint32(28, TARGET_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i += 1) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}
