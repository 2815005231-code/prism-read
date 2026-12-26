/* Prism Read — Unified Physical Motion Controller
 * Zero external dependencies. No third-party URLs.
 * Coordinates instant-follow drag physics, 40ms top-10 stagger,
 * light/heavy tiering, delayed follow on track switch, and low-freq charged switches.
 */
(function (global) {
  "use strict";

  var CHARGE_SELECTOR = [
    "#btnModeConcise",
    "#btnModeFull",
    "#readerEdConcise",
    "#readerEdFull",
    "#sleepNoiseRow .sleep-qbtn",
    "#noiseGroup .mini-btn",
    "#sleepTimerRow .sleep-qbtn",
    "#applySliderTimer",
    "#applyEndOfArticle",
    "#clearSleepTimer",
    ".sleep-preset"
  ].join(", ");

  var mounted = false;
  var lastVocabSig = "";
  var pendingVocabForce = false;
  var trackSwitchTimer = 0;

  function clamp(val, min, max) {
    var n = Number(val);
    if (!Number.isFinite(n)) return min;
    return Math.min(max, Math.max(min, n));
  }

  function prefersReducedMotion() {
    return !!(
      global.matchMedia &&
      global.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  /* ---------------------------------------------------------
   * 1a. Range Sliders — 0ms drag & velocity micro-deformation
   *     (16% Opacity Slider + Nocturne Ambient Noise Volume Slider)
   * --------------------------------------------------------- */
  function syncRangeProgress(range, fallbackMax, fallbackVal) {
    if (!range) return;
    var min = Number(range.min);
    var max = Number(range.max);
    var val = Number(range.value);
    if (!Number.isFinite(min)) min = 0;
    if (!Number.isFinite(max) || max <= min) max = fallbackMax;
    if (!Number.isFinite(val)) val = fallbackVal;
    var pct = clamp(((val - min) / (max - min)) * 100, 0, 100);
    range.style.setProperty("--attr-min", String(min));
    range.style.setProperty("--attr-max", String(max));
    range.style.setProperty("--control-value", String(val));
    range.style.setProperty("--slider-progress", pct.toFixed(2) + "%");
  }

  function syncOpacitySlider() {
    syncRangeProgress(document.getElementById("prismOpacityRange"), 80, 16);
  }

  function syncNoiseSlider() {
    syncRangeProgress(document.getElementById("sleepNoiseVolSlider"), 100, 45);
  }

  function bindVelocityRange(range, onSync) {
    if (!range || range.dataset.pmBound === "1") return;
    range.dataset.pmBound = "1";

    var dragging = false;
    var lastX = 0;
    var lastT = 0;
    var smoothVx = 0;
    var idleTimer = 0;
    var settleTimer = 0;

    function resetThumbShape(withSettle) {
      smoothVx = 0;
      clearTimeout(idleTimer);
      idleTimer = 0;
      range.style.setProperty("--pm-thumb-sx", "1");
      range.style.setProperty("--pm-thumb-sy", "1");
      if (withSettle) {
        range.classList.add("pm-settling");
        clearTimeout(settleTimer);
        settleTimer = setTimeout(function () {
          range.classList.remove("pm-settling");
        }, 110);
      }
    }

    range.addEventListener("pointerdown", function (ev) {
      dragging = true;
      clearTimeout(settleTimer);
      range.classList.remove("pm-settling");
      range.classList.add("pm-dragging");
      lastX = ev.clientX;
      lastT = performance.now();
      smoothVx = 0;
    }, { passive: true });

    range.addEventListener("pointermove", function (ev) {
      if (!dragging) return;
      onSync();
      if (prefersReducedMotion()) return;
      var now = performance.now();
      var dt = Math.max(8, now - lastT);
      var vx = (ev.clientX - lastX) / dt;
      lastX = ev.clientX;
      lastT = now;
      smoothVx = smoothVx * 0.42 + vx * 0.58;
      var stretch = clamp(Math.abs(smoothVx) * 0.22, 0, 0.28);
      var sx = 1 + stretch;
      var sy = 1 / Math.sqrt(sx);
      range.style.setProperty("--pm-thumb-sx", sx.toFixed(3));
      range.style.setProperty("--pm-thumb-sy", sy.toFixed(3));

      clearTimeout(idleTimer);
      idleTimer = setTimeout(function () {
        if (!dragging) return;
        smoothVx = 0;
        range.style.setProperty("--pm-thumb-sx", "1");
        range.style.setProperty("--pm-thumb-sy", "1");
      }, 65);
    }, { passive: true });

    function finishDrag() {
      if (!dragging) return;
      dragging = false;
      range.classList.remove("pm-dragging");
      onSync();
      resetThumbShape(true);
    }

    range.addEventListener("pointerup", finishDrag, { passive: true });
    range.addEventListener("pointercancel", finishDrag, { passive: true });
    range.addEventListener("input", onSync);
    range.addEventListener("change", onSync);
    onSync();
  }

  function bindOpacitySlider() {
    var range = document.getElementById("prismOpacityRange");
    bindVelocityRange(range, syncOpacitySlider);

    var pop = document.getElementById("prismOpacityPop");
    if (pop && pop.dataset.pmPresetBound !== "1") {
      pop.dataset.pmPresetBound = "1";
      pop.addEventListener("click", function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest(".opacity-preset-btn")) {
          requestAnimationFrame(syncOpacitySlider);
        }
      });
    }

    var noiseRange = document.getElementById("sleepNoiseVolSlider");
    bindVelocityRange(noiseRange, syncNoiseSlider);
  }

  /* ---------------------------------------------------------
   * 1b. Nocturne Fluted Glass Scrub Bar — 0ms drag & -18deg~4deg skew
   * --------------------------------------------------------- */
  function bindOpticalScrubBar(barEl) {
    if (!barEl || barEl.dataset.pmScrubBound === "1") return;
    barEl.dataset.pmScrubBound = "1";

    var edge = barEl.querySelector(".fluted-edge") || barEl.querySelector(".prism-opt-edge");
    if (edge && !edge.classList.contains("fluted-edge")) {
      edge.classList.add("fluted-edge");
    }

    var dragging = false;
    var lastX = 0;
    var lastT = 0;
    var smoothVx = 0;
    var idleTimer = 0;
    var settleTimer = 0;

    function getEdge() {
      if (!edge || !barEl.contains(edge)) {
        edge = barEl.querySelector(".fluted-edge") || barEl.querySelector(".prism-opt-edge");
        if (edge && !edge.classList.contains("fluted-edge")) {
          edge.classList.add("fluted-edge");
        }
      }
      return edge;
    }

    function setEdgeSkew(deg) {
      var target = getEdge();
      if (!target) return;
      target.style.setProperty("--edge-skew", clamp(deg, -18, 4).toFixed(2) + "deg");
    }

    barEl.addEventListener("pointerdown", function (ev) {
      if (barEl.classList.contains("is-locked-bar")) return;
      if (ev.button !== undefined && ev.button !== 0 && ev.pointerType === "mouse") return;
      dragging = true;
      clearTimeout(settleTimer);
      clearTimeout(idleTimer);
      barEl.classList.remove("pm-edge-settle");
      barEl.classList.add("pm-dragging");
      lastX = ev.clientX;
      lastT = performance.now();
      smoothVx = 0;
    }, { passive: true });

    barEl.addEventListener("pointermove", function (ev) {
      if (!dragging) return;
      if (prefersReducedMotion()) {
        setEdgeSkew(-7);
        return;
      }
      var now = performance.now();
      var dt = Math.max(8, now - lastT);
      var vx = (ev.clientX - lastX) / dt;
      lastX = ev.clientX;
      lastT = now;
      smoothVx = smoothVx * 0.36 + vx * 0.64;
      // Rightward drag leans further back toward -18deg; leftward drag tilts toward +4deg
      var skew = clamp(-7 - smoothVx * 8.5, -18, 4);
      setEdgeSkew(skew);

      clearTimeout(idleTimer);
      idleTimer = setTimeout(function () {
        if (!dragging) return;
        smoothVx = 0;
        setEdgeSkew(-7);
      }, 65);
    }, { passive: true });

    function finishEdgeDrag() {
      if (!dragging) return;
      dragging = false;
      clearTimeout(idleTimer);
      smoothVx = 0;
      barEl.classList.remove("pm-dragging");
      barEl.classList.add("pm-edge-settle");
      setEdgeSkew(-7);
      clearTimeout(settleTimer);
      settleTimer = setTimeout(function () {
        barEl.classList.remove("pm-edge-settle");
      }, 110);
    }

    barEl.addEventListener("pointerup", finishEdgeDrag, { passive: true });
    barEl.addEventListener("pointercancel", finishEdgeDrag, { passive: true });
  }

  function observeSleepOpticalBarHost() {
    var host = document.getElementById("sleepOpticalBarHost");
    if (!host) return;
    var scan = function () {
      var bar = host.querySelector(".prism-mini-bar");
      if (bar) bindOpticalScrubBar(bar);
    };
    scan();
    if (global.MutationObserver) {
      var obs = new MutationObserver(scan);
      obs.observe(host, { childList: true, subtree: true });
    }
  }

  /* ---------------------------------------------------------
   * 2. 40ms Staggered Entrance (first 10 items only)
   * --------------------------------------------------------- */
  function staggerList(container, itemSelector, maxCount) {
    if (!container) return;
    var limit = typeof maxCount === "number" ? maxCount : 10;
    var items = container.querySelectorAll(itemSelector);
    if (!items.length) return;

    var reduce = prefersReducedMotion();
    var i;
    for (i = 0; i < items.length; i++) {
      items[i].classList.remove("pm-stagger-item");
      if (i >= limit || reduce) {
        items[i].style.removeProperty("--pm-idx");
      }
    }
    if (reduce) return;

    void container.offsetWidth;
    var count = Math.min(items.length, limit);
    for (i = 0; i < count; i++) {
      items[i].style.setProperty("--pm-idx", String(i));
      items[i].classList.add("pm-stagger-item");
    }
  }

  function getVocabSignature(area) {
    if (!area) return "";
    var rows = area.querySelectorAll("tbody tr");
    if (!rows.length) return "";
    var sig = String(rows.length) + ":";
    var lim = Math.min(rows.length, 10);
    for (var i = 0; i < lim; i++) {
      var cell = rows[i].querySelector("strong");
      sig += (cell ? cell.textContent : "") + "|";
    }
    return sig;
  }

  function staggerVocabIfNeeded(force) {
    var area = document.getElementById("vocabListArea");
    if (!area) return;
    var view = document.getElementById("viewVocab");
    if (view && view.classList.contains("hidden")) {
      if (force) pendingVocabForce = true;
      return;
    }
    var sig = getVocabSignature(area);
    if (!sig) {
      lastVocabSig = "";
      return;
    }
    if (force || pendingVocabForce || sig !== lastVocabSig) {
      pendingVocabForce = false;
      lastVocabSig = sig;
      staggerList(area, "tbody tr", 10);
    }
  }

  function onVocabOpen() {
    pendingVocabForce = true;
    requestAnimationFrame(function () {
      staggerVocabIfNeeded(true);
    });
  }

  function observeStaggerTargets() {
    if (!global.MutationObserver) return;

    ["cardsGrid", "shelfGrid"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      staggerList(el, ".card", 10);
      var obs = new MutationObserver(function () {
        staggerList(el, ".card", 10);
      });
      obs.observe(el, { childList: true });
    });

    var vocabArea = document.getElementById("vocabListArea");
    if (vocabArea) {
      var vObs = new MutationObserver(function () {
        staggerVocabIfNeeded(false);
      });
      vObs.observe(vocabArea, { childList: true, subtree: true });
    }
  }

  /* ---------------------------------------------------------
   * 3. Heavy Panel / Async Parse Drawer Choreography
   * --------------------------------------------------------- */
  function animateHeavyPanel(el) {
    if (!el || prefersReducedMotion()) return;
    el.classList.remove("pm-heavy-enter");
    void el.offsetWidth;
    el.classList.add("pm-heavy-enter");
  }

  function observeQueueDrawers() {
    if (!global.MutationObserver) return;
    ["readerQueueHost", "shelfQueueHost"].forEach(function (id) {
      var host = document.getElementById(id);
      if (!host) return;
      var wasHidden = host.classList.contains("hidden");
      var obs = new MutationObserver(function (mutations) {
        var nowHidden = host.classList.contains("hidden");
        if (wasHidden && !nowHidden) {
          animateHeavyPanel(host);
        } else if (!nowHidden) {
          mutations.forEach(function (m) {
            if (m.type === "childList" && m.addedNodes && m.addedNodes.length) {
              m.addedNodes.forEach(function (node) {
                if (node.nodeType === 1 && node.classList.contains("prism-loader-card")) {
                  animateHeavyPanel(node);
                }
              });
            }
          });
        }
        wasHidden = nowHidden;
      });
      obs.observe(host, { attributes: true, attributeFilter: ["class"], childList: true });
    });
  }

  /* ---------------------------------------------------------
   * 4. Nocturne Sleep Stage Halo + Wave Icon & Delayed Track Switch
   * --------------------------------------------------------- */
  function initSleepStageEnhancements() {
    var stage = document.getElementById("sleepStage");
    if (stage && !stage.querySelector(".pm-sleep-halo")) {
      var halo = document.createElement("div");
      halo.className = "pm-sleep-halo";
      halo.setAttribute("aria-hidden", "true");
      stage.insertBefore(halo, stage.firstChild);
    }

    var badges = document.querySelector("#sleepSheet .sleep-badges");
    if (badges && !document.getElementById("pmSleepWaveIcon")) {
      var chip = document.createElement("span");
      chip.className = "sleep-badge pm-wave-chip";
      chip.setAttribute("aria-hidden", "true");
      chip.style.display = "inline-flex";
      chip.style.alignItems = "center";
      chip.style.padding = "5px 8px";

      var wave = document.createElement("span");
      wave.className = "pm-wave-icon";
      wave.id = "pmSleepWaveIcon";
      wave.setAttribute("aria-hidden", "true");
      wave.appendChild(document.createElement("i"));
      wave.appendChild(document.createElement("i"));
      wave.appendChild(document.createElement("i"));
      chip.appendChild(wave);
      badges.appendChild(chip);
    }
  }

  function syncWaveState(isPlaying) {
    var wave = document.getElementById("pmSleepWaveIcon");
    var halo = document.querySelector("#sleepStage .pm-sleep-halo");
    if (wave) wave.classList.toggle("is-playing", !!isPlaying);
    if (halo) halo.classList.toggle("is-playing", !!isPlaying);
  }

  function onTrackSwitch(dir) {
    var sheet = document.getElementById("sleepSheet");
    if (!sheet || sheet.classList.contains("hidden")) return;
    if (prefersReducedMotion()) return;
    var sign = dir < 0 ? -1 : 1;
    sheet.style.setProperty("--pm-dir", String(sign));
    sheet.classList.remove("pm-track-switch");
    void sheet.offsetWidth;
    sheet.classList.add("pm-track-switch");
    clearTimeout(trackSwitchTimer);
    trackSwitchTimer = setTimeout(function () {
      sheet.classList.remove("pm-track-switch");
    }, 560);
  }

  /* ---------------------------------------------------------
   * 5. Low-Frequency Charged Switches (0 charge on word lookup / SRS)
   * --------------------------------------------------------- */
  function bindChargeSwitches() {
    if (document.documentElement.dataset.pmChargeBound === "1") return;
    document.documentElement.dataset.pmChargeBound = "1";

    var activeBtn = null;

    function clearCharging() {
      if (activeBtn) {
        activeBtn.classList.remove("pm-charging");
        activeBtn = null;
      }
    }

    document.addEventListener("pointerdown", function (ev) {
      if (prefersReducedMotion()) return;
      var btn = ev.target && ev.target.closest ? ev.target.closest(CHARGE_SELECTOR) : null;
      if (!btn || btn.disabled) return;
      clearCharging();
      activeBtn = btn;
      btn.classList.add("pm-charging");
    }, { passive: true });

    document.addEventListener("pointerup", clearCharging, { passive: true });
    document.addEventListener("pointercancel", clearCharging, { passive: true });

    document.addEventListener("click", function (ev) {
      if (prefersReducedMotion()) return;
      var btn = ev.target && ev.target.closest ? ev.target.closest(CHARGE_SELECTOR) : null;
      if (!btn || btn.disabled) return;
      btn.classList.remove("pm-snap");
      void btn.offsetWidth;
      btn.classList.add("pm-snap");
      setTimeout(function () {
        btn.classList.remove("pm-snap");
      }, 300);
    }, { passive: true });
  }

  function mount() {
    if (mounted) return;
    mounted = true;
    initSleepStageEnhancements();
    bindOpacitySlider();
    observeSleepOpticalBarHost();
    observeStaggerTargets();
    observeQueueDrawers();
    bindChargeSwitches();
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        setTimeout(mount, 0);
      });
    } else {
      setTimeout(mount, 0);
    }
  }

  global.PrismMotion = {
    mount: mount,
    syncOpacitySlider: syncOpacitySlider,
    syncNoiseSlider: syncNoiseSlider,
    bindOpticalScrubBar: bindOpticalScrubBar,
    staggerList: staggerList,
    onVocabOpen: onVocabOpen,
    animateHeavyPanel: animateHeavyPanel,
    onTrackSwitch: onTrackSwitch,
    syncWaveState: syncWaveState
  };
})(typeof window !== "undefined" ? window : this);
