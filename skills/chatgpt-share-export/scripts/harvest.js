async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const turnNum = (turn) => {
    const m = /turn-(\d+)/.exec(turn || "");
    return m ? parseInt(m[1], 10) : 0;
  };

  // --- Path A: Octane / lightweight-web share DOM (2026+) ---
  // Wait briefly for hydration if needed, then inspect embedded sharedSource + transcript JSON.
  for (let attempt = 0; attempt < 6; attempt += 1) {
    const inp = [...document.querySelectorAll("input")].find((el) =>
      (el.value || "").includes('"sharedSource"')
    );
    if (inp) {
      try {
        const parsed = JSON.parse(inp.value);
        const msgs = Array.isArray(parsed?.messages) ? parsed.messages : [];
        if (msgs.length > 0) {
          const txEl = document.getElementById("octane-conversation-transcript");
          let rows = [];
          if (txEl) {
            try {
              const tx = JSON.parse(txEl.textContent || "{}");
              if (Array.isArray(tx.rows)) rows = tx.rows;
            } catch (_) {}
          }

          const turns = msgs.map((m, idx) => ({
            id: m.id || rows[idx]?.key || `msg-${idx + 1}`,
            role: m.role || rows[idx]?.frame?.role || "unknown",
            turn: `conversation-turn-${idx + 1}`,
            text: (m.content || "").trim(),
          }));

          // Collect any generated/rendered images if present in transcript rows or DOM
          const imageTurns = [];
          const domImgs = [...document.querySelectorAll('#web-mobile-root img[alt]')];
          turns.forEach((t, idx) => {
            if (t.role === "assistant" && !t.text) {
              const rowEl = document.getElementById(t.id);
              const img =
                rowEl?.querySelector('img[alt^="Generated image"]') ||
                rowEl?.querySelector("img[alt]") ||
                domImgs[idx];
              const src = img?.getAttribute("src");
              if (src) {
                imageTurns.push({
                  turn: t.turn,
                  role: "assistant",
                  alt: img.getAttribute("alt") || "Generated image",
                  src,
                });
              }
            }
          });

          return {
            source: "octane-sharedSource",
            title: document.title,
            url: location.href,
            count: turns.length,
            rowCount: rows.length || turns.length,
            maxTurn: turns.length,
            scrollHeight: document.documentElement.scrollHeight,
            showMoreLeftover: 0,
            turnNumbers: turns.map((t) => t.turn),
            turns,
            imageTurns,
          };
        }
      } catch (_) {}
    }
    if (document.querySelector("[data-message-author-role]")) break;
    await sleep(300);
  }

  // --- Path B: Legacy React Router / virtualized DOM fallback ---
  const scroller =
    [...document.querySelectorAll("*")]
      .filter((el) => {
        const s = getComputedStyle(el);
        return (
          (s.overflowY === "auto" || s.overflowY === "scroll") &&
          el.scrollHeight > el.clientHeight + 100 &&
          (el.querySelector("[data-message-author-role]") || el.scrollHeight > 5000)
        );
      })
      .sort((a, b) => b.scrollHeight - a.scrollHeight)[0] ||
    document.scrollingElement;

  if (!scroller || !document.querySelector("[data-message-author-role]")) {
    return {
      error: "no Octane sharedSource or legacy conversation nodes — page not ready, gated, or DOM changed",
      title: document.title,
      url: location.href,
      hasOctaneTx: !!document.getElementById("octane-conversation-transcript"),
      hasSharedInput: !![...document.querySelectorAll("input")].find((el) =>
        (el.value || "").includes('"sharedSource"')
      ),
    };
  }

  const collected = new Map();
  const imageTurns = new Map();

  const harvest = () => {
    document.querySelectorAll("[data-message-author-role]").forEach((el) => {
      const id = el.getAttribute("data-message-id") || el.id;
      if (!id) return;
      const turnEl = el.closest('[data-testid^="conversation-turn"]');
      const turn = turnEl ? turnEl.getAttribute("data-testid") || "" : "";
      let text = (el.innerText || "").trim();
      if (text.endsWith("Show more")) text = text.slice(0, -"Show more".length).trim();
      const rec = {
        id,
        role: el.getAttribute("data-message-author-role"),
        turn,
        text,
      };
      const prev = collected.get(id);
      if (!prev || rec.text.length > prev.text.length) collected.set(id, rec);
    });

    document.querySelectorAll('[data-testid^="conversation-turn-"]').forEach((el) => {
      if (el.querySelector("[data-message-author-role]")) return;
      const turn = el.getAttribute("data-testid");
      const img =
        el.querySelector('img[alt^="Generated image"]') ||
        el.querySelector("img[alt]");
      if (!turn || !img) return;
      const src = img.getAttribute("src");
      if (!src || imageTurns.has(turn)) return;
      imageTurns.set(turn, {
        turn,
        role: "assistant",
        alt: img.getAttribute("alt") || "Generated image",
        src,
      });
    });
  };

  const clickShowMore = () => {
    let n = 0;
    document.querySelectorAll('button, a, [role="button"]').forEach((el) => {
      const t = (el.innerText || el.textContent || "").trim().toLowerCase();
      if (t === "show more" || t === "show more...") {
        try {
          el.click();
          n += 1;
        } catch (_) {}
      }
    });
    return n;
  };

  const sweep = async () => {
    scroller.scrollTop = 0;
    await sleep(400);
    harvest();
    clickShowMore();
    const step = Math.max(350, Math.floor((scroller.clientHeight || 800) * 0.4));
    let last = 0;
    let stable = 0;
    let guard = 0;
    while (guard < 600) {
      harvest();
      clickShowMore();
      const atBottom =
        scroller.scrollTop + (scroller.clientHeight || window.innerHeight) >=
        scroller.scrollHeight - 40;
      if (collected.size === last) stable += 1;
      else stable = 0;
      last = collected.size;
      if (atBottom && stable >= 12) break;
      scroller.scrollTop += step;
      await sleep(130);
      guard += 1;
    }
    harvest();
  };

  await sweep();
  await sweep();

  const turns = [...collected.values()].sort(
    (a, b) => turnNum(a.turn) - turnNum(b.turn)
  );
  const images = [...imageTurns.values()].sort(
    (a, b) => turnNum(a.turn) - turnNum(b.turn)
  );
  const nums = turns.map((t) => turnNum(t.turn)).filter(Boolean);
  const maxTurn = Math.max(0, ...nums, ...images.map((i) => turnNum(i.turn)));

  return {
    source: "legacy-dom-scroll",
    title: document.title,
    url: location.href,
    count: turns.length,
    maxTurn,
    scrollHeight: scroller.scrollHeight,
    showMoreLeftover: turns.filter((t) => t.text.endsWith("Show more")).length,
    turnNumbers: turns.map((t) => t.turn),
    turns,
    imageTurns: images,
  };
}
