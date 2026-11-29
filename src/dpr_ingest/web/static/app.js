// Small helper (instead of htmx; nothing to download): forms with data-target are posted with fetch and the
// target element is replaced by the HTML the server returns. J/K move through the findings list.
(function () {
  async function swap(form, submitter) {
    const target = document.querySelector(form.dataset.target);
    if (!target) return form.submit();
    const body = new FormData(form);
    if (submitter && submitter.name) body.append(submitter.name, submitter.value);
    form.querySelectorAll("button").forEach(b => (b.disabled = true));
    try {
      const r = await fetch(form.action, { method: "POST", body, headers: { "X-Partial": "1" } });
      target.outerHTML = await r.text();
    } finally {
      form.querySelectorAll("button").forEach(b => (b.disabled = false));
    }
  }
  document.addEventListener("submit", e => {
    const f = e.target;
    if (f.dataset && f.dataset.target) { e.preventDefault(); swap(f, e.submitter); }
  });

  // Findings list: J / K to move, Enter opens.
  document.addEventListener("keydown", e => {
    if (/input|textarea|select/i.test(e.target.tagName)) return;
    const items = [...document.querySelectorAll(".list .item")];
    if (!items.length) return;
    const cur = items.findIndex(i => i.getAttribute("aria-current") === "true");
    let next = -1;
    if (e.key === "j") next = Math.min(items.length - 1, cur + 1);
    if (e.key === "k") next = Math.max(0, cur - 1);
    if (next >= 0 && next !== cur) { e.preventDefault(); items[next].click(); }
  });

  // Upload progress polling on the Project screen.
  const job = document.querySelector("[data-job]");
  if (job) {
    const tick = async () => {
      const r = await fetch("/project/status/" + job.dataset.job);
      const s = await r.json();
      job.querySelector(".stage").textContent = s.stage + (s.detail ? " — " + s.detail : "");
      if (s.done || s.error) {
        if (!s.error && s.project_id) job.querySelector(".stage").innerHTML =
          'Done. <form method="post" action="/project/switch" style="display:inline"><input type="hidden" name="project_id" value="' +
          Number(s.project_id) + '"><button class="btn primary" type="submit">Open the new project</button></form>';
        return;
      }
      setTimeout(tick, 1500);
    };
    tick();
  }
})();
