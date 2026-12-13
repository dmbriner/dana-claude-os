// Behaviorals tab variant of collector.js (ibvine.io/practice → Behaviorals, Randomized). Seed __SEEN__ with: python3 seen.py --behavioral
// Defines window.__ibvTools. Then start a run with:  __ibvTools.start(40)   (returns immediately)
// and poll with:  await __ibvTools.wait()   (up to ~40 s per call; dumps the cards into the page when done).
(() => {
  const norm = q => q.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const fnv = q => { let h = 0x811c9dc5; for (const b of new TextEncoder().encode(norm(q))) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); };
  const T = {
    seen: new Set(__SEEN__),
    sleep: ms => new Promise(r => setTimeout(r, ms)),
    btn: t => [...document.querySelectorAll('button')].find(x => x.innerText.trim() === t || x.getAttribute('aria-label') === t),
    md(node) {
      const out = []; const walk = (n, depth) => { for (const c of n.childNodes) {
        if (c.nodeType === 3) { out.push(c.textContent); continue; }
        if (c.nodeType !== 1) continue; const t = c.tagName;
        if (t === 'BUTTON' || t.toLowerCase() === 'svg') continue;
        if (t === 'UL' || t === 'OL') { out.push('\n'); let k = 0; for (const li of c.children) { k++; out.push('\n' + '  '.repeat(depth) + (t === 'OL' ? k + '. ' : '- ')); walk(li, depth + 1); } out.push('\n'); continue; }
        if (t === 'BR') { out.push('\n'); continue; }
        if (t === 'SUP') { out.push('^'); walk(c, depth); continue; }
        if (t === 'STRONG' || t === 'B') { out.push('**'); walk(c, depth); out.push('**'); continue; }
        if (t === 'EM' || t === 'I') { out.push('*'); walk(c, depth); out.push('*'); continue; }
        if (t === 'TABLE') { for (const tr of c.querySelectorAll('tr')) out.push('\n|' + [...tr.children].map(td => td.innerText.trim()).join('|') + '|'); out.push('\n'); continue; }
        const block = /^(P|DIV|H\d|SECTION|BLOCKQUOTE)$/.test(t); if (block) out.push('\n'); walk(c, depth); if (block) out.push('\n');
      } }; walk(node, 0);
      return out.join('').replace(/ /g, ' ').replace(/[ \t]+\n/g, '\n').replace(/\n-\s*\n+(?=\S)/g, '\n- ').replace(/\n{3,}/g, '\n\n').trim();
    },
    grab() {
      const card = document.querySelector('[role=tabpanel] div.rounded-3xl'); const header = card.querySelector('div.p-6');
      const chipRow = header.querySelector('div.flex-wrap'); const chips = chipRow ? [...chipRow.children].map(c => c.innerText.trim()).filter(Boolean) : [];
      let question = [...header.children].filter(c => c !== chipRow && !c.contains(chipRow) && !c.querySelector('button')).map(c => this.md(c)).join('\n').trim();
      if (!question) { const cl = header.cloneNode(true); cl.querySelectorAll('button,.flex-wrap').forEach(x => x.remove()); question = cl.innerText.trim(); }
      const rest = [...card.children].filter(c => c !== header);
      const ans = rest.find(c => c.innerText.trim() && !/^(Show|Hide) Sample/.test(c.innerText.trim())) || rest[0];
      const answer = (ans ? this.md(ans) : '').replace(/\n*(Hide Sample / More Guidance|Move back|Move forward|View Shortcuts)[\s\S]*$/, '').trim();
      return { question, chips, answer };
    },
    async collect(n) {
      const out = []; let tries = 0;
      while (out.length < n && tries < n * 4) {
        tries++; const s = this.btn('Show Sample / More Guidance'); if (s) { s.click(); await this.sleep(650); }
        const g = this.grab(); const k = fnv(g.question);
        if (g.answer && !this.seen.has(k)) { this.seen.add(k); out.push(g); }
        this.btn('Move forward').click(); await this.sleep(850);
      }
      return out;
    },
    start(n) { this.job = { done: false }; this.collect(n).then(s => { this.pending = s; this.job = { done: true, n: s.length }; }); return 'started; ' + this.seen.size + ' already seen'; },
    async wait() {
      for (let i = 0; i < 40 && !this.job.done; i++) await this.sleep(1000);
      if (this.job.done) { let d = document.getElementById('ibvdump'); if (!d) { d = document.createElement('pre'); d.id = 'ibvdump'; document.querySelector('main').appendChild(d); } d.textContent = 'IBVDUMP_START' + JSON.stringify(this.pending) + 'IBVDUMP_END'; }
      return JSON.stringify(this.job) + ' seen ' + this.seen.size;
    },
  };
  window.__ibvTools = T; return 'ready, seeded ' + T.seen.size;
})();
