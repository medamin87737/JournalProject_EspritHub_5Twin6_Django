(function () {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function refreshIcons() {
    if (window.lucide) window.lucide.createIcons();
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

  /* ---------- Voice recorder + Groq Whisper fill Contenu ---------- */
  function formatTime(seconds) {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function initRecorder() {
    const root = $("[data-recorder]");
    if (!root) return;
    const fileInput = document.getElementById(root.dataset.audioInput);
    const textArea = document.getElementById(root.dataset.textInput);
    const startBtn = $("[data-rec-start]", root);
    const stopBtn = $("[data-rec-stop]", root);
    const discardBtn = $("[data-rec-discard]", root);
    const timer = $("[data-rec-timer]", root);
    const status = $("[data-rec-status]", root);
    const player = $("[data-rec-player]", root);
    const fillToggle = $("[data-rec-fill-content]", root);
    const unsupported = $("[data-rec-unsupported]", root);
    const transcribeUrl = root.dataset.transcribeUrl || "";

    if (!navigator.mediaDevices || !window.MediaRecorder) {
      startBtn.disabled = true;
      unsupported.hidden = false;
      return;
    }

    let recorder, stream, chunks = [], startedAt = 0, ticker;

    function setState(state) {
      root.dataset.state = state;
      startBtn.hidden = state === "recording" || state === "transcribing";
      stopBtn.hidden = state !== "recording";
      discardBtn.hidden = state !== "recorded";
      player.hidden = state !== "recorded";
      startBtn.disabled = state === "transcribing";
    }

    async function fillContentFromWhisper(file) {
      if (!transcribeUrl || !fillToggle || !fillToggle.checked || !textArea) return;
      status.textContent = "Transcription complète en cours (Whisper)…";
      setState("transcribing");
      const body = new FormData();
      body.append("audio", file, file.name);
      try {
        const response = await fetch(transcribeUrl, {
          method: "POST",
          headers: { "X-CSRFToken": csrfToken(), Accept: "application/json" },
          credentials: "same-origin",
          body,
        });
        let data = {};
        try {
          data = await response.json();
        } catch (_) {
          data = {};
        }
        if (!response.ok || data.ok === false) {
          throw new Error(data.error || "La transcription a échoué.");
        }
        const transcript = (data.text || "").trim();
        if (!transcript) {
          status.textContent = "Aucune parole détectée. Réessayez en parlant clairement.";
          setState("recorded");
          return;
        }
        const existing = (textArea.value || "").trim();
        // Remplace la dictée partielle éventuelle : si le contenu est vide ou très court, on met le texte Whisper complet.
        // Sinon on ajoute la transcription complète en dessous pour ne rien perdre.
        if (!existing) {
          textArea.value = transcript;
        } else if (transcript.includes(existing) || existing.length < 40) {
          textArea.value = transcript;
        } else if (!existing.includes(transcript)) {
          textArea.value = `${existing}\n\n${transcript}`;
        }
        textArea.dispatchEvent(new Event("input", { bubbles: true }));
        status.textContent = `Transcription complète prête (${data.source || "Whisper"}). Vérifiez le champ Contenu.`;
      } catch (error) {
        status.textContent = error.message || "Transcription impossible. L’audio est quand même joint.";
      }
      setState("recorded");
    }

    startBtn.addEventListener("click", async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch (error) {
        status.textContent = "Accès au micro refusé. Autorisez le micro dans votre navigateur ou importez un fichier audio.";
        return;
      }
      chunks = [];
      const preferred = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
      recorder = preferred ? new MediaRecorder(stream, { mimeType: preferred }) : new MediaRecorder(stream);
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const type = recorder.mimeType || "audio/webm";
        const extension = type.includes("ogg") ? "ogg" : type.includes("mp4") ? "m4a" : "webm";
        const blob = new Blob(chunks, { type });
        const file = new File([blob], `note-vocale-${Date.now()}.${extension}`, { type });
        try {
          const transfer = new DataTransfer();
          transfer.items.add(file);
          fileInput.files = transfer.files;
          fileInput.dispatchEvent(new Event("change", { bubbles: true }));
          status.textContent = "Note vocale prête.";
        } catch (error) {
          status.textContent = "Votre navigateur ne permet pas de joindre l’enregistrement automatiquement. Importez un fichier audio.";
        }
        player.src = URL.createObjectURL(blob);
        setState("recorded");
        await fillContentFromWhisper(file);
      };
      recorder.start(1000);
      startedAt = Date.now();
      timer.textContent = "00:00";
      ticker = window.setInterval(() => { timer.textContent = formatTime((Date.now() - startedAt) / 1000); }, 500);
      status.textContent = "Enregistrement en cours… Parlez clairement, puis Arrêter.";
      setState("recording");
    });

    stopBtn.addEventListener("click", () => {
      window.clearInterval(ticker);
      if (recorder && recorder.state !== "inactive") recorder.stop();
    });

    discardBtn.addEventListener("click", () => {
      fileInput.value = "";
      player.removeAttribute("src");
      timer.textContent = "00:00";
      status.textContent = "Enregistrement supprimé.";
      setState("idle");
    });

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
      const url =
        action === "aide"
          ? root.dataset.urlAide
          : action === "tags"
            ? root.dataset.urlTags
            : action === "mood"
              ? root.dataset.urlMood
              : action === "title"
                ? root.dataset.urlTitle
                : root.dataset.urlIntentions;
      if (!url) return;

      button.disabled = true;
      setAiStatus(status, "Gemini réfléchit…");
      results.hidden = true;
      results.innerHTML = "";

      try {
        const data = await postJson(url, formPayload(root));
        if (action === "aide") {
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
        } else if (action === "title" && data.title) {
          const titleInput = document.querySelector("#id_title");
          if (titleInput) {
            titleInput.value = data.title;
            titleInput.dispatchEvent(new Event("input", { bubbles: true }));
          }
          setAiStatus(status, `Titre appliqué : « ${data.title} »`);
        } else if (action === "intentions") {
          const list = data.intentions || [];
          if (list.length === 0) {
            setAiStatus(status, "Aucun objectif ou intention d'action repéré dans le texte.");
          } else {
            setAiStatus(status, "Cliquez sur un objectif pour créer automatiquement un rappel :");
            list.forEach((item) => {
              const li = document.createElement("li");
              const btn = document.createElement("button");
              btn.type = "button";
              btn.className = "ai-suggest";
              btn.innerHTML = `<strong>${item.title}</strong> — <span class="muted">${item.note}</span> (Créer un rappel)`;
              btn.addEventListener("click", async () => {
                const urlRem = root.dataset.urlReminder;
                if (!urlRem) return;
                try {
                  const res = await postJson(urlRem, { title: item.title, note: item.note });
                  if (res.ok) {
                    btn.disabled = true;
                    btn.innerHTML = `✅ Rappel créé : ${item.title}`;
                  }
                } catch (e) {
                  alert("Erreur lors de la création du rappel : " + e.message);
                }
              });
              li.appendChild(btn);
              results.appendChild(li);
            });
            results.hidden = false;
          }
        }
        refreshIcons();
      } catch (error) {
        setAiStatus(status, error.message || "Erreur IA.", true);
      } finally {
        button.disabled = false;
      }
    });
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
    const meta = $("[data-voice-meta]", root);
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
    if (resume) {
      if (note.resume) {
        resume.hidden = false;
        resume.innerHTML = `<strong>Résumé :</strong> ${note.resume}`;
      }
    }
    if (meta) {
      const bits = [];
      if (note.langue_label) {
        bits.push(`<span class="voice-chip">Langue : ${note.langue_label}</span>`);
      }
      const sent = note.sentiment_voix || {};
      const label = sent.label || "";
      const key = sent.key || sent.label_en || "neutral";
      const raison = sent.raison ? ` <small> — ${sent.raison}</small>` : "";
      if (label) {
        bits.push(
          `<span class="voice-sentiment is-${key}" data-voice-sentiment>` +
            `<i data-lucide="heart-pulse" aria-hidden="true"></i>` +
            `Sentiment voix : <strong>${label}</strong>${raison}</span>`
        );
      }
      meta.innerHTML = bits.join("");
      refreshIcons();
    }
    if (dia && speakers) {
      const list = note.diarisation || [];
      if (list.length) {
        dia.hidden = false;
        speakers.innerHTML = list
          .map((u) => `<li><strong>${u.speaker || "Locuteur"}</strong> — ${u.text || ""}</li>`)
          .join("");
      }
    }
  }

  function initVoicePanel() {
    const root = $("[data-voice-panel]");
    if (!root) return;
    const statusUrl = root.dataset.statusUrl;
    const retranscribeUrl = root.dataset.retranscribeUrl;
    const saveUrl = root.dataset.saveUrl;
    let timer = null;

    let lastStatut = $("[data-voice-status]", root)?.textContent || "";

    async function poll() {
      if (!statusUrl) return;
      try {
        const response = await fetch(statusUrl, { credentials: "same-origin", headers: { Accept: "application/json" } });
        const data = await response.json();
        if (data.note) {
          applyVoiceNote(root, data.note);
          if (data.note.statut === "en_cours" || data.note.statut === "en_attente") {
            timer = window.setTimeout(poll, 2500);
          } else if (
            data.note.statut === "terminee" &&
            /cours|attente/i.test(lastStatut) &&
            (data.note.transcription_corrigee || data.note.transcription_brute)
          ) {
            // Recharge pour afficher le texte fusionné dans l’entrée
            window.location.reload();
            return;
          }
          lastStatut = data.note.statut_label || data.note.statut || lastStatut;
        }
      } catch (_) {
        timer = window.setTimeout(poll, 4000);
      }
    }

    $("[data-voice-retranscribe]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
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
        refreshIcons();
      }
    });

    $("[data-voice-save]", root)?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      const text = $("[data-voice-text]", root);
      btn.disabled = true;
      try {
        const data = await postJson(saveUrl, {
          transcription_corrigee: text ? text.value : "",
          apply_to_entry: true,
        });
        applyVoiceNote(root, data.note);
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

    const initial = $("[data-voice-status]", root)?.textContent || "";
    if (/cours|attente/i.test(initial) || !($("[data-voice-text]", root)?.value || "").trim()) {
      poll();
    }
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
    initPreviews();
    initRecorder();
    initAiForm();
    initAiPrompt();
    initVoicePanel();
    initIlluPanel();
  });
})();



