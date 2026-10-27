(function () {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  let iconTimer = 0;
  function refreshIcons(scope) {
    if (!window.lucide) return;
    // Debounce + scope : éviter de rescanner tout le DOM à chaque poll
    window.clearTimeout(iconTimer);
    iconTimer = window.setTimeout(() => {
      try {
        if (scope && scope.nodeType === 1) {
          window.lucide.createIcons({ root: scope });
        } else {
          window.lucide.createIcons();
        }
      } catch (_) {
        window.lucide.createIcons();
      }
    }, 30);
  }

  /* ---------- Accessible field errors ---------- */
  function linkFieldErrors() {
    $$(".field.has-error").forEach((field, index) => {
      const control = field.querySelector("input, select, textarea");
      const error = field.querySelector(".field-error");
      if (!control || !error) return;
      error.id = error.id || `field-error-${index}`;
      control.setAttribute("aria-invalid", "true");
      control.setAttribute("aria-describedby", error.id);
    });
    const firstInvalid = $(".field.has-error input, .field.has-error select, .field.has-error textarea");
    if (firstInvalid) firstInvalid.focus({ preventScroll: false });
  }

  /* ---------- Dismissible messages ---------- */
  function initDismiss() {
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-dismiss]");
      if (button) button.closest("[data-dismissible]")?.remove();
    });
  }

  /* ---------- Password visibility ---------- */
  function initPasswordToggles() {
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-password-toggle]");
      if (!button) return;
      const input = button.parentElement.querySelector("input");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute("aria-label", show ? "Masquer le mot de passe" : "Afficher le mot de passe");
      button.innerHTML = `<i data-lucide="${show ? "eye-off" : "eye"}" aria-hidden="true"></i>`;
      refreshIcons();
    });
  }

  /* ---------- Submit loading state ---------- */
  function initLoadingForms() {
    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!form.matches("[data-loading]") || event.defaultPrevented) return;
      const button = event.submitter || form.querySelector("[type=submit]");
      if (!button) return;
      form.dataset.submitting = "true";
      button.classList.add("is-loading");
      button.setAttribute("aria-busy", "true");
      const label = button.dataset.loadingLabel;
      if (label) {
        const text = button.querySelector("[data-label]");
        if (text) text.textContent = label;
      }
      window.setTimeout(() => { button.disabled = true; }, 0);
    });
    window.addEventListener("pageshow", () => {
      $$(".is-loading").forEach((button) => {
        button.classList.remove("is-loading");
        button.disabled = false;
        button.removeAttribute("aria-busy");
      });
    });
  }

  /* ---------- Unsaved changes guard ---------- */
  function initGuards() {
    $$("form[data-guard]").forEach((form) => {
      let dirty = false;
      form.addEventListener("input", () => { dirty = true; });
      form.addEventListener("change", () => { dirty = true; });
      form.addEventListener("submit", () => { dirty = false; });
      window.addEventListener("beforeunload", (event) => {
        if (dirty && form.dataset.submitting !== "true") {
          event.preventDefault();
          event.returnValue = "";
        }
      });
    });
  }

  /* ---------- Confirmation dialog for destructive actions ---------- */
  function initConfirm() {
    const dialog = $("#confirm-dialog");
    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!form.matches("[data-confirm]") || form.dataset.confirmed === "true") return;
      event.preventDefault();
      event.stopImmediatePropagation();
      const message = form.dataset.confirm;
      if (!dialog || typeof dialog.showModal !== "function") {
        if (window.confirm(message)) { form.dataset.confirmed = "true"; form.submit(); }
        return;
      }
      $("[data-confirm-message]", dialog).textContent = message;
      $("#confirm-title", dialog).textContent = form.dataset.confirmTitle || "Confirmer l’action";
      $("[data-confirm-accept]", dialog).textContent = form.dataset.confirmLabel || "Confirmer";
      dialog.returnValue = "";
      dialog.showModal();
      dialog.addEventListener("close", function onClose() {
        dialog.removeEventListener("close", onClose);
        if (dialog.returnValue === "confirm") {
          form.dataset.confirmed = "true";
          form.submit();
        }
      });
    }, true);
  }

  /* ---------- Toggles (mobile menus, admin sidebar) ---------- */
  function initToggles() {
    $$("[data-toggle]").forEach((button) => {
      const target = document.getElementById(button.dataset.toggle);
      if (!target) return;
      button.addEventListener("click", () => {
        const open = target.classList.toggle("is-open");
        button.setAttribute("aria-expanded", String(open));
        document.body.classList.toggle("has-overlay", open && button.hasAttribute("data-overlay"));
      });
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      $$(".is-open[id]").forEach((element) => {
        element.classList.remove("is-open");
        $$(`[data-toggle="${element.id}"]`).forEach((b) => b.setAttribute("aria-expanded", "false"));
      });
      document.body.classList.remove("has-overlay");
    });
    document.addEventListener("click", (event) => {
      $$("[data-dropdown]").forEach((dropdown) => {
        if (dropdown.contains(event.target)) return;
        $$(".is-open[id]", dropdown).forEach((menu) => {
          menu.classList.remove("is-open");
          $$(`[data-toggle="${menu.id}"]`).forEach((b) => b.setAttribute("aria-expanded", "false"));
        });
      });
    });
    $$("[data-overlay-close]").forEach((overlay) => {
      overlay.addEventListener("click", () => {
        $$(".is-open[id]").forEach((element) => element.classList.remove("is-open"));
        $$("[data-toggle]").forEach((b) => b.setAttribute("aria-expanded", "false"));
        document.body.classList.remove("has-overlay");
      });
    });

    const collapse = $("[data-sidebar-collapse]");
    if (collapse) {
      const shell = $(".bo-shell");
      if (localStorage.getItem("bo-sidebar") === "collapsed") shell.classList.add("is-collapsed");
      collapse.setAttribute("aria-expanded", String(!shell.classList.contains("is-collapsed")));
      collapse.addEventListener("click", () => {
        const collapsed = shell.classList.toggle("is-collapsed");
        localStorage.setItem("bo-sidebar", collapsed ? "collapsed" : "expanded");
        collapse.setAttribute("aria-expanded", String(!collapsed));
      });
    }
  }

  /* ---------- Keyboard shortcut for search ---------- */
  function initSearchShortcut() {
    const input = $("[data-search-shortcut]");
    if (!input) return;
    document.addEventListener("keydown", (event) => {
      const typing = /input|textarea|select/i.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
      if ((event.key === "/" && !typing) || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k")) {
        event.preventDefault();
        input.focus();
        input.select();
      }
    });
  }

  /* ---------- Auto-submit filters ---------- */
  function initAutoSubmit() {
    $$("[data-autosubmit]").forEach((control) => {
      control.addEventListener("change", () => control.form.requestSubmit ? control.form.requestSubmit() : control.form.submit());
    });
  }

  /* ---------- Journal filters panel (toggle) ---------- */
  function initFilterPanel() {
    $$("[data-filter-shell]").forEach((shell) => {
      const toggle = $("[data-filter-toggle]", shell);
      const panel = $("[data-filter-panel]", shell);
      if (!toggle || !panel) return;
      toggle.addEventListener("click", () => {
        const open = shell.hasAttribute("data-filters-open");
        if (open) {
          shell.removeAttribute("data-filters-open");
          panel.hidden = true;
          toggle.setAttribute("aria-expanded", "false");
          toggle.classList.remove("is-active");
        } else {
          shell.setAttribute("data-filters-open", "");
          panel.hidden = false;
          toggle.setAttribute("aria-expanded", "true");
          toggle.classList.add("is-active");
          refreshIcons(panel);
        }
      });
    });
  }

  /* ---------- Image preview ---------- */
  function initPreviews() {
    $$("[data-preview-input]").forEach((input) => {
      const target = document.getElementById(input.dataset.previewInput);
      if (!target) return;
      input.addEventListener("change", () => {
        const file = input.files && input.files[0];
        if (!file || !file.type.startsWith("image/")) { target.hidden = true; return; }
        const img = target.querySelector("img");
        img.src = URL.createObjectURL(file);
        target.hidden = false;
      });
    });
  }

  /* ---------- Voice recorder + live dictée + Groq Whisper ---------- */
  function formatTime(seconds) {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function placeCaretEnd(el) {
    if (!el) return;
    el.focus({ preventScroll: true });
    const len = el.value.length;
    try {
      el.setSelectionRange(len, len);
    } catch (_) { /* ignore */ }
    el.scrollTop = el.scrollHeight;
  }

  function initRecorder() {
    const root = $("[data-recorder]");
    if (!root) return;
    const fileInput =
      document.getElementById(root.dataset.audioInput) ||
      document.querySelector('input[type="file"][name="audio"]') ||
      document.querySelector("#id_audio");
    const textArea =
      document.getElementById(root.dataset.textInput) ||
      document.querySelector("#id_content") ||
      document.querySelector('textarea[name="content"]');
    const toggleBtn = $("[data-rec-toggle]", root);
    const discardBtn = $("[data-rec-discard]", root);
    const timer = $("[data-rec-timer]", root);
    const status = $("[data-rec-status]", root);
    const player = $("[data-rec-player]", root);
    const unsupported = $("[data-rec-unsupported]", root);
    const transcribeUrl = root.dataset.transcribeUrl || "";
    const emojiBase = root.dataset.emojiBase || "/static/img/emojis/";
    const sentimentBox = $("[data-rec-sentiment]", root);
    const sentimentEmoji = $("[data-rec-sentiment-emoji]", root);
    const sentimentLabel = $("[data-rec-sentiment-label]", root);
    const sentimentRaison = $("[data-rec-sentiment-raison]", root);
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!toggleBtn || !navigator.mediaDevices || !window.MediaRecorder) {
      if (toggleBtn) toggleBtn.disabled = true;
      if (unsupported) unsupported.hidden = false;
      if (toggleBtn) toggleBtn.dataset.recPhase = "error";
      return;
    }

    let recorder = null;
    let stream = null;
    let chunks = [];
    let startedAt = 0;
    let ticker = null;
    let recognition = null;
    let wantLive = false;
    let liveFinal = "";
    let baseContent = "";
    let successTimer = null;
    let busy = false;
    let liveSeq = 0;
    let whisperBusy = false;
    let pendingWhisper = false;
    let lastWhisperText = "";

    function setPhase(phase) {
      toggleBtn.dataset.recPhase = phase;
      if (phase === "idle") toggleBtn.setAttribute("aria-label", "Démarrer");
      else if (phase === "recording") toggleBtn.setAttribute("aria-label", "Arrêter");
      else toggleBtn.setAttribute("aria-label", "Note vocale");
      refreshIcons();
    }

    function hideSentiment() {
      if (!sentimentBox) return;
      sentimentBox.hidden = true;
      sentimentBox.className = "voice-sentiment-badge is-pending";
    }

    function showSentimentPending() {
      if (!sentimentBox) return;
      sentimentBox.hidden = false;
      sentimentBox.className = "voice-sentiment-badge is-pending";
      if (sentimentEmoji) sentimentEmoji.src = `${emojiBase}pending.svg`;
      if (sentimentLabel) sentimentLabel.textContent = "Analyse du sentiment…";
      if (sentimentRaison) sentimentRaison.textContent = "";
    }

    function applyMoodRadio(mood) {
      if (!mood) return;
      const radio = document.querySelector(`input[name="mood"][value="${mood}"]`);
      if (radio) {
        radio.checked = true;
        radio.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }

    /** Détection locale instantanée (même logique que le serveur) — pas d’attente LLM. */
    function detectMoodLocal(text) {
      const t = String(text || "").toLowerCase();
      if (!t.trim()) return null;
      const scores = { rayonnant: 0, heureux: 0, paisible: 0, calme: 0, difficile: 0 };
      const lex = {
        rayonnant: ["rayonnant", "passion", "passionné", "passionnee", "génial", "geniale", "extraordinaire", "fantastique", "incroyable", "euphor", "excité", "excite", "enthousias", "merveilleux", "trop bien", "kiff"],
        heureux: ["heureux", "heureuse", "joie", "content", "contente", "sourire", "rire", "amour", "amis", "amie", "merci", "bonne journée", "plaisir", "motiv", "positif", "école", "ecole", "proche", "bien"],
        paisible: ["paisible", "serein", "sereine", "apais", "doux", "douce", "tranquill", "zen", "harmonie", "gratitude"],
        calme: ["calme", "neutre", "normal", "ordinaire", "okay", "rien de spécial", "rien de special"],
        difficile: ["triste", "mal", "fatigue", "fatigué", "fatiguee", "stress", "peur", "colère", "colere", "énervé", "enerve", "difficile", "douleur", "pleur", "seul", "seule", "anxiété", "anxiete", "déprimé", "horrible", "nul", "négatif", "negatif", "angoiss", "galère", "galere"],
      };
      Object.keys(lex).forEach((mood) => {
        lex[mood].forEach((w) => {
          if (t.includes(w)) scores[mood] += 1;
        });
      });
      if (t.includes("passion")) scores.rayonnant += 2;
      if (t.includes("ami")) scores.heureux += 1;
      let best = "calme";
      let max = -1;
      Object.keys(scores).forEach((k) => {
        if (scores[k] > max) {
          max = scores[k];
          best = k;
        }
      });
      if (max <= 0) best = "calme";
      const sentMap = { rayonnant: "positive", heureux: "positive", paisible: "neutral", calme: "neutral", difficile: "negative" };
      const labelMap = { positive: "Positif", neutral: "Neutre", negative: "Négatif" };
      const raisonMap = {
        rayonnant: "Énergie très positive dans vos paroles.",
        heureux: "Ton joyeux et positif détecté.",
        paisible: "Ton apaisé détecté.",
        calme: "Ton calme / neutre.",
        difficile: "Ton plus difficile détecté.",
      };
      const key = sentMap[best];
      return { humeur: best, key, label: labelMap[key], raison: raisonMap[best] };
    }

    function applyLocalSentimentFromText(text) {
      const local = detectMoodLocal(text);
      if (!local) {
        hideSentiment();
        return;
      }
      showSentiment(
        { key: local.key, label: local.label, raison: local.raison, mood: local.humeur },
        local.humeur
      );
    }

    function showSentiment(sent, mood) {
      if (!sentimentBox || !sent) return;
      const moodLabels = {
        rayonnant: "Rayonnant",
        heureux: "Heureux",
        paisible: "Paisible",
        calme: "Calme",
        difficile: "Difficile",
      };
      const key = sent.key || sent.label_en || "neutral";
      const label = sent.label || key;
      const raison = sent.raison || "";
      const moodKey = mood || sent.mood || "";
      const emojiFile = moodKey ? `${moodKey}.svg` : `${key}.svg`;
      const title = moodKey && moodLabels[moodKey]
        ? `${moodLabels[moodKey]} · ${label}`
        : label;
      sentimentBox.hidden = false;
      sentimentBox.className = `voice-sentiment-badge is-${key}`;
      if (sentimentEmoji) {
        sentimentEmoji.src = sent.mood_emoji_url || sent.emoji_url || `${emojiBase}${emojiFile}`;
        sentimentEmoji.alt = title;
      }
      if (sentimentLabel) sentimentLabel.textContent = title;
      if (sentimentRaison) sentimentRaison.textContent = raison || "";
      applyMoodRadio(moodKey);
    }

    function setLiveCaret(on) {
      if (!textArea) return;
      textArea.classList.toggle("is-live-dictating", Boolean(on));
    }

    function writeContent(livePart) {
      if (!textArea) return;
      const live = (livePart || "").replace(/\s+/g, " ").replace(/^\s+/, "");
      textArea.value = `${baseContent}${live}`;
      textArea.dispatchEvent(new Event("input", { bubbles: true }));
      placeCaretEnd(textArea);
    }

    function paintSpeech(interim) {
      writeContent(`${liveFinal}${interim || ""}`);
    }

    function stopSpeechRecognition() {
      wantLive = false;
      if (!recognition) return;
      try {
        recognition.onend = null;
        recognition.onresult = null;
        recognition.onerror = null;
        recognition.abort();
      } catch (_) {}
      recognition = null;
    }

    function startSpeechRecognition() {
      // Bonus navigateur (Chrome/Edge). Whisper par chunks reste la source fiable.
      if (!SpeechRecognition || !textArea) return;
      stopSpeechRecognition();
      wantLive = true;
      liveFinal = "";
      recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      recognition.lang = "fr-FR";
      recognition.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const piece = event.results[i][0].transcript || "";
          if (event.results[i].isFinal) liveFinal += `${piece} `;
          else interim += piece;
        }
        // Si Whisper a déjà du texte, on ne remplace pas (évite clignotement)
        if (!lastWhisperText) paintSpeech(interim);
      };
      recognition.onerror = () => {};
      recognition.onend = () => {
        if (!wantLive) return;
        window.setTimeout(() => {
          if (!wantLive || !recognition) return;
          try { recognition.start(); } catch (_) {}
        }, 40);
      };
      try { recognition.start(); } catch (_) {}
    }

    async function whisperCumulative() {
      if (!transcribeUrl || !textArea || chunks.length === 0) return;
      if (whisperBusy) {
        pendingWhisper = true;
        return;
      }
      whisperBusy = true;
      const seq = ++liveSeq;
      const type = (recorder && recorder.mimeType) || "audio/webm";
      const blob = new Blob(chunks, { type });
      if (blob.size < 1200) {
        whisperBusy = false;
        return;
      }
      const body = new FormData();
      body.append("audio", blob, `live-${Date.now()}.webm`);
      body.append("live", "1");
      try {
        const response = await fetch(transcribeUrl, {
          method: "POST",
          headers: { "X-CSRFToken": csrfToken(), Accept: "application/json" },
          credentials: "same-origin",
          body,
        });
        const data = await response.json().catch(() => ({}));
        if (seq === liveSeq && data && data.ok && data.text) {
          lastWhisperText = String(data.text).trim();
          writeContent(lastWhisperText);
        }
      } catch (_) {
        /* ignore chunk errors */
      } finally {
        whisperBusy = false;
        if (pendingWhisper && root.dataset.state === "recording") {
          pendingWhisper = false;
          whisperCumulative();
        }
      }
    }

    function setState(state) {
      root.dataset.state = state;
      const showDone = state === "recorded" || state === "success";
      if (discardBtn) discardBtn.hidden = !showDone;
      if (player) player.hidden = !showDone;
      toggleBtn.disabled = state === "loading";
      if (state === "idle") setPhase("idle");
      else if (state === "recording") setPhase("recording");
      else if (state === "loading") setPhase("loading");
      else setPhase("success");
    }

    function finishOk() {
      setLiveCaret(false);
      setState("success");
      if (status) status.textContent = "";
      window.clearTimeout(successTimer);
      successTimer = window.setTimeout(() => {
        if (root.dataset.state === "success") setState("recorded");
      }, 1200);
    }

    async function startRecording() {
      if (busy) return;
      busy = true;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true },
        });
      } catch (_) {
        setPhase("error");
        busy = false;
        return;
      }

      chunks = [];
      liveFinal = "";
      lastWhisperText = "";
      liveSeq = 0;
      pendingWhisper = false;
      const existing = textArea ? (textArea.value || "").trimEnd() : "";
      baseContent = existing ? `${existing}\n` : "";
      setLiveCaret(true);
      if (textArea) placeCaretEnd(textArea);

      const preferred = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
      recorder = preferred ? new MediaRecorder(stream, { mimeType: preferred }) : new MediaRecorder(stream);

      recorder.ondataavailable = (event) => {
        if (!event.data || !event.data.size) return;
        chunks.push(event.data);
        // Whisper live moins fréquent (évite de saturer le serveur)
        if (root.dataset.state === "recording" && transcribeUrl && chunks.length % 2 === 0) {
          whisperCumulative();
        }
      };

      recorder.onstop = async () => {
        stopSpeechRecognition();
        if (stream) stream.getTracks().forEach((track) => track.stop());
        stream = null;
        const type = (recorder && recorder.mimeType) || "audio/webm";
        const extension = type.includes("ogg") ? "ogg" : type.includes("mp4") ? "m4a" : "webm";
        const blob = new Blob(chunks, { type });
        const file = new File([blob], `note-vocale-${Date.now()}.${extension}`, { type });
        try {
          const transfer = new DataTransfer();
          transfer.items.add(file);
          fileInput.files = transfer.files;
          fileInput.dispatchEvent(new Event("change", { bubbles: true }));
        } catch (_) {}
        if (player) player.src = URL.createObjectURL(blob);

        const titleEl = document.querySelector("#id_title");
        if (titleEl && !titleEl.value.trim()) {
          const now = new Date();
          titleEl.value = `Note vocale du ${now.toLocaleDateString("fr-FR")}`;
          titleEl.dispatchEvent(new Event("input", { bubbles: true }));
        }

        // Humeur tout de suite à partir du texte déjà transcrit (pas d’attente LLM)
        const existingText =
          lastWhisperText ||
          (textArea ? String(textArea.value || "").replace(baseContent, "").trim() : "") ||
          (textArea ? String(textArea.value || "").trim() : "");
        if (existingText.length >= 8) {
          applyLocalSentimentFromText(existingText);
        }

        finishOk();
        busy = false;

        // Passe Whisper finale en arrière-plan (sans bloquer l’UI ni le sentiment)
        if (transcribeUrl && blob.size > 800 && existingText.length < 12) {
          try {
            const body = new FormData();
            body.append("audio", file, file.name);
            body.append("live", "1");
            const response = await fetch(transcribeUrl, {
              method: "POST",
              headers: { "X-CSRFToken": csrfToken(), Accept: "application/json" },
              credentials: "same-origin",
              body,
            });
            const data = await response.json().catch(() => ({}));
            if (data && data.ok && data.text) {
              writeContent(String(data.text).trim());
              applyLocalSentimentFromText(String(data.text).trim());
            }
          } catch (_) {
            /* ignore */
          }
        } else if (existingText.length >= 8) {
          applyLocalSentimentFromText(existingText);
        }
      };

      // timeslice ~3.5s → moins d’appels Whisper pendant l’enregistrement
      recorder.start(3500);
      startedAt = Date.now();
      if (timer) timer.textContent = "00:00";
      ticker = window.setInterval(() => {
        if (timer) timer.textContent = formatTime((Date.now() - startedAt) / 1000);
      }, 200);
      setState("recording");
      startSpeechRecognition();
      busy = false;
    }

    function stopRecording() {
      window.clearInterval(ticker);
      wantLive = false;
      stopSpeechRecognition();
      setState("loading");
      if (recorder && recorder.state !== "inactive") {
        try { recorder.stop(); } catch (_) { finishOk(); busy = false; }
      } else {
        finishOk();
        busy = false;
      }
    }

    toggleBtn.addEventListener("click", () => {
      const state = root.dataset.state || "idle";
      if (state === "recording") stopRecording();
      else if (state === "idle" || state === "recorded" || state === "success" || state === "error") startRecording();
    });

    if (discardBtn) {
      discardBtn.addEventListener("click", () => {
        stopSpeechRecognition();
        window.clearTimeout(successTimer);
        if (fileInput) fileInput.value = "";
        if (player) player.removeAttribute("src");
        if (timer) timer.textContent = "00:00";
        setLiveCaret(false);
        hideSentiment();
        setState("idle");
      });
    }

    const form = root.closest("form");
    if (form) {
      form.addEventListener("submit", async (event) => {
        if (recorder && recorder.state === "recording") {
          event.preventDefault();
          event.stopImmediatePropagation();

          const submitBtn = event.submitter || form.querySelector("[type=submit]");
          if (submitBtn) {
            submitBtn.classList.add("is-loading");
            submitBtn.disabled = true;
          }

          await new Promise((resolve) => {
            const originalOnStop = recorder.onstop;
            recorder.onstop = async (e) => {
              if (typeof originalOnStop === "function") {
                await originalOnStop(e);
              }
              resolve();
            };
            stopRecording();
          });

          const titleInput = form.querySelector("#id_title");
          if (titleInput && !titleInput.value.trim()) {
            const now = new Date();
            titleInput.value = `Note vocale du ${now.toLocaleDateString("fr-FR")}`;
          }

          if (submitBtn) {
            submitBtn.classList.remove("is-loading");
            submitBtn.disabled = false;
          }
          form.submit();
          return;
        }

        if (root.dataset.state === "loading" && recorder) {
          event.preventDefault();
          event.stopImmediatePropagation();
          window.setTimeout(() => {
            form.submit();
          }, 350);
          return;
        }

        const titleInput = form.querySelector("#id_title");
        if (titleInput && !titleInput.value.trim() && fileInput && fileInput.files && fileInput.files.length > 0) {
          const now = new Date();
          titleInput.value = `Note vocale du ${now.toLocaleDateString("fr-FR")}`;
        }
      }, true);
    }

    setState("idle");
  }

  function csrfToken() {
    const input = document.querySelector("[name=csrfmiddlewaretoken]");
    if (input && input.value) return input.value;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  async function postJson(url, payload) {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        Accept: "application/json",
      },
      credentials: "same-origin",
      body: JSON.stringify(payload || {}),
    });
    let data = {};
    try {
      data = await response.json();
    } catch (_) {
      data = {};
    }
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || "La requête IA a échoué.");
    }
    return data;
  }

  function formPayload(root) {
    const form = root.closest("form") || document.querySelector(".entry-form");
    if (!form) return {};
    const mood = form.querySelector('input[name="mood"]:checked');
    return {
      title: form.querySelector("#id_title")?.value || "",
      content: form.querySelector("#id_content")?.value || "",
      mood: mood ? mood.value : "",
      entry_date: form.querySelector("#id_entry_date")?.value || "",
    };
  }

  function setAiStatus(el, message, isError) {
    if (!el) return;
    el.hidden = !message;
    el.textContent = message || "";
    el.classList.toggle("is-error", Boolean(isError));
  }

  function initAiForm() {
    const root = $("[data-ai-form]");
    if (!root || root.hasAttribute("data-ai-off")) return;
    const status = $("[data-ai-status]", root);
    const results = $("[data-ai-results]", root);
    const tagsInput = document.querySelector("#id_tags_input");

    root.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-ai-action]");
      if (!button || button.disabled) return;
      const action = button.getAttribute("data-ai-action");
      let url = "";
      if (action === "aide") {
        url = root.dataset.urlAide;
      } else if (action === "tags") {
        url = root.dataset.urlTags;
      } else if (action === "mood") {
        url = root.dataset.urlMood;
      } else if (action === "title") {
        url = root.dataset.urlTitle;
      } else if (action === "intentions") {
        url = root.dataset.urlIntentions;
      }
      if (!url) return;

      const payload = formPayload(root);
      if (!payload.content || !payload.content.trim()) {
        setAiStatus(status, "Veuillez d’abord saisir ou coller du texte dans « Votre texte ».", true);
        return;
      }

      button.disabled = true;
      setAiStatus(status, "Gemini réfléchit…");
      results.hidden = true;
      results.innerHTML = "";

      try {
        const data = await postJson(url, payload);
        if (action === "title") {
          const titleInput = document.querySelector("#id_title");
          if (data.title) {
            if (titleInput) {
              titleInput.value = data.title;
              titleInput.dispatchEvent(new Event("input", { bubbles: true }));
              titleInput.dispatchEvent(new Event("change", { bubbles: true }));
            }
            setAiStatus(status, `Titre suggéré et appliqué : « ${data.title} »`);
          } else {
            setAiStatus(status, "Impossible de suggérer un titre pour ce texte.");
          }
        } else if (action === "intentions") {
          const intentions = data.intentions || [];
          if (!intentions.length) {
            setAiStatus(status, "Aucun objectif repéré dans votre texte. (Astuce : écrivez « demain je dois... » ou « je veux planifier... »).");
          } else {
            setAiStatus(status, `${intentions.length} objectif(s) repéré(s). Cliquez pour créer un rappel automatique :`);
            intentions.forEach((item) => {
              const li = document.createElement("li");
              li.className = "ai-intention-card";
              li.style.cssText = "display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; padding: 0.65rem 0.85rem; background: var(--bg-card, #fff); border: 1px solid var(--border-color, #e2e8f0); border-radius: 8px; margin-top: 0.5rem;";

              const info = document.createElement("div");
              info.style.cssText = "flex: 1; text-align: left;";
              const strong = document.createElement("strong");
              strong.style.cssText = "display: block; font-size: 0.95rem; color: var(--color-heading, #1e293b);";
              strong.textContent = item.title;
              info.appendChild(strong);

              if (item.note) {
                const noteDiv = document.createElement("div");
                noteDiv.className = "small muted";
                noteDiv.style.cssText = "font-size: 0.8rem; margin-top: 2px;";
                noteDiv.textContent = item.note;
                info.appendChild(noteDiv);
              }

              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = "btn btn-sm btn-primary";
              btn.style.cssText = "flex-shrink: 0; font-size: 0.8rem; padding: 5px 12px; border-radius: 6px;";
              btn.innerHTML = `<i data-lucide="bell" style="width:13px; height:13px; margin-right:4px; vertical-align:middle;"></i>Créer rappel`;

              btn.addEventListener("click", async () => {
                if (!root.dataset.urlReminder) return;
                btn.disabled = true;
                btn.textContent = "Création...";
                try {
                  const remRes = await postJson(root.dataset.urlReminder, {
                    title: item.title,
                    note: item.note || "",
                  });
                  if (remRes.ok) {
                    btn.className = "badge badge-success";
                    btn.innerHTML = `<i data-lucide="check" style="width:13px; height:13px; margin-right:4px; vertical-align:middle;"></i>Rappel créé`;
                    refreshIcons();
                  }
                } catch (e) {
                  btn.disabled = false;
                  btn.textContent = "Erreur";
                }
              });

              li.appendChild(info);
              li.appendChild(btn);
              results.appendChild(li);
            });
            results.hidden = false;
          }
        } else if (action === "aide") {
          setAiStatus(status, "Cliquez une piste pour l’ajouter au texte.");
          (data.pistes || []).forEach((piste) => {
            const li = document.createElement("li");
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "ai-suggest";
            btn.textContent = piste;
            btn.addEventListener("click", () => {
              const content = document.querySelector("#id_content");
              if (!content) return;
              content.value = `${content.value.trim()}\n\n${piste}`.trim();
              content.dispatchEvent(new Event("input", { bubbles: true }));
            });
            li.appendChild(btn);
            results.appendChild(li);
          });
          results.hidden = false;
        } else if (action === "tags") {
          setAiStatus(status, "Cliquez un tag pour l’ajouter (vous validez).");
          (data.tags || []).forEach((tag) => {
            const li = document.createElement("li");
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "ai-suggest ai-tag";
            btn.textContent = `#${tag}`;
            btn.addEventListener("click", () => {
              if (!tagsInput) return;
              const current = tagsInput.value
                .split(",")
                .map((t) => t.trim())
                .filter(Boolean);
              if (!current.includes(tag)) current.push(tag);
              tagsInput.value = current.join(", ");
              tagsInput.dispatchEvent(new Event("input", { bubbles: true }));
            });
            li.appendChild(btn);
            results.appendChild(li);
          });
          results.hidden = false;
        } else if (action === "mood" && data.humeur) {
          const radio = document.querySelector(`input[name="mood"][value="${data.humeur}"]`);
          if (radio) {
            radio.checked = true;
            radio.dispatchEvent(new Event("change", { bubbles: true }));
          }
          setAiStatus(
            status,
            data.raison
              ? `Humeur proposée : ${data.humeur}. ${data.raison}`
              : `Humeur proposée : ${data.humeur}.`
          );
        }
        refreshIcons();
      } catch (error) {
        setAiStatus(status, error.message || "Erreur IA.", true);
      } finally {
        button.disabled = false;
      }
    });

    const openEntryBtn = document.querySelector("[data-ai-open-entry]");
    if (openEntryBtn) {
      openEntryBtn.addEventListener("click", () => {
        const form = openEntryBtn.closest("form") || document.querySelector(".ai-assist-playground");
        if (!form) return;
        const title = form.querySelector("#id_title")?.value || "";
        const content = form.querySelector("#id_content")?.value || "";
        const tags = form.querySelector("#id_tags_input")?.value || "";
        const mood = form.querySelector('input[name="mood"]:checked')?.value || "";

        const params = new URLSearchParams();
        if (title) params.set("title", title);
        if (content) params.set("content", content);
        if (tags) params.set("tags", tags);
        if (mood) params.set("mood", mood);

        const qs = params.toString();
        if (qs) {
          openEntryBtn.href = openEntryBtn.href.split("?")[0] + "?" + qs;
        }
      });
    }
  }

  function initAiPrompt() {
    const root = $("[data-ai-prompt]");
    if (!root) return;
    const refreshBtn = $("[data-ai-prompt-refresh]", root);
    const textEl = $("[data-ai-prompt-text]", root);
    const writeLink = $("[data-ai-prompt-write]", root);
    if (!refreshBtn || !textEl) return;

    refreshBtn.addEventListener("click", async () => {
      refreshBtn.disabled = true;
      try {
        const data = await postJson(refreshBtn.dataset.url, {});
        textEl.textContent = data.prompt || "";
        if (writeLink && data.prompt) {
          writeLink.hidden = false;
          writeLink.href = writeLink.href.split("?")[0] + "?prompt=" + encodeURIComponent(data.prompt);
        }
        refreshBtn.innerHTML = '<i data-lucide="refresh-cw" aria-hidden="true"></i>Autre question';
        refreshIcons();
      } catch (error) {
        textEl.textContent = error.message || "Impossible de rafraîchir le prompt.";
      } finally {
        refreshBtn.disabled = false;
      }
    });
  }

  function applyVoiceNote(root, note) {
    if (!note) return;
    const status = $("[data-voice-status]", root);
    const text = $("[data-voice-text]", root);
    const error = $("[data-voice-error]", root);
    const resume = $("[data-voice-resume]", root);
    const resumeWrap = $("[data-voice-resume-wrap]", root);
    const meta = $("[data-voice-meta]", root);
    const lang = $("[data-voice-lang]", root);
    const dia = $("[data-voice-diarisation]", root);
    const speakers = $("[data-voice-speakers]", root);
    const saveBtn = $("[data-voice-save]", root);

    if (status) {
      status.textContent = note.statut_label || note.statut;
      status.className = `voice-status badge badge-${note.statut}`;
    }
    if (text && (note.transcription_corrigee || note.transcription_brute)) {
      if (document.activeElement !== text) {
        text.value = note.transcription_corrigee || note.transcription_brute || "";
      }
    }
    if (saveBtn) saveBtn.disabled = !(note.transcription_corrigee || note.transcription_brute);
    if (error) {
      error.hidden = !note.erreur;
      error.textContent = note.erreur || "";
    }
    if (lang) {
      if (note.langue_label) {
        lang.hidden = false;
        lang.innerHTML = `<i data-lucide="languages" aria-hidden="true"></i>Langue : ${note.langue_label}`;
      } else {
        lang.hidden = true;
      }
    }
    if (resume) {
      if (note.resume) {
        resume.textContent = note.resume;
        if (resumeWrap) resumeWrap.hidden = false;
        else resume.hidden = false;
      } else if (resumeWrap) {
        resumeWrap.hidden = true;
      }
    }
    if (meta) {
      const sent = note.sentiment_voix || {};
      const label = sent.label || "";
      const key = sent.key || sent.label_en || "neutral";
      const raison = sent.raison || "";
      const emojiBase = root.dataset.emojiBase || meta.dataset.emojiBase || "/static/img/emojis/";
      const emojiSrc = sent.emoji_url || `${emojiBase}${key}.svg`;
      if (label) {
        meta.hidden = false;
        meta.innerHTML =
          `<div class="voice-emotion is-${key}" data-voice-sentiment>` +
          `<img class="voice-emotion-emoji" src="${emojiSrc}" alt="" width="28" height="28" decoding="async">` +
          `<div class="voice-emotion-body">` +
          `<h3 class="voice-emotion-kicker">Analyse émotionnelle</h3>` +
          `<p class="voice-emotion-label"><strong>${label}</strong></p>` +
          (raison ? `<p class="voice-emotion-raison">${raison}</p>` : "") +
          `</div></div>`;
      } else if (note.statut === "terminee" || note.statut === "en_cours") {
        meta.hidden = false;
        meta.innerHTML =
          `<div class="voice-emotion is-pending" data-voice-sentiment>` +
          `<img class="voice-emotion-emoji" src="${emojiBase}pending.svg" alt="" width="28" height="28" decoding="async">` +
          `<div class="voice-emotion-body">` +
          `<h3 class="voice-emotion-kicker">Analyse émotionnelle</h3>` +
          `<p class="voice-emotion-label"><strong>Analyse en cours…</strong></p>` +
          `</div></div>`;
      } else {
        meta.hidden = true;
        meta.innerHTML = "";
      }
    }
    if (dia && speakers) {
      const list = note.diarisation || [];
      if (list.length) {
        dia.hidden = false;
        dia.removeAttribute("hidden");
        let users = [];
        try {
          users = JSON.parse(speakers.dataset.users || "[]");
        } catch (_) {
          users = [];
        }
        speakers.innerHTML = list
          .map((u, i) => {
            const idx = u.index != null ? u.index : i;
            const indices = Array.isArray(u.indices) && u.indices.length ? u.indices.join(",") : String(idx);
            const name = u.display_name || u.speaker || `Locuteur ${idx + 1}`;
            const safeName = String(name).replace(/"/g, "&quot;");
            const text = String(u.text || "").replace(/</g, "&lt;");
            const passages = Number(u.passages) || (String(indices).split(",").filter(Boolean).length);
            const photo = u.photo_url
              ? `<img class="voice-speaker-avatar" src="${u.photo_url}" alt="" width="48" height="48" data-speaker-avatar>`
              : `<span class="voice-speaker-avatar is-empty" data-speaker-avatar><i data-lucide="user" aria-hidden="true"></i></span>`;
            const compte = String(u.compte_id || "");
            const opts =
              `<option value="">— Compte à taguer —</option>` +
              users
                .map((acc) => {
                  const id = String(acc.id);
                  const sel = id === compte ? " selected" : "";
                  return `<option value="${id}"${sel}>${String(acc.label || "").replace(/</g, "&lt;")}</option>`;
                })
                .join("");
            const badge =
              passages > 1 ? `<span class="voice-speaker-passages">${passages} passages</span>` : "";
            return (
              `<li class="voice-speaker-item" data-speaker-index="${idx}" data-speaker-indices="${indices}">` +
              `<div class="voice-speaker-head">` +
              `<label class="voice-speaker-avatar-wrap" title="Changer la photo">${photo}` +
              `<input type="file" accept="image/*" class="sr-only" data-speaker-photo></label>` +
              `<div class="voice-speaker-fields">` +
              `<div class="voice-speaker-name-row">` +
              `<input class="input voice-speaker-input" type="text" value="${safeName}" data-speaker-name maxlength="120" placeholder="Nom">` +
              badge +
              `</div>` +
              `<select class="input select voice-speaker-select" data-speaker-compte>${opts}</select>` +
              `</div></div>` +
              `<p class="voice-speaker-text">${text}</p>` +
              `<div class="voice-speaker-actions">` +
              `<button type="button" class="btn voice-btn-secondary btn-sm" data-speaker-save><i data-lucide="save" aria-hidden="true"></i>Enregistrer</button>` +
              `<button type="button" class="btn voice-btn-primary btn-sm" data-speaker-tag ${compte ? "" : "disabled"}><i data-lucide="send" aria-hidden="true"></i>Envoyer à son compte</button>` +
              `</div><p class="voice-feedback is-success" data-speaker-msg hidden></p></li>`
            );
          })
          .join("");
      }
    }
    refreshIcons(root);
  }

  function initVoicePanel() {
    const root = $("[data-voice-panel]");
    if (!root) return;
    const statusUrl = root.dataset.statusUrl;
    const retranscribeUrl = root.dataset.retranscribeUrl;
    const saveUrl = root.dataset.saveUrl;
    let timer = null;
    let polls = 0;

    let lastStatut = $("[data-voice-status]", root)?.textContent || "";

    async function poll() {
      if (!statusUrl) return;
      try {
        const response = await fetch(statusUrl, { credentials: "same-origin", headers: { Accept: "application/json" } });
        const data = await response.json();
        if (data.note) {
          applyVoiceNote(root, data.note);
          const busy = data.note.statut === "en_cours" || data.note.statut === "en_attente";
          if (busy && polls < 40) {
            polls += 1;
            timer = window.setTimeout(poll, 4000);
          } else if (
            data.note.statut === "terminee" &&
            /cours|attente/i.test(lastStatut) &&
            (data.note.transcription_corrigee || data.note.transcription_brute)
          ) {
            window.location.reload();
            return;
          }
          lastStatut = data.note.statut_label || data.note.statut || lastStatut;
        }
      } catch (_) {
        if (polls < 40) {
          polls += 1;
          timer = window.setTimeout(poll, 6000);
        }
      }
    }

    $("[data-voice-retranscribe]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
      btn.classList.add("is-loading");
      try {
        const data = await postJson(retranscribeUrl, {});
        applyVoiceNote(root, data.note);
        window.clearTimeout(timer);
        timer = window.setTimeout(poll, 1500);
      } catch (error) {
        const err = $("[data-voice-error]", root);
        if (err) {
          err.hidden = false;
          err.textContent = error.message;
        }
      } finally {
        btn.disabled = false;
        btn.classList.remove("is-loading");
        refreshIcons();
      }
    });

    $("[data-voice-save]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      const text = $("[data-voice-text]", root);
      const ok = $("[data-voice-save-ok]", root);
      btn.disabled = true;
      if (ok) ok.hidden = true;
      try {
        const data = await postJson(saveUrl, {
          transcription_corrigee: text ? text.value : "",
          apply_to_entry: true,
        });
        applyVoiceNote(root, data.note);
        if (ok) {
          ok.hidden = false;
          window.setTimeout(() => {
            ok.hidden = true;
          }, 2500);
        }
      } catch (error) {
        const err = $("[data-voice-error]", root);
        if (err) {
          err.hidden = false;
          err.textContent = error.message;
        }
      } finally {
        btn.disabled = false;
      }
    });

    // Poll uniquement si traitement en cours (pas si Terminée / vide au repos)
    const initial = $("[data-voice-status]", root)?.textContent || "";
    if (/cours|attente/i.test(initial)) {
      poll();
    }

    const speakerUrl = root.dataset.speakerUrl || "";
    const speakerTagUrl = root.dataset.speakerTagUrl || "";

    async function saveSpeakerItem(item, { silent } = {}) {
      if (!speakerUrl || !item) return null;
      const index = item.dataset.speakerIndex;
      const indices = item.dataset.speakerIndices || index;
      const msg = $("[data-speaker-msg]", item);
      const body = new FormData();
      body.append("index", index);
      body.append("indices", indices);
      body.append("name", ($("[data-speaker-name]", item)?.value || "").trim());
      body.append("compte_id", $("[data-speaker-compte]", item)?.value || "");
      const photo = $("[data-speaker-photo]", item)?.files?.[0];
      if (photo) body.append("photo", photo);
      const response = await fetch(speakerUrl, {
        method: "POST",
        headers: { "X-CSRFToken": csrfToken(), Accept: "application/json" },
        credentials: "same-origin",
        body,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || "Enregistrement impossible.");
      applyVoiceNote(root, data.note);
      if (msg && !silent) {
        msg.hidden = false;
        msg.className = "voice-feedback is-success";
        msg.textContent = photo ? "Photo et nom enregistrés." : "Locuteur enregistré.";
        window.setTimeout(() => {
          msg.hidden = true;
        }, 2200);
      }
      refreshIcons(root);
      return data;
    }

    root.addEventListener("change", async (event) => {
      const photoInput = event.target.closest("[data-speaker-photo]");
      if (!photoInput || !photoInput.files || !photoInput.files[0]) return;
      const item = photoInput.closest("[data-speaker-index]");
      if (!item) return;
      const url = URL.createObjectURL(photoInput.files[0]);
      const old = $("[data-speaker-avatar]", item);
      const img = document.createElement("img");
      img.className = "voice-speaker-avatar";
      img.width = 48;
      img.height = 48;
      img.setAttribute("data-speaker-avatar", "");
      img.src = url;
      if (old) old.replaceWith(img);
      // Enregistrement auto dès qu’une photo est choisie → elle apparaît pour tous les passages combinés
      const nameInput = $("[data-speaker-name]", item);
      if (nameInput && !(nameInput.value || "").trim()) {
        nameInput.value = "Locuteur";
      }
      try {
        await saveSpeakerItem(item);
      } catch (error) {
        const msg = $("[data-speaker-msg]", item);
        if (msg) {
          msg.hidden = false;
          msg.className = "voice-feedback is-error";
          msg.textContent = error.message || "Photo non enregistrée.";
        }
      }
    });

    root.addEventListener("click", async (event) => {
      const saveBtn = event.target.closest("[data-speaker-save]");
      const tagBtn = event.target.closest("[data-speaker-tag]");
      if (!saveBtn && !tagBtn) return;
      const item = event.target.closest("[data-speaker-index]");
      if (!item) return;
      const index = item.dataset.speakerIndex;
      const msg = $("[data-speaker-msg]", item);

      if (saveBtn) {
        saveBtn.disabled = true;
        try {
          await saveSpeakerItem(item);
        } catch (error) {
          if (msg) {
            msg.hidden = false;
            msg.className = "voice-feedback is-error";
            msg.textContent = error.message || "Erreur.";
          }
        } finally {
          saveBtn.disabled = false;
          refreshIcons(root);
        }
        return;
      }

      if (tagBtn) {
        if (!speakerTagUrl || tagBtn.disabled) return;
        tagBtn.disabled = true;
        try {
          const indices = (item.dataset.speakerIndices || String(index))
            .split(",")
            .map((x) => Number(x.trim()))
            .filter((n) => !Number.isNaN(n));
          const data = await postJson(speakerTagUrl, { index: Number(index), indices });
          if (msg) {
            msg.hidden = false;
            msg.className = "voice-feedback is-success";
            msg.textContent = data.sent_to
              ? `Envoyé à @${data.sent_to}.`
              : "Notification envoyée.";
            window.setTimeout(() => { msg.hidden = true; }, 2500);
          }
        } catch (error) {
          if (msg) {
            msg.hidden = false;
            msg.className = "voice-feedback is-error";
            msg.textContent = error.message || "Envoi impossible.";
          }
        } finally {
          tagBtn.disabled = false;
          refreshIcons(root);
        }
      }
    });
  }

  function initIlluPanel() {
    const root = $("[data-illu-panel]");
    if (!root) return;
    const status = $("[data-illu-status]", root);
    const promptEl = $("[data-illu-prompt]", root);
    const quotaEl = $("[data-illu-quota]", root);
    const hero = $("[data-illu-hero]", root);
    const history = $("[data-illu-history]", root);
    const grid = history ? $(".illu-grid", history) : null;
    let pollTimer = null;

    function selectedStyle() {
      const checked = root.querySelector("[data-illu-style]:checked");
      return checked ? checked.value : "illustration";
    }

    function setStatus(msg, isError) {
      if (!status) return;
      status.textContent = msg || "";
      status.classList.toggle("is-error", Boolean(isError));
    }

    function showImage(url) {
      if (!hero || !url) return;
      hero.hidden = false;
      hero.removeAttribute("hidden");
      hero.src = url;
      const wrap = hero.closest(".illu-hero");
      if (wrap) {
        wrap.classList.remove("is-empty");
        const empty = $("[data-illu-empty]", wrap);
        if (empty) empty.hidden = true;
        const badge = $(".illu-badge", wrap);
        if (badge) {
          badge.hidden = false;
          badge.removeAttribute("hidden");
        }
      }
    }

    async function pollStatus(id) {
      const base = (root.dataset.statusBase || "/espace/illustrations/").replace(/\/?$/, "/");
      const url = `${base}${id}/statut/`;
      try {
        const response = await fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
        const data = await response.json();
        const illu = data.illustration;
        if (!illu) return;
        if (illu.statut === "en_cours" || illu.statut === "en_attente") {
          setStatus(`Génération ${illu.statut_label.toLowerCase()}… (peut prendre 30–90 s)`);
          pollTimer = window.setTimeout(() => pollStatus(id), 3000);
          return;
        }
        if (illu.statut === "terminee" && illu.url) {
          setStatus(`Illustration prête (${illu.style_label}).`);
          showImage(illu.url + "?t=" + Date.now());
          if (history) history.hidden = false;
          if (grid) {
            const card = document.createElement("article");
            card.className = "illu-card is-main";
            card.innerHTML =
              `<img src="${illu.url}?t=${Date.now()}" alt="">` +
              `<span class="illu-badge illu-badge-sm">IA · ${illu.style_label}</span>` +
              `<div class="illu-card-actions"><a class="btn btn-ghost btn-sm" href="/espace/illustrations/${illu.id}/telecharger/" download>Télécharger</a></div>`;
            grid.prepend(card);
          }
          refreshIcons();
          return;
        }
        setStatus(illu.erreur || "Génération en erreur.", true);
      } catch (error) {
        setStatus(error.message || "Erreur de suivi.", true);
      }
    }

    root.addEventListener("change", (event) => {
      if (!event.target.matches("[data-illu-style]")) return;
      $$(".illu-style", root).forEach((el) => el.classList.toggle("is-active", el.querySelector("input")?.checked));
    });

    $("[data-illu-suggest]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
      setStatus("Suggestion de style…");
      try {
        const data = await postJson(root.dataset.suggestUrl, {});
        const radio = root.querySelector(`[data-illu-style][value="${data.style}"]`);
        if (radio) {
          radio.checked = true;
          radio.dispatchEvent(new Event("change", { bubbles: true }));
        }
        const hint = $("[data-illu-style-hint]", root);
        if (hint && data.raison) hint.textContent = `Suggestion humeur : ${data.raison}`;
        setStatus(`Style suggéré : ${data.style_label}`);
      } catch (error) {
        setStatus(error.message, true);
      } finally {
        btn.disabled = false;
      }
    });

    $("[data-illu-prompt-btn]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
      setStatus("Création du prompt…");
      try {
        const data = await postJson(root.dataset.promptUrl, { style: selectedStyle() });
        if (promptEl) promptEl.value = data.prompt || "";
        setStatus("Prompt prêt — vous pouvez le modifier avant de générer.");
      } catch (error) {
        setStatus(error.message, true);
      } finally {
        btn.disabled = false;
      }
    });

    $("[data-illu-generate]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
      setStatus("Lancement de la génération…");
      window.clearTimeout(pollTimer);
      try {
        const data = await postJson(root.dataset.generateUrl, {
          style: selectedStyle(),
          prompt: promptEl ? promptEl.value : "",
        });
        if (quotaEl && typeof data.quota_left === "number") quotaEl.textContent = String(data.quota_left);
        const id = data.illustration && data.illustration.id;
        if (id) pollStatus(id);
        else setStatus("Génération lancée.");
      } catch (error) {
        setStatus(error.message, true);
        btn.disabled = false;
      } finally {
        window.setTimeout(() => { btn.disabled = false; }, 1500);
      }
    });
  }

  function initMusicPanel() {
    const root = $("[data-music-panel]");
    if (!root) return;
    const generateUrl = root.dataset.generateUrl;
    const voiceUrlDefault = root.dataset.voiceUrl || "";
    const btn = $("[data-music-generate]", root);
    const styleSel = $("[data-music-style]", root);
    const list = $("[data-music-list]", root);
    const err = $("[data-music-error]", root);
    const ok = $("[data-music-ok]", root);
    const quotaEl = $("[data-music-quota]", root);

    function bindMix(item) {
      const playBtn = $("[data-mix-play]", item);
      const stopBtn = $("[data-mix-stop]", item);
      const voice = $("[data-mix-voice]", item);
      const beat = $("[data-mix-beat]", item);
      const voiceVol = $("[data-mix-voice-vol]", item);
      const beatVol = $("[data-mix-beat-vol]", item);
      if (!playBtn || !voice || !beat) return;

      const applyVol = () => {
        voice.volume = Math.max(0, Math.min(1, Number(voiceVol?.value || 100) / 100));
        beat.volume = Math.max(0, Math.min(1, Number(beatVol?.value || 35) / 100));
      };
      voiceVol?.addEventListener("input", applyVol);
      beatVol?.addEventListener("input", applyVol);
      applyVol();

      const stopMix = () => {
        voice.pause();
        beat.pause();
        voice.currentTime = 0;
        beat.currentTime = 0;
        if (stopBtn) stopBtn.hidden = true;
        playBtn.disabled = false;
      };

      playBtn.addEventListener("click", async () => {
        stopMix();
        applyVol();
        try {
          // Démarre les deux ensemble → voix posée sur le beat
          beat.currentTime = 0;
          voice.currentTime = 0;
          await Promise.all([beat.play(), voice.play()]);
          if (stopBtn) stopBtn.hidden = false;
        } catch (e) {
          if (err) {
            err.hidden = false;
            err.textContent = "Lecture mix impossible (autorisez l’audio dans le navigateur).";
          }
        }
      });
      stopBtn?.addEventListener("click", stopMix);
      voice.addEventListener("ended", () => {
        // Laisse le beat finir ~1.5 s puis stop
        window.setTimeout(stopMix, 1500);
      });
    }

    $$(".music-item", root).forEach(bindMix);

    function renderMusicItem(m) {
      const article = document.createElement("article");
      article.className = "music-item";
      article.dataset.musicId = m.id;
      article.dataset.bpm = String(m.bpm || 80);
      const voiceUrl = m.voice_url || voiceUrlDefault;
      const beatUrl = m.url || "";
      if (voiceUrl) article.dataset.voiceUrl = voiceUrl;
      if (beatUrl) article.dataset.beatUrl = beatUrl;

      let body =
        `<div class="music-item-meta"><strong>${m.style_label || m.style || ""}</strong>` +
        `<span class="badge badge-${m.statut || "terminee"}">${m.statut_label || ""}</span>` +
        (m.bpm ? `<span class="muted small">${m.bpm} BPM</span>` : "") +
        (m.source ? `<span class="muted small">${m.source}</span>` : "") +
        `</div>`;

      if (m.mixed && beatUrl) {
        body += `<audio controls preload="none" src="${beatUrl}"></audio>` +
          `<p class="muted small">Fichier mixé (voix + beat).</p>`;
      } else if (beatUrl) {
        body +=
          `<div class="music-mix-controls">` +
          `<button type="button" class="btn btn-primary btn-sm" data-mix-play><i data-lucide="play" aria-hidden="true"></i>Écouter voix + beat</button>` +
          `<button type="button" class="btn btn-ghost btn-sm" data-mix-stop hidden>Stop</button>` +
          `<label class="music-vol"><span>Voix</span><input type="range" min="0" max="100" value="100" data-mix-voice-vol></label>` +
          `<label class="music-vol"><span>Beat</span><input type="range" min="0" max="100" value="35" data-mix-beat-vol></label>` +
          `</div>` +
          `<audio preload="none" data-mix-voice ${voiceUrl ? `src="${voiceUrl}"` : ""} hidden></audio>` +
          `<audio preload="none" data-mix-beat src="${beatUrl}" hidden></audio>`;
      }
      article.innerHTML = body;
      bindMix(article);
      return article;
    }

    btn?.addEventListener("click", async () => {
      if (!generateUrl) return;
      btn.disabled = true;
      btn.classList.add("is-loading");
      if (err) { err.hidden = true; err.textContent = ""; }
      if (ok) ok.hidden = true;
      try {
        const data = await postJson(generateUrl, {
          style: styleSel?.value || "lofi",
          prefer_hf: true,
        });
        const m = data.musique || {};
        const empty = $("[data-music-empty]", root);
        if (empty) empty.remove();
        if (list && m.id) {
          list.prepend(renderMusicItem(m));
        }
        if (quotaEl && data.quota_left != null) quotaEl.textContent = String(data.quota_left);
        if (ok) {
          ok.hidden = false;
          ok.textContent = m.mixed
            ? "Mix fichier prêt (voix + beat)."
            : "Beat prêt — lancez « Écouter voix + beat ».";
          window.setTimeout(() => { ok.hidden = true; }, 3200);
        }
        refreshIcons(root);
      } catch (error) {
        if (err) {
          err.hidden = false;
          err.textContent = error.message || "Génération impossible.";
        }
      } finally {
        btn.disabled = false;
        btn.classList.remove("is-loading");
      }
    });
  }

  function csrfToken() {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function announce(text) {
    const el = document.getElementById("a11y-status");
    if (el) el.textContent = text || "";
  }

  function espritTileLayer() {
    // Esri World Street Map — gratuit, sans clé (pas de 403 OSM/Carto)
    return window.L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 19, attribution: "Tiles &copy; Esri" }
    );
  }

  function createEspritMap(elementId, lat, lon, zoom) {
    if (!window.L) {
      console.warn("Leaflet non chargé");
      return null;
    }
    const el = document.getElementById(elementId);
    if (!el) return null;
    const z = zoom || 13;
    if (el._espritMap) {
      el._espritMap.setView([lat, lon], z);
      if (el._espritMarker) el._espritMarker.setLatLng([lat, lon]);
      else el._espritMarker = window.L.marker([lat, lon]).addTo(el._espritMap);
      window.setTimeout(() => el._espritMap.invalidateSize(true), 60);
      window.setTimeout(() => el._espritMap.invalidateSize(true), 320);
      return el._espritMap;
    }
    el.style.minHeight = el.style.minHeight || "180px";
    const map = window.L.map(el, { zoomControl: true, scrollWheelZoom: true }).setView([lat, lon], z);
    espritTileLayer().addTo(map);
    el._espritMarker = window.L.marker([lat, lon]).addTo(map);
    el._espritMap = map;
    window.setTimeout(() => map.invalidateSize(true), 60);
    window.setTimeout(() => map.invalidateSize(true), 350);
    return map;
  }

  /* ---------- Weather popup + map ---------- */
  function initWeather() {
    const dialog = document.getElementById("weather-dialog");
    const openBtn = $("[data-weather-open]");
    if (!dialog || !openBtn) return;

    const url = (window.ESPRIT_URLS && window.ESPRIT_URLS.weather) || "/espace/meteo/";
    const chip = $("[data-weather-chip]");
    const placeLabel = $("#weather-place-label");
    const errEl = $("[data-weather-error]");
    const daysEl = $("[data-weather-days]");
    const form = $("[data-weather-search]");
    const qInput = $("#weather-q");
    let lastPlace = null;

    function fillWeather(payload) {
      const w = payload.weather;
      const p = payload.place;
      lastPlace = p;
      if (placeLabel) placeLabel.textContent = p.label || p.name || "Lieu";
      const set = (sel, val) => { const n = $(sel); if (n) n.textContent = val; };
      set("[data-weather-temp]", w.temperature != null ? Math.round(w.temperature) : "—");
      set("[data-weather-desc]", w.label || "—");
      set("[data-weather-feels]", w.feels_like != null ? `${Math.round(w.feels_like)} °C` : "—");
      set("[data-weather-humidity]", w.humidity != null ? `${w.humidity} %` : "—");
      set("[data-weather-wind]", w.wind != null ? `${w.wind} km/h` : "—");
      const iconHost = $("[data-weather-icon]");
      if (iconHost) {
        iconHost.setAttribute("data-lucide", w.icon || "cloud-sun");
        refreshIcons(dialog);
      }
      if (chip) {
        chip.hidden = false;
        chip.textContent = w.temperature != null ? `${Math.round(w.temperature)}°` : "";
      }
      if (daysEl) {
        daysEl.innerHTML = (w.daily || []).map((d) => {
          const day = d.date ? new Date(d.date + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "short" }) : "—";
          return `<article class="weather-day"><span>${day}</span><strong>${d.tmin != null ? Math.round(d.tmin) : "—"}° / ${d.tmax != null ? Math.round(d.tmax) : "—"}°</strong><span>${d.label || ""}</span></article>`;
        }).join("");
      }
      if (dialog.open || dialog.hasAttribute("open")) {
        createEspritMap("weather-map", p.lat, p.lon, 12);
      }
      announce(`Météo à ${p.name || "ce lieu"} : ${w.label}, ${Math.round(w.temperature)} degrés.`);
    }

    async function loadWeather(params) {
      if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
      const qs = new URLSearchParams(params || {});
      try {
        const res = await fetch(`${url}?${qs.toString()}`, {
          headers: { Accept: "application/json" },
          credentials: "same-origin",
        });
        const raw = await res.text();
        let data = null;
        try { data = raw ? JSON.parse(raw) : null; } catch (_) {
          if (res.status === 401 || res.status === 302 || /connexion|login/i.test(raw)) {
            throw new Error("Session expirée — reconnectez-vous.");
          }
          throw new Error("Réponse météo invalide du serveur.");
        }
        if (!res.ok || !data || !data.ok) {
          throw new Error((data && data.error) || `Erreur météo (${res.status})`);
        }
        fillWeather(data);
        try { localStorage.setItem("esprithub_weather_place", JSON.stringify(data.place)); } catch (_) {}
        return data;
      } catch (error) {
        if (errEl) {
          errEl.hidden = false;
          errEl.textContent = error.message || "Météo indisponible (Internet / firewall ?).";
        }
        return null;
      }
    }

    async function openDialog() {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
      openBtn.setAttribute("aria-expanded", "true");
      let saved = null;
      try { saved = JSON.parse(localStorage.getItem("esprithub_weather_place") || "null"); } catch (_) {}
      if (saved && saved.lat != null) {
        if (qInput) qInput.value = saved.name || "";
        await loadWeather({ lat: saved.lat, lon: saved.lon, q: saved.name || "" });
      } else {
        await loadWeather({ q: "Sidi Bou Said" });
      }
      if (lastPlace) {
        createEspritMap("weather-map", lastPlace.lat, lastPlace.lon, 12);
      }
    }

    function closeDialog() {
      if (typeof dialog.close === "function") dialog.close();
      else dialog.removeAttribute("open");
      openBtn.setAttribute("aria-expanded", "false");
      openBtn.focus();
    }

    openBtn.addEventListener("click", openDialog);
    dialog.querySelectorAll("[data-weather-close]").forEach((btn) => btn.addEventListener("click", closeDialog));
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); closeDialog(); });

    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const q = (qInput && qInput.value.trim()) || "Sidi Bou Said";
        loadWeather({ q }).then((data) => {
          if (data && data.place) createEspritMap("weather-map", data.place.lat, data.place.lon, 12);
        });
      });
    }
    const geoBtn = $("[data-weather-geo]");
    if (geoBtn) {
      geoBtn.addEventListener("click", () => {
        if (!navigator.geolocation) {
          if (errEl) { errEl.hidden = false; errEl.textContent = "Géolocalisation non supportée."; }
          return;
        }
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            loadWeather({ lat: pos.coords.latitude, lon: pos.coords.longitude, q: "Ma position" }).then((data) => {
              if (data && data.place) createEspritMap("weather-map", data.place.lat, data.place.lon, 12);
            });
          },
          () => { if (errEl) { errEl.hidden = false; errEl.textContent = "Position refusée."; } },
          { enableHighAccuracy: false, timeout: 8000 }
        );
      });
    }

    // Prefetch chip only (pas de carte tant que popup fermée)
    loadWeather({ q: "Sidi Bou Said" });
  }

  /* ---------- Carte intégrée champ Lieu (formulaire entrée) ---------- */
  function initLocationMap() {
    const root = $("[data-location-map]");
    if (!root || !window.L) return;
    const inputId = root.getAttribute("data-input-id");
    const input = inputId ? document.getElementById(inputId) : null;
    const status = root.querySelector("[data-location-status]");
    const url = (window.ESPRIT_URLS && window.ESPRIT_URLS.weather) || "/espace/meteo/";
    const searchBtn = root.querySelector("[data-location-search]");
    const geoBtn = root.querySelector("[data-location-geo]");

    async function showPlace(params) {
      if (status) status.textContent = "Chargement de la carte…";
      try {
        const qs = new URLSearchParams(params);
        const res = await fetch(`${url}?${qs.toString()}`, { headers: { Accept: "application/json" } });
        const data = await res.json();
        if (!res.ok || !data.ok) throw new Error((data && data.error) || "Lieu introuvable");
        const p = data.place;
        if (input && p.name) input.value = p.name;
        createEspritMap("entry-location-map", p.lat, p.lon, 14);
        if (status) {
          status.textContent = `${p.label || p.name} · ${data.weather ? Math.round(data.weather.temperature) + "°C" : ""}`.trim();
        }
      } catch (error) {
        if (status) status.textContent = error.message || "Carte indisponible.";
      }
    }

    searchBtn && searchBtn.addEventListener("click", () => {
      const q = (input && input.value.trim()) || "Sidi Bou Said";
      showPlace({ q });
    });
    geoBtn && geoBtn.addEventListener("click", () => {
      if (!navigator.geolocation) {
        if (status) status.textContent = "Géolocalisation non supportée.";
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => showPlace({ lat: pos.coords.latitude, lon: pos.coords.longitude, q: "Ma position" }),
        () => { if (status) status.textContent = "Position refusée."; }
      );
    });
    if (input && input.value.trim()) {
      showPlace({ q: input.value.trim() });
    } else {
      createEspritMap("entry-location-map", 36.8686, 10.3417, 11);
      if (status) status.textContent = "Carte par défaut : Sidi Bou Saïd. Modifiez le lieu puis « Afficher sur la carte ».";
    }
  }

  /* ---------- Centre d’accessibilité ---------- */
  function initA11yPanel() {
    const root = $("[data-a11y]");
    if (!root) return;
    const drawer = $("#a11y-drawer");
    const backdrop = root.querySelector("[data-a11y-backdrop]");
    const toggles = () => Array.from(document.querySelectorAll("[data-a11y-toggle]"));
    const html = document.documentElement;
    const KEY = "esprithub_a11y";
    const BOOL_KEYS = [
      "contrast", "dark", "grayscale", "underline", "readableFont", "alignLeft",
      "strongFocus", "bigTargets", "simpleNav", "motion", "reduceFx", "comfort",
      "highlightHeadings", "highlightControls", "reading", "hideDeco",
    ];
    const DEFAULTS = {
      fontScale: 100,
      letterSpacing: 0,
      lineHeight: 0,
      wordSpacing: 0,
      colorFilter: "none",
      theme: "default",
      contrast: false,
      dark: false,
      grayscale: false,
      underline: false,
      readableFont: false,
      alignLeft: false,
      strongFocus: false,
      bigTargets: false,
      simpleNav: false,
      motion: false,
      reduceFx: false,
      comfort: false,
      highlightHeadings: false,
      highlightControls: false,
      reading: false,
      hideDeco: false,
    };
    let lastFocus = null;

    function clamp(n, min, max) {
      return Math.min(max, Math.max(min, n));
    }

    function normalize(raw) {
      const s = Object.assign({}, DEFAULTS, raw || {});
      // Migration ancien format { font: 0|1|2 }
      if (raw && raw.fontScale == null && raw.font != null) {
        s.fontScale = 100 + clamp(Number(raw.font) || 0, 0, 2) * 25;
      }
      s.fontScale = clamp(Math.round(Number(s.fontScale) / 10) * 10, 100, 200);
      s.letterSpacing = clamp(Number(s.letterSpacing) || 0, 0, 8);
      s.lineHeight = clamp(Number(s.lineHeight) || 0, 0, 8);
      s.wordSpacing = clamp(Number(s.wordSpacing) || 0, 0, 8);
      if (!["none", "protanopia", "deuteranopia", "tritanopia"].includes(s.colorFilter)) s.colorFilter = "none";
      if (!["default", "soft", "high"].includes(s.theme)) s.theme = "default";
      BOOL_KEYS.forEach((k) => { s[k] = !!s[k]; });
      return s;
    }

    function load() {
      try { return normalize(JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (_) { return normalize({}); }
    }

    function persist(s) {
      try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (_) {}
    }

    function activeCount(s) {
      let n = 0;
      if (s.fontScale !== 100) n += 1;
      if (s.letterSpacing) n += 1;
      if (s.lineHeight) n += 1;
      if (s.wordSpacing) n += 1;
      if (s.colorFilter !== "none") n += 1;
      if (s.theme !== "default") n += 1;
      BOOL_KEYS.forEach((k) => { if (s[k]) n += 1; });
      return n;
    }

    function apply(s) {
      const scale = (s.fontScale || 100) / 100;
      html.style.setProperty("--accessibility-font-scale", String(scale));
      html.style.setProperty("--accessibility-letter-spacing", s.letterSpacing ? `${(s.letterSpacing * 0.02).toFixed(3)}em` : "normal");
      html.style.setProperty("--accessibility-word-spacing", s.wordSpacing ? `${(s.wordSpacing * 0.05).toFixed(3)}em` : "normal");
      html.style.setProperty("--accessibility-line-height", s.lineHeight ? String(1.4 + s.lineHeight * 0.1) : "normal");

      BOOL_KEYS.forEach((k) => {
        const map = {
          contrast: "a11y-contrast",
          dark: "a11y-dark",
          grayscale: "a11y-grayscale",
          underline: "a11y-underline",
          readableFont: "a11y-readable",
          alignLeft: "a11y-align-left",
          strongFocus: "a11y-strong-focus",
          bigTargets: "a11y-big-targets",
          simpleNav: "a11y-simple-nav",
          motion: "a11y-motion",
          reduceFx: "a11y-reduce-fx",
          comfort: "a11y-comfort",
          highlightHeadings: "a11y-highlight-headings",
          highlightControls: "a11y-highlight-controls",
          reading: "a11y-reading",
          hideDeco: "a11y-hide-deco",
        };
        html.classList.toggle(map[k], !!s[k]);
      });

      ["a11y-filter-protanopia", "a11y-filter-deuteranopia", "a11y-filter-tritanopia"].forEach((c) => html.classList.remove(c));
      if (s.colorFilter && s.colorFilter !== "none" && !s.grayscale) {
        html.classList.add(`a11y-filter-${s.colorFilter}`);
      }

      html.classList.remove("a11y-theme-soft", "a11y-theme-high");
      if (s.theme === "soft") html.classList.add("a11y-theme-soft");
      if (s.theme === "high") html.classList.add("a11y-theme-high");

      syncControls(s);
    }

    function syncControls(s) {
      const count = activeCount(s);
      document.querySelectorAll("[data-a11y-count]").forEach((el) => {
        el.textContent = String(count);
        el.hidden = count === 0;
      });
      root.querySelectorAll("[data-a11y-count-label]").forEach((el) => {
        el.textContent = String(count);
      });

      const fontRange = root.querySelector("[data-a11y-font-range]");
      const fontValue = root.querySelector("[data-a11y-font-value]");
      if (fontRange) {
        fontRange.value = String(s.fontScale);
        fontRange.setAttribute("aria-valuetext", `${s.fontScale} pour cent`);
      }
      if (fontValue) fontValue.textContent = `${s.fontScale} %`;

      root.querySelectorAll("[data-a11y-pref]").forEach((input) => {
        const key = input.getAttribute("data-a11y-pref");
        input.checked = !!s[key];
        const label = root.querySelector(`[data-state-for="${key}"]`);
        if (label) label.textContent = input.checked ? "Activé" : "Désactivé";
      });

      root.querySelectorAll("[data-a11y-range-pref]").forEach((input) => {
        const key = input.getAttribute("data-a11y-range-pref");
        input.value = String(s[key] || 0);
      });

      const filterSel = root.querySelector('[data-a11y-select-pref="colorFilter"]');
      if (filterSel) filterSel.value = s.colorFilter || "none";

      root.querySelectorAll("[data-a11y-theme]").forEach((btn) => {
        const t = btn.getAttribute("data-a11y-theme");
        btn.setAttribute("aria-pressed", String(t === s.theme));
      });
    }

    function save(next, message) {
      const s = normalize(next);
      persist(s);
      apply(s);
      if (message) announce(message);
    }

    let prefs = load();
    apply(prefs);

    function setOpen(open) {
      if (!drawer) return;
      const toggleBtns = toggles();
      if (open) {
        lastFocus = document.activeElement;
        drawer.hidden = false;
        if (backdrop) backdrop.hidden = false;
        document.body.classList.add("a11y-drawer-open");
        toggleBtns.forEach((btn) => btn.setAttribute("aria-expanded", "true"));
        const closeBtn = drawer.querySelector("[data-a11y-close]");
        window.setTimeout(() => (closeBtn || drawer).focus(), 10);
        announce("Centre d’accessibilité ouvert");
        refreshIcons(drawer);
      } else {
        drawer.hidden = true;
        if (backdrop) backdrop.hidden = true;
        document.body.classList.remove("a11y-drawer-open");
        toggleBtns.forEach((btn) => btn.setAttribute("aria-expanded", "false"));
        announce("Centre d’accessibilité fermé");
        if (lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
        else if (toggleBtns[0]) toggleBtns[0].focus();
      }
    }

    document.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-a11y-toggle]");
      if (!btn || !btn.hasAttribute("data-a11y-toggle")) return;
      e.preventDefault();
      setOpen(!!drawer.hidden);
    });
    root.querySelectorAll("[data-a11y-close]").forEach((b) => b.addEventListener("click", () => setOpen(false)));
    backdrop && backdrop.addEventListener("click", () => setOpen(false));

    root.querySelectorAll("[data-a11y-acc]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const section = btn.closest("[data-a11y-section]");
        if (!section) return;
        const open = !section.classList.contains("is-open");
        section.classList.toggle("is-open", open);
        btn.setAttribute("aria-expanded", String(open));
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && drawer && !drawer.hidden) {
        e.preventDefault();
        setOpen(false);
      }
      if (!drawer || drawer.hidden || e.key !== "Tab") return;
      const focusables = drawer.querySelectorAll(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      );
      const list = Array.from(focusables).filter((el) => el.offsetParent !== null || el === document.activeElement);
      if (!list.length) return;
      const first = list[0];
      const last = list[list.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    });

    const fontRange = root.querySelector("[data-a11y-font-range]");
    const fontDown = root.querySelector("[data-a11y-font-down]");
    const fontUp = root.querySelector("[data-a11y-font-up]");

    function setFont(scale) {
      prefs = Object.assign({}, prefs, { fontScale: clamp(scale, 100, 200) });
      save(prefs, `Taille du texte : ${prefs.fontScale} %`);
    }
    fontRange && fontRange.addEventListener("input", () => setFont(Number(fontRange.value)));
    fontDown && fontDown.addEventListener("click", () => setFont((prefs.fontScale || 100) - 10));
    fontUp && fontUp.addEventListener("click", () => setFont((prefs.fontScale || 100) + 10));

    root.querySelectorAll("[data-a11y-pref]").forEach((input) => {
      input.addEventListener("change", () => {
        const key = input.getAttribute("data-a11y-pref");
        prefs = Object.assign({}, prefs, { [key]: input.checked });
        save(prefs, input.checked ? "Option activée" : "Option désactivée");
      });
    });

    root.querySelectorAll("[data-a11y-range-pref]").forEach((input) => {
      input.addEventListener("input", () => {
        const key = input.getAttribute("data-a11y-range-pref");
        prefs = Object.assign({}, prefs, { [key]: Number(input.value) || 0 });
        save(prefs, "Espacement mis à jour");
      });
    });

    const filterSel = root.querySelector('[data-a11y-select-pref="colorFilter"]');
    filterSel && filterSel.addEventListener("change", () => {
      prefs = Object.assign({}, prefs, { colorFilter: filterSel.value || "none" });
      save(prefs, "Filtre de perception mis à jour");
    });

    root.querySelectorAll("[data-a11y-theme]").forEach((btn) => {
      btn.addEventListener("click", () => {
        prefs = Object.assign({}, prefs, { theme: btn.getAttribute("data-a11y-theme") || "default" });
        save(prefs, "Thème appliqué");
      });
    });

    const resetBtn = root.querySelector("[data-a11y-reset]");
    resetBtn && resetBtn.addEventListener("click", () => {
      prefs = normalize({});
      save(prefs, "Préférences d’accessibilité réinitialisées");
    });

    const search = root.querySelector("[data-a11y-search]");
    search && search.addEventListener("input", () => {
      const q = (search.value || "").trim().toLowerCase();
      root.querySelectorAll("[data-a11y-item]").forEach((item) => {
        const keys = (item.getAttribute("data-keywords") || "") + " " + (item.textContent || "");
        const match = !q || keys.toLowerCase().includes(q);
        item.classList.toggle("is-filtered-out", !match);
      });
      root.querySelectorAll("[data-a11y-section]").forEach((sec) => {
        const visible = sec.querySelectorAll("[data-a11y-item]:not(.is-filtered-out)").length;
        sec.hidden = !!q && visible === 0;
        if (q && visible) {
          sec.classList.add("is-open");
          const acc = sec.querySelector("[data-a11y-acc]");
          if (acc) acc.setAttribute("aria-expanded", "true");
        }
      });
    });
  }

  /* ---------- In-app AI assistant ---------- */
  function initAssistant() {
    const root = $("[data-assistant]");
    if (!root) return;
    const panel = $("#assistant-panel");
    const toggle = $("[data-assistant-toggle]");
    const form = $("[data-assistant-form]");
    const input = $("[data-assistant-input]");
    const log = $("[data-assistant-messages]");
    const err = $("[data-assistant-error]");
    const sendBtn = $("[data-assistant-send]");
    const url = (window.ESPRIT_URLS && window.ESPRIT_URLS.assistant) || "/espace/assistant/";
    const history = [];

    function setOpen(open) {
      if (!panel || !toggle) return;
      panel.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      if (open) {
        input && input.focus();
        announce("Assistant ouvert");
      } else {
        announce("Assistant fermé");
        toggle.focus();
      }
    }

    function addBubble(text, who) {
      const div = document.createElement("div");
      div.className = `assistant-bubble is-${who}`;
      div.textContent = text;
      log.appendChild(div);
      log.scrollTop = log.scrollHeight;
    }

    toggle && toggle.addEventListener("click", () => setOpen(panel.hidden));
    root.querySelectorAll("[data-assistant-close]").forEach((b) => b.addEventListener("click", () => setOpen(false)));

    form && form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const message = (input.value || "").trim();
      if (!message) return;
      if (err) { err.hidden = true; err.textContent = ""; }
      addBubble(message, "user");
      history.push({ role: "user", content: message });
      input.value = "";
      if (sendBtn) {
        sendBtn.classList.add("is-loading");
        sendBtn.setAttribute("aria-busy", "true");
        sendBtn.disabled = true;
      }
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken(),
            Accept: "application/json",
          },
          body: JSON.stringify({ message, history }),
        });
        const data = await res.json();
        if (!res.ok || !data.ok) throw new Error((data && data.error) || "Échec assistant");
        addBubble(data.answer, "bot");
        history.push({ role: "assistant", content: data.answer });
        announce("Réponse de l’assistant reçue");
      } catch (error) {
        if (err) {
          err.hidden = false;
          err.textContent = error.message || "Assistant indisponible.";
        }
      } finally {
        if (sendBtn) {
          sendBtn.classList.remove("is-loading");
          sendBtn.removeAttribute("aria-busy");
          sendBtn.disabled = false;
        }
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && panel && !panel.hidden) setOpen(false);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    refreshIcons();
    $$("a.is-active").forEach((link) => link.setAttribute("aria-current", "page"));
    linkFieldErrors();
    initDismiss();
    initPasswordToggles();
    initConfirm();
    initLoadingForms();
    initGuards();
    initToggles();
    initSearchShortcut();
    initAutoSubmit();
    initFilterPanel();
    initPreviews();
    initRecorder();
    initAiForm();
    initAiPrompt();
    initVoicePanel();
    initIlluPanel();
    initMusicPanel();
    initWeather();
    initAssistant();
    initLocationMap();
    initA11yPanel();
    initPhotoModule();
  });

  function initPhotoModule() {
    const drop = $("[data-dropzone]");
    const fileInput = drop && drop.querySelector('input[type="file"]');
    const preview = $("[data-upload-preview]");
    if (drop && fileInput) {
      const showPreview = (file) => {
        if (!preview || !file || !file.type.startsWith("image/")) return;
        const url = URL.createObjectURL(file);
        preview.hidden = false;
        preview.innerHTML = `<img src="${url}" alt="Aperçu">`;
      };
      fileInput.addEventListener("change", () => showPreview(fileInput.files?.[0]));
      ["dragenter", "dragover"].forEach((evt) => {
        drop.addEventListener(evt, (e) => {
          e.preventDefault();
          drop.classList.add("is-drag");
        });
      });
      ["dragleave", "drop"].forEach((evt) => {
        drop.addEventListener(evt, (e) => {
          e.preventDefault();
          drop.classList.remove("is-drag");
        });
      });
      drop.addEventListener("drop", (e) => {
        const file = e.dataTransfer?.files?.[0];
        if (!file) return;
        const dt = new DataTransfer();
        dt.items.add(file);
        fileInput.files = dt.files;
        showPreview(file);
      });
    }

    const stage = $("[data-photo-stage]");
    const img = stage && $("#photo-img", stage);
    const form = $("[data-face-add]");
    if (stage && img && form) {
      img.style.cursor = "crosshair";
      img.addEventListener("click", (event) => {
        const rect = img.getBoundingClientRect();
        const x = ((event.clientX - rect.left) / rect.width) * 100;
        const y = ((event.clientY - rect.top) / rect.height) * 100;
        const xInput = form.querySelector('[name="x"]');
        const yInput = form.querySelector('[name="y"]');
        const wInput = form.querySelector('[name="largeur"]');
        const hInput = form.querySelector('[name="hauteur"]');
        const left = Math.max(0, x - 12);
        const top = Math.max(0, y - 16);
        if (xInput) xInput.value = left.toFixed(1);
        if (yInput) yInput.value = top.toFixed(1);
        if (wInput) wInput.value = "24";
        if (hInput) hInput.value = "32";
        let preview = stage.querySelector(".face-box-preview");
        if (!preview) {
          preview = document.createElement("span");
          preview.className = "face-box face-box-preview";
          preview.innerHTML = '<span class="face-num">+</span><span class="face-label">Nouveau</span>';
          stage.appendChild(preview);
        }
        preview.style.left = `${left}%`;
        preview.style.top = `${top}%`;
        preview.style.width = "24%";
        preview.style.height = "32%";
        const details = form.closest("details");
        if (details) details.open = true;
        form.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }

    const detectForm = $("[data-detect-form]");
    if (detectForm) {
      detectForm.addEventListener("submit", () => {
        const btn = detectForm.querySelector('button[type="submit"]');
        if (btn && !btn.disabled) btn.classList.add("is-loading");
      });
    }

    const detectUrl = stage && stage.dataset.detectUrl;
    if (detectUrl) {
      const tick = async () => {
        try {
          const res = await fetch(detectUrl, { headers: { Accept: "application/json" } });
          const data = await res.json();
          if (data.done) {
            window.location.reload();
            return;
          }
        } catch (_) {}
        window.setTimeout(tick, 1500);
      };
      window.setTimeout(tick, 1200);
    }
  }
})();



