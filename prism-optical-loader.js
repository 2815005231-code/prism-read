/* Prism Read — Unified Optical Loader & Persistent Async Parse Queue
 * Zero external dependencies. Silver Gelatin Fluted Glass × Film Grain.
 */
(function (global) {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var GRAIN_FILTER_ID = "prism-film-grain-filter";

  function clamp(val, min, max) {
    var n = Number(val);
    if (!Number.isFinite(n)) return min;
    return Math.min(max, Math.max(min, n));
  }

  function ensureGrainDefs() {
    if (typeof document === "undefined" || !document.body) return;
    if (document.getElementById(GRAIN_FILTER_ID)) return;
    var holder = document.createElementNS(SVG_NS, "svg");
    holder.setAttribute("aria-hidden", "true");
    holder.setAttribute("width", "0");
    holder.setAttribute("height", "0");
    holder.style.position = "fixed";
    holder.style.width = "0";
    holder.style.height = "0";
    holder.style.pointerEvents = "none";
    holder.style.opacity = "0";

    var defs = document.createElementNS(SVG_NS, "defs");
    var filter = document.createElementNS(SVG_NS, "filter");
    filter.setAttribute("id", GRAIN_FILTER_ID);
    filter.setAttribute("x", "0%");
    filter.setAttribute("y", "0%");
    filter.setAttribute("width", "100%");
    filter.setAttribute("height", "100%");

    var turb = document.createElementNS(SVG_NS, "feTurbulence");
    turb.setAttribute("type", "fractalNoise");
    turb.setAttribute("baseFrequency", "0.82");
    turb.setAttribute("numOctaves", "2");
    turb.setAttribute("stitchTiles", "stitch");

    var sat = document.createElementNS(SVG_NS, "feColorMatrix");
    sat.setAttribute("type", "saturate");
    sat.setAttribute("values", "0");

    filter.appendChild(turb);
    filter.appendChild(sat);
    defs.appendChild(filter);
    holder.appendChild(defs);
    document.body.appendChild(holder);
  }

  function createGrainLayer() {
    ensureGrainDefs();
    var wrap = document.createElement("div");
    wrap.className = "prism-opt-grain";
    wrap.setAttribute("aria-hidden", "true");
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "prism-grain-svg");
    svg.setAttribute("preserveAspectRatio", "none");
    var rect = document.createElementNS(SVG_NS, "rect");
    rect.setAttribute("width", "100%");
    rect.setAttribute("height", "100%");
    rect.setAttribute("filter", "url(#" + GRAIN_FILTER_ID + ")");
    svg.appendChild(rect);
    wrap.appendChild(svg);
    return wrap;
  }

  function buildBaseLayers(el) {
    var classes = ["prism-opt-bg", "prism-opt-flutes", "prism-opt-wave", "prism-opt-indet", "prism-opt-edge", "prism-opt-sweep"];
    classes.forEach(function (cls) {
      var d = document.createElement("div");
      d.className = cls === "prism-opt-edge" ? "prism-opt-edge fluted-edge" : cls;
      d.setAttribute("aria-hidden", "true");
      el.appendChild(d);
    });
    el.appendChild(createGrainLayer());
  }

  function applyContrast(el, pct) {
    el.classList.remove("contrast-low", "contrast-mid", "contrast-high");
    if (pct >= 82) {
      el.classList.add("contrast-high");
    } else if (pct >= 26) {
      el.classList.add("contrast-mid");
    } else {
      el.classList.add("contrast-low");
    }
  }

  function triggerSweep(el) {
    el.classList.remove("is-complete");
    void el.offsetWidth;
    el.classList.add("is-complete");
  }

  function createCard(container, options) {
    if (!container) return null;
    var opts = options || {};
    var el = document.createElement("div");
    el.className = "prism-loader-card contrast-low is-edge-hidden";
    el.setAttribute("role", "progressbar");
    el.setAttribute("aria-valuemin", "0");
    el.setAttribute("aria-valuemax", "100");
    el.setAttribute("aria-valuenow", "0");
    if (opts.ariaLabel) el.setAttribute("aria-label", String(opts.ariaLabel));

    buildBaseLayers(el);

    var content = document.createElement("div");
    content.className = "prism-opt-content";

    var top = document.createElement("div");
    top.className = "prism-opt-top";

    var titleWrap = document.createElement("div");
    titleWrap.className = "prism-opt-title-wrap";

    var titleLine = document.createElement("div");
    titleLine.className = "prism-opt-title-line";

    var titleEl = document.createElement("div");
    titleEl.className = "prism-opt-title";
    titleLine.appendChild(titleEl);

    var badgeEl = document.createElement("span");
    badgeEl.className = "prism-opt-badge";
    badgeEl.hidden = true;
    titleLine.appendChild(badgeEl);

    var subEl = document.createElement("div");
    subEl.className = "prism-opt-sub";
    subEl.setAttribute("aria-live", "polite");

    titleWrap.appendChild(titleLine);
    titleWrap.appendChild(subEl);

    var right = document.createElement("div");
    right.className = "prism-opt-right";

    var pctEl = document.createElement("div");
    pctEl.className = "prism-opt-pct";
    pctEl.textContent = "0%";

    var countEl = document.createElement("div");
    countEl.className = "prism-opt-count";

    right.appendChild(pctEl);
    right.appendChild(countEl);

    top.appendChild(titleWrap);
    top.appendChild(right);

    var metaEl = document.createElement("div");
    metaEl.className = "prism-opt-meta";
    metaEl.hidden = true;

    var actionsEl = document.createElement("div");
    actionsEl.className = "prism-opt-actions";

    content.appendChild(top);
    content.appendChild(metaEl);
    content.appendChild(actionsEl);
    el.appendChild(content);

    container.appendChild(el);

    var lastPct = -1;
    var wasComplete = false;
    var lastActionSig = "";

    function update(state) {
      var s = state || {};
      var isIndet = !!s.indeterminate;
      var pct = clamp(s.progress, 0, 100);
      el.classList.toggle("is-indeterminate", isIndet);

      if (isIndet) {
        el.removeAttribute("aria-valuenow");
        el.classList.add("is-edge-hidden");
        applyContrast(el, 0);
        pctEl.textContent = s.pctText || "···";
        wasComplete = false;
      } else {
        el.style.setProperty("--prog", pct.toFixed(2));
        el.setAttribute("aria-valuenow", String(Math.round(pct)));
        el.classList.toggle("is-edge-hidden", pct <= 1 || pct >= 99.5);
        applyContrast(el, pct);
        pctEl.textContent = s.pctText != null ? String(s.pctText) : Math.round(pct) + "%";
        if (pct >= 100 && !wasComplete) {
          wasComplete = true;
          triggerSweep(el);
        } else if (pct < 100) {
          wasComplete = false;
          el.classList.remove("is-complete");
        }
      }

      if (s.title != null) titleEl.textContent = String(s.title);
      if (s.subtitle != null) subEl.textContent = String(s.subtitle);
      if (s.countText != null) countEl.textContent = String(s.countText);
      if (s.badge) {
        badgeEl.textContent = String(s.badge);
        badgeEl.hidden = false;
      } else {
        badgeEl.hidden = true;
      }
      if (s.meta) {
        metaEl.textContent = String(s.meta);
        metaEl.hidden = false;
      } else {
        metaEl.hidden = true;
      }
      if (s.ariaLabel) el.setAttribute("aria-label", String(s.ariaLabel));
      lastPct = pct;
    }

    function setActions(buttons) {
      var list = Array.isArray(buttons) ? buttons : [];
      var sig = list.map(function (b) {
        return (b.id || "") + "|" + (b.label || "") + "|" + (b.disabled ? "1" : "0") + "|" + (b.primary ? "1" : "0");
      }).join(";;");
      if (sig === lastActionSig) return;
      lastActionSig = sig;
      actionsEl.innerHTML = "";
      list.forEach(function (def) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "prism-opt-btn" + (def.primary ? " is-primary" : "");
        btn.textContent = String(def.label || "");
        btn.disabled = !!def.disabled;
        btn.addEventListener("click", function (ev) {
          ev.stopPropagation();
          if (typeof def.onClick === "function") def.onClick(ev);
        });
        actionsEl.appendChild(btn);
      });
    }

    function destroy() {
      if (el.parentNode) el.parentNode.removeChild(el);
    }

    if (opts.initial) update(opts.initial);

    return {
      el: el,
      update: update,
      setActions: setActions,
      getProgress: function () { return lastPct; },
      destroy: destroy
    };
  }

  function createMiniBar(container, options) {
    if (!container) return null;
    var opts = options || {};
    var h = clamp(opts.height || 56, 52, 64);
    var hm = clamp(opts.mobileHeight || 52, 52, 64);
    var scrubbable = !!opts.scrubbable;

    var el = document.createElement("div");
    el.className = "prism-mini-bar contrast-low is-edge-hidden" + (scrubbable ? " is-scrubbable" : "");
    el.style.setProperty("--prism-mini-h", h + "px");
    el.style.setProperty("--prism-mini-h-mobile", hm + "px");
    el.setAttribute("role", scrubbable ? "slider" : "progressbar");
    el.setAttribute("aria-valuemin", "0");
    el.setAttribute("aria-valuemax", "100");
    el.setAttribute("aria-valuenow", "0");
    if (scrubbable) el.setAttribute("tabindex", "0");
    if (opts.ariaLabel) el.setAttribute("aria-label", String(opts.ariaLabel));

    buildBaseLayers(el);

    var content = document.createElement("div");
    content.className = "prism-opt-content";

    var left = document.createElement("div");
    left.className = "prism-mini-left";

    var titleEl = document.createElement("div");
    titleEl.className = "prism-mini-title";

    var subEl = document.createElement("div");
    subEl.className = "prism-mini-sub";

    left.appendChild(titleEl);
    left.appendChild(subEl);

    var rightEl = document.createElement("div");
    rightEl.className = "prism-mini-right";
    rightEl.textContent = "0%";

    content.appendChild(left);
    content.appendChild(rightEl);
    el.appendChild(content);
    container.appendChild(el);

    var dragging = false;
    var dragRatio = 0;
    var curPct = 0;
    var wasComplete = false;

    function ratioFromEvent(ev) {
      var rect = el.getBoundingClientRect();
      if (!rect.width) return 0;
      return clamp((ev.clientX - rect.left) / rect.width, 0, 1);
    }

    function allowScrub() {
      if (!scrubbable) return false;
      if (typeof opts.canScrub === "function") return !!opts.canScrub();
      return true;
    }

    function update(state) {
      var s = state || {};
      var isIndet = !!s.indeterminate;
      var pct = clamp(s.progress, 0, 100);
      curPct = pct;

      if (typeof opts.canScrub === "function" && scrubbable) {
        el.classList.toggle("is-locked-bar", !opts.canScrub());
      }

      el.classList.toggle("is-indeterminate", isIndet);
      if (isIndet) {
        el.removeAttribute("aria-valuenow");
        el.classList.add("is-edge-hidden");
        applyContrast(el, 0);
        wasComplete = false;
      } else {
        el.style.setProperty("--prog", pct.toFixed(2));
        el.setAttribute("aria-valuenow", String(Math.round(pct)));
        el.classList.toggle("is-edge-hidden", pct <= 1 || pct >= 99.5);
        applyContrast(el, pct);
        if ((s.complete || pct >= 100) && !wasComplete && !dragging) {
          wasComplete = true;
          triggerSweep(el);
        } else if (pct < 100 && !s.complete) {
          wasComplete = false;
          el.classList.remove("is-complete");
        }
      }

      if (s.leftText != null) titleEl.textContent = String(s.leftText);
      if (s.subText != null) subEl.textContent = String(s.subText);
      if (s.rightText != null) rightEl.textContent = String(s.rightText);
      else if (!isIndet) rightEl.textContent = Math.round(pct) + "%";
      if (s.ariaLabel) el.setAttribute("aria-label", String(s.ariaLabel));
    }

    function onPointerDown(ev) {
      if (!allowScrub()) return;
      if (ev.button !== undefined && ev.button !== 0 && ev.pointerType === "mouse") return;
      dragging = true;
      el.classList.add("is-dragging");
      if (el.setPointerCapture && ev.pointerId !== undefined) {
        try { el.setPointerCapture(ev.pointerId); } catch (e) {}
      }
      dragRatio = ratioFromEvent(ev);
      var pct = dragRatio * 100;
      el.classList.remove("is-indeterminate");
      el.style.setProperty("--prog", pct.toFixed(2));
      el.classList.toggle("is-edge-hidden", pct <= 1 || pct >= 99.5);
      applyContrast(el, pct);
      if (typeof opts.onScrubStart === "function") opts.onScrubStart(dragRatio);
      if (typeof opts.onScrubMove === "function") opts.onScrubMove(dragRatio);
    }

    function onPointerMove(ev) {
      if (!dragging) return;
      dragRatio = ratioFromEvent(ev);
      var pct = dragRatio * 100;
      el.style.setProperty("--prog", pct.toFixed(2));
      el.classList.toggle("is-edge-hidden", pct <= 1 || pct >= 99.5);
      applyContrast(el, pct);
      if (typeof opts.onScrubMove === "function") opts.onScrubMove(dragRatio);
    }

    function finishDrag(ev) {
      if (!dragging) return;
      dragging = false;
      el.classList.remove("is-dragging");
      if (el.releasePointerCapture && ev && ev.pointerId !== undefined) {
        try { el.releasePointerCapture(ev.pointerId); } catch (e) {}
      }
      if (ev && typeof ev.clientX === "number") dragRatio = ratioFromEvent(ev);
      if (typeof opts.onScrubEnd === "function") opts.onScrubEnd(dragRatio);
    }

    function onKeyDown(ev) {
      if (!allowScrub()) return;
      if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight" && ev.key !== "Home" && ev.key !== "End") return;
      ev.preventDefault();
      var nextRatio = curPct / 100;
      if (ev.key === "ArrowLeft") nextRatio = clamp(nextRatio - 0.05, 0, 1);
      else if (ev.key === "ArrowRight") nextRatio = clamp(nextRatio + 0.05, 0, 1);
      else if (ev.key === "Home") nextRatio = 0;
      else if (ev.key === "End") nextRatio = 1;
      if (typeof opts.onScrubEnd === "function") opts.onScrubEnd(nextRatio);
    }

    if (scrubbable) {
      el.addEventListener("pointerdown", onPointerDown);
      el.addEventListener("pointermove", onPointerMove);
      el.addEventListener("pointerup", finishDrag);
      el.addEventListener("pointercancel", finishDrag);
      el.addEventListener("keydown", onKeyDown);
    }

    function destroy() {
      if (scrubbable) {
        el.removeEventListener("pointerdown", onPointerDown);
        el.removeEventListener("pointermove", onPointerMove);
        el.removeEventListener("pointerup", finishDrag);
        el.removeEventListener("pointercancel", finishDrag);
        el.removeEventListener("keydown", onKeyDown);
      }
      if (el.parentNode) el.parentNode.removeChild(el);
    }

    if (opts.initial) update(opts.initial);

    return {
      el: el,
      update: update,
      isDragging: function () { return dragging; },
      destroy: destroy
    };
  }

  function createParseQueue(config) {
    var cfg = config || {};
    var storageKey = cfg.storageKey || "prism_v3_parse_tasks";
    var concurrency = Math.max(1, Number(cfg.concurrency) || 2);
    var throttleMs = Math.max(0, Number(cfg.throttleMs) != null ? Number(cfg.throttleMs) : 400);
    var maxTasks = Math.max(4, Number(cfg.maxTasks) || 12);
    var runItem = cfg.runItem;
    var onUpdate = typeof cfg.onUpdate === "function" ? cfg.onUpdate : function () {};
    var onTaskComplete = typeof cfg.onTaskComplete === "function" ? cfg.onTaskComplete : function () {};

    var tasks = loadTasks();
    var runningCount = 0;
    var lastLaunchAt = 0;
    var pumpScheduled = false;
    var inFlightIds = {};

    function loadTasks() {
      try {
        var raw = localStorage.getItem(storageKey);
        var arr = raw ? JSON.parse(raw) : [];
        return Array.isArray(arr) ? arr : [];
      } catch (e) {
        return [];
      }
    }

    function persist() {
      try {
        if (tasks.length > maxTasks) {
          tasks = tasks.slice(0, maxTasks);
        }
        localStorage.setItem(storageKey, JSON.stringify(tasks));
      } catch (e) {}
    }

    function makeId() {
      return "pq_" + Date.now() + "_" + Math.random().toString(36).slice(2, 7);
    }

    function getTask(taskId) {
      for (var i = 0; i < tasks.length; i++) {
        if (tasks[i].task_id === taskId) return tasks[i];
      }
      return null;
    }

    function summarize(task) {
      var done = 0;
      var failed = 0;
      var cached = 0;
      var fallback = 0;
      var pending = 0;
      var running = 0;
      for (var i = 0; i < task.items.length; i++) {
        var st = task.items[i].status;
        if (st === "done") done++;
        else if (st === "cached") cached++;
        else if (st === "fallback") fallback++;
        else if (st === "failed") failed++;
        else if (st === "running") running++;
        else pending++;
      }
      var settled = done + cached + fallback;
      var total = task.items.length;
      task.doneCount = settled;
      task.failedCount = failed;
      task.pendingCount = pending;
      task.runningCount = running;
      task.totalCount = total;
      if (task.paused) {
        task.status = "paused";
      } else if (running > 0 || pending > 0) {
        task.status = "running";
      } else if (failed > 0) {
        task.status = "partial_failed";
      } else {
        task.status = "completed";
      }
      task.updatedAt = Date.now();
      return task;
    }

    function emit(task) {
      summarize(task);
      persist();
      onUpdate(task);
    }

    function sleep(ms) {
      return new Promise(function (resolve) { setTimeout(resolve, ms); });
    }

    function findNextPending() {
      for (var i = 0; i < tasks.length; i++) {
        var t = tasks[i];
        if (t.paused || t.status === "dismissed") continue;
        for (var j = 0; j < t.items.length; j++) {
          var it = t.items[j];
          if (it.status === "pending" && !inFlightIds[t.task_id + "::" + it.id]) {
            return { task: t, item: it };
          }
        }
      }
      return null;
    }

    function schedulePump() {
      if (pumpScheduled) return;
      pumpScheduled = true;
      setTimeout(function () {
        pumpScheduled = false;
        pump();
      }, 0);
    }

    function pump() {
      while (runningCount < concurrency) {
        var next = findNextPending();
        if (!next) break;
        launch(next.task, next.item);
      }
    }

    function launch(task, item) {
      var key = task.task_id + "::" + item.id;
      inFlightIds[key] = true;
      runningCount++;
      item.status = "running";
      item.error = "";
      emit(task);

      var now = Date.now();
      var targetAt = Math.max(now, lastLaunchAt + throttleMs);
      var waitMs = Math.max(0, targetAt - now);
      lastLaunchAt = targetAt;

      Promise.resolve()
        .then(function () { return waitMs > 0 ? sleep(waitMs) : null; })
        .then(function () {
          if (task.paused) {
            item.status = "pending";
            return { __requeue: true };
          }
          return runItem(item, task);
        })
        .then(function (result) {
          if (result && result.__requeue) return;
          item.status = "done";
          item.error = "";
          item.result = result || null;
          item.doneAt = Date.now();
        })
        .catch(function (err) {
          item.status = "failed";
          item.error = (err && err.message) ? String(err.message).slice(0, 140) : "请求失败";
        })
        .finally(function () {
          delete inFlightIds[key];
          runningCount = Math.max(0, runningCount - 1);
          emit(task);
          if (task.status === "completed") {
            onTaskComplete(task);
          }
          schedulePump();
        });
    }

    function enqueue(taskInput) {
      var task = {
        task_id: taskInput.task_id || makeId(),
        articleId: taskInput.articleId || "",
        isByoc: !!taskInput.isByoc,
        title: taskInput.title || "整篇精读解析",
        cacheHits: Number(taskInput.cacheHits) || 0,
        createdAt: Date.now(),
        updatedAt: Date.now(),
        paused: false,
        status: "running",
        items: (taskInput.items || []).map(function (it, idx) {
          return {
            id: it.id || ("item_" + idx),
            kind: it.kind || "word",
            payload: it.payload || {},
            status: it.status || "pending",
            error: it.error || "",
            result: it.result || null
          };
        })
      };
      tasks.unshift(task);
      emit(task);
      if (task.status === "completed") {
        onTaskComplete(task);
      } else {
        schedulePump();
      }
      return task;
    }

    function retryFailed(taskId) {
      var task = getTask(taskId);
      if (!task) return null;
      var changed = 0;
      task.items.forEach(function (it) {
        if (it.status === "failed") {
          it.status = "pending";
          it.error = "";
          changed++;
        }
      });
      if (!changed) return task;
      task.paused = false;
      emit(task);
      schedulePump();
      return task;
    }

    function pause(taskId) {
      var task = getTask(taskId);
      if (!task) return null;
      task.paused = true;
      emit(task);
      return task;
    }

    function resume(taskId) {
      var task = getTask(taskId);
      if (!task) return null;
      task.paused = false;
      emit(task);
      schedulePump();
      return task;
    }

    async function applyFallback(taskId, fallbackRunner) {
      var task = getTask(taskId);
      if (!task) return null;
      task.paused = false;
      for (var i = 0; i < task.items.length; i++) {
        var it = task.items[i];
        if (it.status === "failed" || it.status === "pending") {
          var res = null;
          if (typeof fallbackRunner === "function") {
            res = await fallbackRunner(it, task);
          }
          it.status = "fallback";
          it.error = "";
          it.result = res || null;
          it.doneAt = Date.now();
        }
      }
      emit(task);
      if (task.status === "completed") {
        onTaskComplete(task);
      }
      return task;
    }

    function dismissTask(taskId) {
      tasks = tasks.filter(function (t) { return t.task_id !== taskId; });
      persist();
    }

    function getActiveTasks() {
      return tasks.filter(function (t) { return t.status !== "dismissed"; });
    }

    function restorePending() {
      var resumed = 0;
      tasks.forEach(function (t) {
        t.items.forEach(function (it) {
          if (it.status === "running") {
            it.status = "pending";
          }
        });
        summarize(t);
        if (!t.paused && t.pendingCount > 0) resumed++;
      });
      persist();
      if (resumed > 0) schedulePump();
      return tasks;
    }

    return {
      enqueue: enqueue,
      retryFailed: retryFailed,
      pause: pause,
      resume: resume,
      applyFallback: applyFallback,
      getTask: getTask,
      getActiveTasks: getActiveTasks,
      dismissTask: dismissTask,
      restorePending: restorePending
    };
  }

  global.PrismOpticalLoader = {
    createCard: createCard,
    createMiniBar: createMiniBar,
    createParseQueue: createParseQueue,
    ensureGrainDefs: ensureGrainDefs
  };
})(typeof window !== "undefined" ? window : this);
