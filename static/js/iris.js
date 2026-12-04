(function () {
  const token = document.querySelector('meta[name="csrf-token"]');
  const csrf = token ? token.getAttribute("content") : "";

  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/service-worker.js").catch((error) => {
      console.error("Não foi possível registrar o service worker do Iris.", error);
    });
  }

  const installButton = document.querySelector("[data-install-app]");
  const installDialog = document.querySelector("[data-install-dialog]");
  [installDialog, document.querySelector("[data-emergency-dialog]")].forEach((dialog) => {
    if (!dialog) return;
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      dialog.close();
    });
    dialog.addEventListener("click", (event) => {
      const bounds = dialog.getBoundingClientRect();
      const outside =
        event.clientX < bounds.left || event.clientX > bounds.right ||
        event.clientY < bounds.top || event.clientY > bounds.bottom;
      if (outside) dialog.close();
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const dialog = document.querySelector("[data-install-dialog][open], [data-emergency-dialog][open]");
    if (!dialog) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    dialog.close();
  }, true);
  if (installButton) {
    const installed = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    let installPrompt = null;
    installButton.hidden = installed;

    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      installPrompt = event;
      installButton.textContent = "Instalar app";
      installButton.hidden = false;
    });

    window.addEventListener("appinstalled", () => {
      installPrompt = null;
      installButton.hidden = true;
    });

    installButton.addEventListener("click", async () => {
      if (installPrompt) {
        const prompt = installPrompt;
        installPrompt = null;
        await prompt.prompt();
        const choice = await prompt.userChoice;
        if (choice.outcome === "accepted") installButton.hidden = true;
        return;
      }

      if (!installDialog || typeof installDialog.showModal !== "function") return;
      const instructions = installDialog.querySelector("[data-install-instructions]");
      const userAgent = navigator.userAgent;
      const isAppleMobile = /iPhone|iPad|iPod/.test(userAgent) ||
        (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      if (instructions) {
        if (isAppleMobile) {
          instructions.textContent = "No Safari, toque em Compartilhar e escolha Adicionar à Tela de Início.";
        } else if (/Android/i.test(userAgent)) {
          instructions.textContent = "No Chrome, abra o menu ⋮ e escolha Instalar app ou Adicionar à tela inicial.";
        } else {
          instructions.textContent = "No Chrome ou Edge, use o ícone de instalação na barra de endereço ou escolha Instalar app no menu do navegador. A opção depende do navegador e de uma conexão segura (HTTPS ou localhost).";
        }
      }
      installDialog.showModal();
    });

    const closeInstallDialog = installDialog && installDialog.querySelector("[data-install-close]");
    if (closeInstallDialog) closeInstallDialog.addEventListener("click", () => installDialog.close());
  }

  document.querySelectorAll("[data-menu-open]").forEach((button) => {
    button.addEventListener("click", () => {
      const menu = document.querySelector("[data-menu]");
      if (!menu) return;
      menu.classList.toggle("is-open");
      button.setAttribute("aria-expanded", menu.classList.contains("is-open") ? "true" : "false");
    });
  });

  document.querySelectorAll("[data-longpress]").forEach((el) => {
    let timer = null;
    let clickTimer = null;
    let clickCount = 0;
    let fired = false;
    const start = (event) => {
      fired = false;
      timer = window.setTimeout(() => {
        fired = true;
        window.location.href = el.getAttribute("data-longpress");
      }, 700);
    };
    const cancel = () => window.clearTimeout(timer);
    el.addEventListener("pointerdown", start);
    el.addEventListener("pointerup", cancel);
    el.addEventListener("pointerleave", cancel);
    el.addEventListener("pointercancel", cancel);
    el.addEventListener("click", (event) => {
      if (fired) {
        event.preventDefault();
        return;
      }
      if (!el.hasAttribute("data-emergency-trigger")) return;
      event.preventDefault();
      clickCount += 1;
      window.clearTimeout(clickTimer);
      if (clickCount === 3) {
        clickCount = 0;
        const emergencyDialog = document.querySelector("[data-emergency-dialog]");
        if (emergencyDialog && typeof emergencyDialog.showModal === "function") emergencyDialog.showModal();
        return;
      }
      clickTimer = window.setTimeout(() => {
        clickCount = 0;
        window.location.href = el.href;
      }, 700);
    });
    el.addEventListener("contextmenu", (event) => event.preventDefault());
  });

  const exitUrl = document.body.getAttribute("data-exit-url");
  function leaveSupport(event) {
    if (event) event.preventDefault();
    if (!exitUrl) {
      window.location.replace("/inicio");
      return;
    }
    const body = new URLSearchParams();
    body.set("csrf_token", csrf);
    fetch(exitUrl, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
      keepalive: true,
      credentials: "same-origin",
    }).finally(() => window.location.replace("/inicio"));
  }
  if (document.body.hasAttribute("data-quick-exit")) {
    document.querySelectorAll("[data-exit]").forEach((el) => {
      el.addEventListener("click", leaveSupport);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !document.querySelector("dialog[open]")) leaveSupport(event);
    });
    history.pushState({ iris: "cover" }, "", location.href);
    window.addEventListener("popstate", () => leaveSupport());
  }

  const emergencyDialog = document.querySelector("[data-emergency-dialog]");
  if (emergencyDialog) {
    const locationButton = emergencyDialog.querySelector("[data-emergency-location]");
    const locationResult = emergencyDialog.querySelector("[data-emergency-location-result]");
    const filesInput = emergencyDialog.querySelector("[data-emergency-files]");
    const filesResult = emergencyDialog.querySelector("[data-emergency-files-result]");
    const status = emergencyDialog.querySelector("[data-emergency-status]");
    const clearEmergencyData = () => {
      if (locationResult) locationResult.textContent = "";
      if (filesInput) filesInput.value = "";
      if (filesResult) filesResult.textContent = "Os arquivos escolhidos ficam apenas nesta tela e não são enviados.";
      if (status) {
        status.hidden = true;
        status.textContent = "";
      }
    };
    if (locationButton) {
      locationButton.addEventListener("click", () => {
        if (!navigator.geolocation) {
          if (locationResult) locationResult.textContent = "Este navegador não oferece localização.";
          return;
        }
        locationButton.disabled = true;
        navigator.geolocation.getCurrentPosition(
          (position) => {
            if (locationResult) {
              locationResult.textContent =
                "Localização mostrada apenas nesta tela (não enviada): " +
                position.coords.latitude.toFixed(5) + ", " + position.coords.longitude.toFixed(5);
            }
            locationButton.disabled = false;
          },
          () => {
            if (locationResult) locationResult.textContent = "Não foi possível obter a localização. Nada foi enviado.";
            locationButton.disabled = false;
          },
          { enableHighAccuracy: false, maximumAge: 60000, timeout: 8000 }
        );
      });
    }
    if (filesInput) {
      filesInput.addEventListener("change", () => {
        const count = filesInput.files ? filesInput.files.length : 0;
        if (filesResult) {
          filesResult.textContent = count
            ? count + (count === 1 ? " arquivo selecionado; não será enviado nem salvo." : " arquivos selecionados; não serão enviados nem salvos.")
            : "Os arquivos escolhidos ficam apenas nesta tela e não são enviados.";
        }
      });
    }
    const cancelEmergency = emergencyDialog.querySelector("[data-emergency-cancel]");
    if (cancelEmergency) {
      cancelEmergency.addEventListener("click", () => emergencyDialog.close());
    }
    const confirmEmergency = emergencyDialog.querySelector("[data-emergency-confirm]");
    if (confirmEmergency) {
      confirmEmergency.addEventListener("click", () => {
        if (status) {
          status.hidden = false;
          status.textContent = "Demonstração: nenhum alerta, arquivo ou localização foi enviado. Para contato real, ligue 190 em risco imediato ou 180 para orientação.";
        }
      });
    }
    emergencyDialog.addEventListener("close", clearEmergencyData);
  }

  document.querySelectorAll("[data-step]").forEach((button) => {
    button.addEventListener("click", () => {
      const name = button.getAttribute("data-step");
      const input = document.querySelector(`input[name="${name}"]`);
      if (!input) return;
      const dir = Number(button.getAttribute("data-dir"));
      const limits = name === "cycle_length" ? [21, 45] : [2, 10];
      const next = Math.min(limits[1], Math.max(limits[0], Number(input.value || 0) + dir));
      input.value = String(next);
      const display = document.querySelector(name === "cycle_length" ? "[data-cycle]" : "[data-period]");
      if (display) display.textContent = String(next);
    });
  });

  document.querySelectorAll(".pin-form").forEach((form) => {
    const hidden = form.querySelector('input[name="pin"]');
    const confirm = form.querySelector('input[name="confirm"]');
    const dots = form.querySelectorAll(".pin-dots span");
    const stage = form.querySelector("[data-pin-stage]");
    let first = "";
    let buffer = "";
    const paint = () => {
      dots.forEach((dot, index) => dot.classList.toggle("is-on", index < buffer.length));
    };
    form.querySelectorAll("[data-digit]").forEach((key) => {
      key.addEventListener("click", () => {
        const digit = key.getAttribute("data-digit");
        if (digit === "back") buffer = buffer.slice(0, -1);
        else if (buffer.length < 4) buffer += digit;
        paint();
        if (buffer.length < 4) return;
        if (form.getAttribute("data-pin-mode") === "create") {
          if (!first) {
            first = buffer;
            buffer = "";
            paint();
            if (stage) stage.textContent = "Repita os 4 dígitos";
            return;
          }
          hidden.value = first;
          if (confirm) confirm.value = buffer;
          form.submit();
          return;
        }
        hidden.value = buffer;
        form.submit();
      });
    });
  });

  const countdown = document.querySelector("[data-countdown]");
  if (countdown) {
    let left = Number(countdown.getAttribute("data-countdown") || "45");
    const label = countdown.querySelector("[data-count]");
    const tick = () => {
      const minutes = Math.floor(left / 60);
      const seconds = String(left % 60).padStart(2, "0");
      if (label) label.textContent = minutes + ":" + seconds;
      if (left > 0) {
        left -= 1;
        window.setTimeout(tick, 1000);
      }
    };
    tick();
  }

  document.querySelectorAll("[data-bar]").forEach((bar) => {
    bar.style.height = bar.getAttribute("data-bar") + "%";
  });

  const dialog = document.querySelector("#confirm-dialog");
  if (dialog) {
    let pending = null;
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (event) => {
        if (form.dataset.ready === "1" || typeof dialog.showModal !== "function") return;
        event.preventDefault();
        pending = form;
        const title = dialog.querySelector("[data-confirm-title]");
        const text = dialog.querySelector("[data-confirm-text]");
        if (title) title.textContent = form.getAttribute("data-confirm") || "Excluir?";
        if (text) text.textContent = form.getAttribute("data-detail") || "";
        dialog.showModal();
      });
    });
    const yes = dialog.querySelector("[data-confirm-yes]");
    if (yes) {
      yes.addEventListener("click", () => {
        if (!pending) return;
        pending.dataset.ready = "1";
        dialog.close();
        pending.submit();
      });
    }
  }

  const body = document.querySelector("#body-html");
  document.querySelectorAll("[data-wrap]").forEach((button) => {
    button.addEventListener("click", () => {
      if (!body) return;
      const template = button.getAttribute("data-wrap") || "|";
      const start = body.selectionStart || 0;
      const end = body.selectionEnd || 0;
      const selected = body.value.slice(start, end) || "texto";
      const chunk = template.replace("|", selected);
      body.setRangeText(chunk, start, end, "end");
      body.focus();
    });
  });

  const covers = ["lilac", "rose", "green"];
  const cycle = document.querySelector("[data-cycle-cover]");
  if (cycle) {
    cycle.addEventListener("click", () => {
      const input = document.querySelector("#cover-style");
      const preview = document.querySelector("#cover-preview");
      if (!input || !preview) return;
      const next = covers[(covers.indexOf(input.value) + 1) % covers.length];
      input.value = next;
      preview.className = "cover cover-lg cover-" + next;
    });
  }

  document.querySelectorAll("[data-map]").forEach((map) => {
    const pin = map.querySelector("[data-pin]");
    const lat = document.querySelector('input[name="lat"]');
    const lng = document.querySelector('input[name="lng"]');
    if (!pin || !lat || !lng) return;
    const move = (clientX, clientY) => {
      const rect = map.getBoundingClientRect();
      const x = Math.min(Math.max(clientX - rect.left, 0), rect.width);
      const y = Math.min(Math.max(clientY - rect.top, 0), rect.height);
      pin.style.left = x + "px";
      pin.style.top = y + "px";
      const baseLat = Number(String(lat.value).replace(",", ".")) || -3.74;
      const baseLng = Number(String(lng.value).replace(",", ".")) || -38.52;
      lat.value = (baseLat + (0.5 - y / rect.height) * 0.04).toFixed(4);
      lng.value = (baseLng + (x / rect.width - 0.5) * 0.04).toFixed(4);
    };
    const drag = (event) => {
      move(event.clientX, event.clientY);
    };
    pin.addEventListener("pointerdown", (event) => {
      pin.setPointerCapture(event.pointerId);
      pin.addEventListener("pointermove", drag);
    });
    pin.addEventListener("pointerup", () => pin.removeEventListener("pointermove", drag));
  });

  const geoButton = document.querySelector("[data-geo]");
  if (geoButton) {
    geoButton.addEventListener("click", () => {
      const error = document.querySelector("[data-geo-error]");
      if (!navigator.geolocation) {
        if (error) {
          error.hidden = false;
          error.textContent = "Este navegador não compartilhou a localização. A lista segue sem distância.";
        }
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (position) => sortPlaces(position.coords.latitude, position.coords.longitude),
        () => {
          if (error) {
            error.hidden = false;
            error.textContent = "Permissão negada. A lista continua sem distância e nada foi enviado.";
          }
        },
        { enableHighAccuracy: false, maximumAge: 60000, timeout: 8000 }
      );
    });
  }

  function sortPlaces(lat, lng) {
    const list = document.querySelector("[data-place-list]");
    if (!list) return;
    const items = Array.from(list.querySelectorAll("[data-lat]"));
    items.forEach((item) => {
      const plat = Number(item.getAttribute("data-lat"));
      const plng = Number(item.getAttribute("data-lng"));
      if (Number.isFinite(plat) && Number.isFinite(plng)) {
        const km = distance(lat, lng, plat, plng);
        item.dataset.km = String(km);
        const label = item.querySelector("[data-distance]");
        if (label) label.textContent = km < 1 ? Math.round(km * 1000) + " m" : km.toFixed(1).replace(".", ",") + " km";
      }
    });
    items.sort((a, b) => Number(a.dataset.km || 99999) - Number(b.dataset.km || 99999));
    items.forEach((item) => list.appendChild(item));
  }

  function distance(lat1, lng1, lat2, lng2) {
    const radius = 6371;
    const dLat = ((lat2 - lat1) * Math.PI) / 180;
    const dLng = ((lng2 - lng1) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((lat1 * Math.PI) / 180) * Math.cos((lat2 * Math.PI) / 180) * Math.sin(dLng / 2) ** 2;
    return 2 * radius * Math.asin(Math.sqrt(a));
  }

  const chatLog = document.querySelector("[data-chat-log]");
  const replies = {
    "Quero entender a Lei Maria da Penha": "A Lei 11.340/2006 prevê medidas protetivas e está publicada no Planalto. A página Medidas protetivas aponta o texto oficial.",
    "Como funciona o 180?": "O 180 atende 24 horas, é gratuito e orienta sobre a rede da sua cidade. Se o risco for imediato, ligue também para 190.",
    "Preciso de um lugar de acolhimento": "A lista de locais mostra horários e telefones de demonstração. Confirme pelo 180 antes de se deslocar.",
    "O que é abuso psicológico?": "Humilhações, ameaças, isolamento, controle e intimidação podem ser sinais de violência psicológica. Você merece apoio; o 180 pode orientar. Este chat é automático e não substitui atendimento profissional.",
    "O que é violência sexual?": "Qualquer ato sexual sem consentimento é violência. Você pode buscar atendimento de saúde e orientação no 180; em perigo imediato, ligue 190. Você decide o que compartilhar e quando.",
    "Como guardar provas com segurança?": "Se for seguro, converse com alguém de confiança sobre guardar cópias fora de um aparelho compartilhado. Este protótipo não recebe nem armazena arquivos."
  };
  document.querySelectorAll("[data-chat-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      const prompt = button.getAttribute("data-chat-prompt");
      addChat(prompt);
      addChat(replies[prompt] || "Procure o 180 para uma orientação atualizada.");
    });
  });
  const addChatButton = document.querySelector("[data-chat-add]");
  if (addChatButton) {
    addChatButton.addEventListener("click", () => {
      const input = document.querySelector("[data-chat-input]");
      if (!input || !input.value.trim()) return;
      addChat(input.value.trim());
      input.value = "";
      addChat("Anotado só nesta tela. Nada foi enviado.");
    });
  }
  function addChat(text) {
    if (!chatLog) return;
    const bubble = document.createElement("p");
    bubble.className = "chat-bubble";
    bubble.textContent = text;
    chatLog.appendChild(bubble);
  }

  const hold = document.querySelector("[data-hold]");
  if (hold) {
    const result = document.querySelector("[data-hold-result]");
    const label = document.querySelector("[data-hold-label]");
    let timer = null;
    const start = () => {
      timer = window.setTimeout(() => {
        if (result) result.hidden = false;
        if (label) label.textContent = "Opções liberadas";
      }, Number(hold.getAttribute("data-hold") || "1600"));
      if (label) label.textContent = "Continue segurando";
    };
    const cancel = () => {
      window.clearTimeout(timer);
      if (result && result.hidden && label) label.textContent = "Segure por um instante";
    };
    hold.addEventListener("pointerdown", start);
    hold.addEventListener("pointerup", cancel);
    hold.addEventListener("pointerleave", cancel);
  }
})();
