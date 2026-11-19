/**
 * Animated Pac-Man Knowledge Graph & Citation Node Seeker
 * Renders both the Live Sidebar Knowledge Graph (#live-graph-canvas) and the
 * Expanded Inspector Modal (#cite-graph-canvas) at 60 FPS.
 *
 * When new information arrives or a buyer clicks a [1] citation chip, an animated
 * pixel-art Pac-Man traverses the graph edges, eats the data pellets along the path,
 * triggers a pixel particle burst on the target citation node, and displays the
 * audited statutory text.
 */
(function () {
  "use strict";

  const KIND_COLORS = {
    answer:   { fill: "#9333EA", border: "#E9D5FF", glow: "rgba(168,85,247,0.45)", badge: "purple", tag: "YOUR QUESTION" },
    citation: { fill: "#14B8A6", border: "#99F6E4", glow: "rgba(45,212,191,0.55)", badge: "teal",   tag: "CITED IN ANSWER" },
    source:   { fill: "#6D28D9", border: "#C4B5FD", glow: "rgba(139,92,246,0.45)", badge: "purple", tag: "OFFICIAL SOURCE" },
    xref:     { fill: "#D97706", border: "#FDE68A", glow: "rgba(251,191,36,0.50)", badge: "amber",  tag: "RELATED LAW" },
    entity:   { fill: "#0284C7", border: "#BAE6FD", glow: "rgba(56,189,248,0.45)", badge: "teal",   tag: "RELATED TERM" },
  };

  const DEFAULT_SUBGRAPH = {
    nodes: [
      {
        id: "answer:root",
        kind: "answer",
        label: "MIA Hub",
        title: "Miami-Dade Buyer Query Hub",
        text: "Every answer is based on official Florida laws, government guides and published market data.",
      },
      {
        id: "cite:1",
        kind: "citation",
        label: "[1] §718.112",
        title: "Structural Integrity Reserve Study (SIRS)",
        source_id: "fl_statute_718",
        section: "718.112(2)(g)",
        tier: 1,
        as_of: "2024-07-01",
        url: "http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0700-0799/0718/0718.html",
        text: "Condominium associations with buildings 3 stories or higher must complete a Structural Integrity Reserve Study (SIRS) every 10 years and cannot waive reserves for SIRS items.",
      },
      {
        id: "cite:2",
        kind: "citation",
        label: "[2] §553.899",
        title: "Mandatory Milestone Inspection",
        source_id: "fl_statute_553_899",
        section: "553.899(3)",
        tier: 1,
        as_of: "2024-07-01",
        url: "http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0500-0599/0553/Sections/0553.899.html",
        text: "Residential condominium buildings 3 stories or higher must have a milestone structural inspection by December 31 of the year the building reaches 30 years of age, and every 10 years thereafter.",
      },
      {
        id: "cite:3",
        kind: "citation",
        label: "[3] §689.302",
        title: "Seller Flood Disclosure",
        source_id: "fl_statute_689_302",
        section: "689.302",
        tier: 1,
        as_of: "2024-10-01",
        url: "http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0600-0699/0689/Sections/0689.302.html",
        text: "A seller of residential real property must complete and provide a flood disclosure to a purchaser at or before the time the sales contract is executed.",
      },
      {
        id: "src:fl_statute_718",
        kind: "source",
        label: "Ch. 718 Condo",
        title: "Florida Condominium Act (Ch. 718)",
        tier: 1,
        url: "http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0700-0799/0718/0718.html",
        text: "Official Florida law on condominium governance, budgets, reserves, and buyer cancellation rights.",
      },
      {
        id: "entity:dbpr",
        kind: "entity",
        label: "FL DBPR",
        title: "Dept. of Business & Professional Regulation",
        text: "Florida regulatory agency overseeing condominium associations, real estate licensees (FREC), and reserve reporting.",
      },
    ],
    edges: [
      { source: "answer:root", target: "cite:1", relation: "CITES" },
      { source: "answer:root", target: "cite:2", relation: "CITES" },
      { source: "answer:root", target: "cite:3", relation: "CITES" },
      { source: "cite:1", target: "src:fl_statute_718", relation: "PART_OF" },
      { source: "cite:1", target: "cite:2", relation: "CITES_STATUTE" },
      { source: "cite:2", target: "entity:dbpr", relation: "MENTIONS_ENTITY" },
    ],
  };

  let currentGraph = DEFAULT_SUBGRAPH;
  let selectedId = "cite:1";
  let tick = 0;

  // Pac-Man seeker state (normalized 0..1 coordinates so it renders on both live + modal canvases)
  const pacman = {
    currNodeId: "answer:root",
    targetNodeId: "cite:1",
    queue: [],          // array of node IDs to visit in sequence
    progress: 0,        // 0..1 along current edge (currNodeId -> targetNodeId)
    speed: 0.026,       // progress per frame
    angle: 0,           // facing angle in radians
    chomping: true,
    visitedEdges: new Set(),
    eatenPellets: new Set(),
    particles: [],      // burst particles in normalized coords
    floatingTag: null,  // { text, x, y, alpha }
  };

  /** Buyer-facing trust label instead of internal "Tier 1/2/3". */
  function trustLabel(tier) {
    return { 1: "OFFICIAL", 2: "TRUSTED GUIDE", 3: "NEWS / MARKET" }[Number(tier)] || "SOURCE";
  }

  /** True for nodes from hand-made sample files (server flag, or app.js's MIA_SAMPLE_SOURCES list). */
  function isSample(node) {
    const set = window.MIA_SAMPLE_SOURCES;
    return Boolean(node && (node.sample || (set && node.source_id && set.has(node.source_id))));
  }

  /** Readable source name (app.js fills window.MIA_SOURCE_NAMES from the server). */
  function friendlySource(id) {
    const names = window.MIA_SOURCE_NAMES || {};
    return names[id] || String(id || "").replace(/_/g, " ");
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /**
   * Compute normalized (0..1) coordinates for every node in the subgraph
   * so the same layout scales cleanly to both the sidebar canvas and the modal canvas.
   */
  function assignNormalizedPositions(graph) {
    const nodes = (graph.nodes || []).slice(0, 10);
    const citations = nodes.filter((n) => n.kind === "citation");
    const others = nodes.filter((n) => n.kind !== "answer" && n.kind !== "citation");

    nodes.forEach((n) => {
      if (n.kind === "answer") {
        n.nx = 0.22;
        n.ny = 0.50;
      }
    });

    citations.forEach((n, i) => {
      const count = Math.max(1, citations.length);
      if (count === 1) {
        n.nx = 0.54;
        n.ny = 0.48;
      } else {
        const span = 0.68;
        n.nx = 0.52 + (i % 2) * 0.06;
        n.ny = 0.18 + (i * span) / (count - 1);
      }
    });

    others.forEach((n, i) => {
      const count = Math.max(1, others.length);
      if (count === 1) {
        n.nx = 0.84;
        n.ny = 0.50;
      } else {
        const span = 0.68;
        n.nx = 0.84 - (i % 2) * 0.05;
        n.ny = 0.18 + (i * span) / (count - 1);
      }
    });

    return nodes;
  }

  let activeNodes = assignNormalizedPositions(currentGraph);

  function edgeKey(a, b) {
    return a < b ? `${a}::${b}` : `${b}::${a}`;
  }

  /**
   * Find shortest path of node IDs between startId and goalId using BFS.
   */
  function findGraphPath(startId, goalId) {
    if (startId === goalId) return [goalId];
    const edges = currentGraph.edges || [];
    const adj = {};
    activeNodes.forEach((n) => { adj[n.id] = []; });
    edges.forEach((e) => {
      if (adj[e.source] && adj[e.target]) {
        adj[e.source].push(e.target);
        adj[e.target].push(e.source);
      }
    });

    const queue = [[startId]];
    const seen = new Set([startId]);
    while (queue.length > 0) {
      const path = queue.shift();
      const last = path[path.length - 1];
      for (const nxt of adj[last] || []) {
        if (nxt === goalId) return [...path, nxt].slice(1);
        if (!seen.has(nxt)) {
          seen.add(nxt);
          queue.push([...path, nxt]);
        }
      }
    }
    return [goalId];
  }

  function spawnBurst(nx, ny, labelText) {
    const colors = ["#FACC15", "#2DD4BF", "#A855F7", "#FDE047", "#5EEAD4"];
    for (let i = 0; i < 16; i++) {
      const ang = (i * 2 * Math.PI) / 16 + (Math.random() - 0.5) * 0.2;
      const spd = 0.004 + Math.random() * 0.006;
      pacman.particles.push({
        nx,
        ny,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd,
        color: colors[i % colors.length],
        life: 1.0,
      });
    }
    pacman.floatingTag = {
      text: labelText || "NODE VERIFIED!",
      nx,
      ny: Math.max(0.12, ny - 0.08),
      alpha: 1.0,
    };
  }

  function dispatchPacmanTour(nodeList) {
    if (!activeNodes.length) return;
    const byId = Object.fromEntries(activeNodes.map((n) => [n.id, n]));
    const start = byId[pacman.currNodeId] ? pacman.currNodeId : activeNodes[0].id;
    pacman.currNodeId = start;

    const fullQueue = [];
    let cursor = start;
    nodeList.forEach((destId) => {
      if (!byId[destId] || destId === cursor) return;
      const hops = findGraphPath(cursor, destId);
      hops.forEach((h) => fullQueue.push(h));
      cursor = destId;
    });

    pacman.queue = fullQueue;
    if (pacman.queue.length > 0) {
      pacman.targetNodeId = pacman.queue.shift();
      pacman.progress = 0;
      pacman.speed = 0.032;
      const statusBadge = document.getElementById("live-graph-status");
      if (statusBadge) {
        statusBadge.textContent = "TRACING SOURCES";
        statusBadge.className = "badge amber";
      }
    }
  }

  function stepPacmanPhysics() {
    tick++;

    // Update particle bursts
    pacman.particles.forEach((p) => {
      p.nx += p.vx;
      p.ny += p.vy;
      p.life -= 0.04;
    });
    pacman.particles = pacman.particles.filter((p) => p.life > 0);

    if (pacman.floatingTag) {
      pacman.floatingTag.ny -= 0.0015;
      pacman.floatingTag.alpha -= 0.022;
      if (pacman.floatingTag.alpha <= 0) pacman.floatingTag = null;
    }

    const byId = Object.fromEntries(activeNodes.map((n) => [n.id, n]));
    const fromNode = byId[pacman.currNodeId] || activeNodes[0];
    const toNode = byId[pacman.targetNodeId] || fromNode;
    if (!fromNode || !toNode) return;

    if (fromNode.id !== toNode.id) {
      pacman.progress += pacman.speed;
      // Eat pellets along the edge
      const eKey = edgeKey(fromNode.id, toNode.id);
      const pelletStep = Math.floor(pacman.progress * 6);
      for (let s = 1; s <= pelletStep; s++) {
        pacman.eatenPellets.add(`${eKey}#${s}`);
      }

      if (pacman.progress >= 1) {
        pacman.progress = 0;
        pacman.visitedEdges.add(eKey);
        pacman.currNodeId = toNode.id;
        selectedId = toNode.id;
        spawnBurst(toNode.nx, toNode.ny, `✓ ${toNode.label}`);
        updateLiveReadout(toNode);
        renderSelectedNode();

        if (pacman.queue.length > 0) {
          pacman.targetNodeId = pacman.queue.shift();
        } else {
          pacman.targetNodeId = toNode.id;
          const statusBadge = document.getElementById("live-graph-status");
          if (statusBadge) {
            statusBadge.textContent = "SOURCES FOUND";
            statusBadge.className = "badge teal";
          }
        }
      }
    } else {
      // Gentle idle patrol after locking on for a few seconds
      if (tick % 260 === 0 && activeNodes.length > 1) {
        const citations = activeNodes.filter((n) => n.kind === "citation" && n.id !== pacman.currNodeId);
        const nextPick = citations[Math.floor(Math.random() * citations.length)] || activeNodes[Math.floor(Math.random() * activeNodes.length)];
        if (nextPick && nextPick.id !== pacman.currNodeId) {
          pacman.eatenPellets.clear();
          pacman.speed = 0.018;
          const hops = findGraphPath(pacman.currNodeId, nextPick.id);
          pacman.queue = hops;
          pacman.targetNodeId = pacman.queue.shift() || pacman.currNodeId;
          pacman.progress = 0;
        }
      }
    }
  }

  /**
   * Draw the Arcade Knowledge Graph + Animated Pac-Man onto any target canvas.
   */
  function drawPacmanGraphOnCanvas(canvas, isCompact) {
    if (!canvas || !activeNodes.length) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const H = canvas.height;
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, W, H);

    // 1. Arcade CRT / Pixel Grid Background
    ctx.fillStyle = "rgba(168, 85, 247, 0.09)";
    const gridStep = isCompact ? 18 : 24;
    for (let x = 12; x < W; x += gridStep) {
      for (let y = 12; y < H; y += gridStep) {
        ctx.fillRect(x, y, 2, 2);
      }
    }

    const byId = Object.fromEntries(activeNodes.map((n) => [n.id, n]));
    const edges = currentGraph.edges || [];

    // 2. Draw Neon Maze Tracks & Collectible Data Pellets
    edges.forEach((e) => {
      const a = byId[e.source];
      const b = byId[e.target];
      if (!a || !b) return;
      const ax = Math.round(a.nx * W);
      const ay = Math.round(a.ny * H);
      const bx = Math.round(b.nx * W);
      const by = Math.round(b.ny * H);

      const eKey = edgeKey(a.id, b.id);
      const isVisited = pacman.visitedEdges.has(eKey);
      const isActiveEdge =
        (pacman.currNodeId === a.id && pacman.targetNodeId === b.id) ||
        (pacman.currNodeId === b.id && pacman.targetNodeId === a.id);

      // Outer arcade track casing
      ctx.strokeStyle = isActiveEdge
        ? "rgba(45, 212, 191, 0.45)"
        : isVisited
          ? "rgba(45, 212, 191, 0.28)"
          : "rgba(139, 92, 246, 0.26)";
      ctx.lineWidth = isCompact ? 4 : 6;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.stroke();

      // Inner neon filament
      ctx.strokeStyle = isActiveEdge
        ? "#5EEAD4"
        : isVisited
          ? "#2DD4BF"
          : "rgba(192, 132, 252, 0.35)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.stroke();

      // Collectible Pac-Man pellets along the edge
      const numPellets = 5;
      for (let s = 1; s <= numPellets; s++) {
        const pId = `${eKey}#${s}`;
        if (pacman.eatenPellets.has(pId)) continue;
        const t = s / (numPellets + 1);
        const px = Math.round(ax + (bx - ax) * t);
        const py = Math.round(ay + (by - ay) * t);
        ctx.fillStyle = isActiveEdge ? "#FEF08A" : "#FDE68A";
        ctx.fillRect(px - 2, py - 2, 4, 4);
      }

      // Relation label on modal canvas when selected
      if (!isCompact && (a.id === selectedId || b.id === selectedId)) {
        const mx = Math.round((ax + bx) / 2);
        const my = Math.round((ay + by) / 2);
        ctx.font = "9px monospace";
        ctx.fillStyle = "#5EEAD4";
        ctx.textAlign = "center";
        ctx.fillText(e.relation, mx, my - 6);
      }
    });

    // 3. Draw Knowledge Nodes (Pulsing Power Pellets / Arcade Nodes)
    const pulse = 0.5 + 0.5 * Math.sin(tick * 0.1);
    activeNodes.forEach((n) => {
      const style = KIND_COLORS[n.kind] || KIND_COLORS.citation;
      const isSel = n.id === selectedId;
      const nx = Math.round(n.nx * W);
      const ny = Math.round(n.ny * H);
      const baseSize = isCompact
        ? (n.kind === "answer" ? 15 : n.kind === "citation" ? 14 : 12)
        : (n.kind === "answer" ? 20 : n.kind === "citation" ? 18 : 15);
      const half = Math.floor(baseSize / 2);

      // Pulsing outer power-pellet halo
      if (isSel || n.kind === "citation") {
        const haloPad = isSel ? Math.round(5 + pulse * 3) : 4;
        ctx.fillStyle = isSel ? "rgba(45, 212, 191, 0.28)" : style.glow;
        ctx.fillRect(nx - half - haloPad, ny - half - haloPad, baseSize + haloPad * 2, baseSize + haloPad * 2);
      }

      // Shadow
      ctx.fillStyle = "#040307";
      ctx.fillRect(nx - half + 2, ny - half + 2, baseSize, baseSize);

      // Outer border
      ctx.fillStyle = isSel ? "#FFFFFF" : style.border;
      ctx.fillRect(nx - half - 2, ny - half - 2, baseSize + 4, baseSize + 4);

      // Inner node fill
      ctx.fillStyle = style.fill;
      ctx.fillRect(nx - half, ny - half, baseSize, baseSize);

      // Center power-pellet core spark
      ctx.fillStyle = isSel ? "#FEF08A" : "rgba(255,255,255,0.65)";
      ctx.fillRect(nx - 2, ny - 2, 4, 4);

      // Node Label Pill
      const labelText = String(n.label || n.id).slice(0, isCompact ? 15 : 22);
      ctx.font = isSel ? "bold 10px monospace" : "10px monospace";
      ctx.textAlign = "center";
      const textW = ctx.measureText(labelText).width + 8;
      const pillY = ny + half + 5;
      ctx.fillStyle = isSel ? "rgba(20, 184, 166, 0.9)" : "rgba(8, 7, 13, 0.85)";
      ctx.fillRect(Math.round(nx - textW / 2), pillY, Math.round(textW), 13);
      ctx.fillStyle = isSel ? "#040307" : "#F5F3FF";
      ctx.fillText(labelText, nx, pillY + 10);
    });

    // 4. Draw Animated Pixel-Art Pac-Man Seeker
    const fromNode = byId[pacman.currNodeId] || activeNodes[0];
    const toNode = byId[pacman.targetNodeId] || fromNode;
    if (fromNode && toNode) {
      const fx = fromNode.nx * W;
      const fy = fromNode.ny * H;
      const tx = toNode.nx * W;
      const ty = toNode.ny * H;
      const px = Math.round(fx + (tx - fx) * pacman.progress);
      const py = Math.round(fy + (ty - fy) * pacman.progress);

      if (fromNode.id !== toNode.id) {
        pacman.angle = Math.atan2(ty - fy, tx - fx);
      }

      const radius = isCompact ? 10 : 13;
      const mouthOpen = fromNode.id !== toNode.id
        ? 0.08 + 0.34 * Math.abs(Math.sin(tick * 0.28))
        : 0.12 + 0.12 * Math.abs(Math.sin(tick * 0.10));

      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(pacman.angle);

      // Golden neon aura around Pac-Man
      ctx.fillStyle = "rgba(250, 204, 21, 0.26)";
      ctx.beginPath();
      ctx.arc(0, 0, radius + 5, 0, Math.PI * 2);
      ctx.fill();

      // Pac-Man chomping body
      ctx.fillStyle = "#FACC15";
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, radius, mouthOpen * Math.PI, (2 - mouthOpen) * Math.PI);
      ctx.closePath();
      ctx.fill();

      // Crisp outline
      ctx.strokeStyle = "#FEF08A";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // Pixel eye (stays on upper side regardless of left/right flip)
      const eyeY = Math.cos(pacman.angle) < 0 ? radius * 0.42 : -radius * 0.42;
      ctx.fillStyle = "#08070D";
      ctx.fillRect(-1, Math.round(eyeY) - 2, 3, 3);

      ctx.restore();
    }

    // 5. Draw Particle Burst Sparks
    pacman.particles.forEach((p) => {
      const sx = Math.round(p.nx * W);
      const sy = Math.round(p.ny * H);
      ctx.fillStyle = p.color;
      ctx.globalAlpha = Math.max(0, p.life);
      ctx.fillRect(sx - 2, sy - 2, 4, 4);
      ctx.globalAlpha = 1.0;
    });

    // 6. Draw Floating Score/Verification Tag
    if (pacman.floatingTag) {
      const fx = Math.round(pacman.floatingTag.nx * W);
      const fy = Math.round(pacman.floatingTag.ny * H);
      ctx.save();
      ctx.globalAlpha = Math.max(0, pacman.floatingTag.alpha);
      ctx.font = "bold 10px monospace";
      ctx.fillStyle = "#FDE047";
      ctx.textAlign = "center";
      ctx.fillText(pacman.floatingTag.text, fx, fy);
      ctx.restore();
    }
  }

  function updateLiveReadout(node) {
    if (!node) return;
    const titleEl = document.getElementById("live-node-title");
    const kindEl = document.getElementById("live-node-kind");
    const textEl = document.getElementById("live-node-text");
    const st = KIND_COLORS[node.kind] || KIND_COLORS.citation;

    if (titleEl) {
      titleEl.textContent = node.label;
    }
    if (kindEl) {
      kindEl.textContent = isSample(node) ? "SAMPLE DATA" : (node.tier ? trustLabel(node.tier) : st.tag);
      kindEl.className = `badge ${st.badge}`;
    }
    if (textEl) {
      textEl.textContent = node.text || "Tap to read the official text.";
    }
  }

  function renderSelectedNode() {
    const detailBox = document.getElementById("graph-node-detail");
    const pillsBox = document.getElementById("graph-node-pills");
    if (!detailBox || !currentGraph) return;

    const byId = Object.fromEntries(activeNodes.map((n) => [n.id, n]));
    const node = byId[selectedId] || activeNodes[0];
    if (!node) return;

    if (pillsBox) {
      pillsBox.innerHTML = activeNodes
        .map((n) => {
          const activeStyle = n.id === node.id
            ? "outline:2px solid var(--accent-teal-soft); background:var(--accent-purple-dim); color:#fff;"
            : "";
          return `<button type="button" class="cite-node-chip" style="${activeStyle}" data-graph-node="${escapeHtml(n.id)}">📄 ${escapeHtml(n.label)}</button>`;
        })
        .join("");

      pillsBox.querySelectorAll("[data-graph-node]").forEach((btn) => {
        btn.addEventListener("click", () => {
          seekToNodeId(btn.dataset.graphNode);
        });
      });
    }

    const st = KIND_COLORS[node.kind] || KIND_COLORS.citation;
    const connectedEdges = (currentGraph.edges || []).filter(
      (e) => e.source === node.id || e.target === node.id
    );

    const edgesHtml = connectedEdges.length
      ? connectedEdges
          .map((e) => {
            const otherId = e.source === node.id ? e.target : e.source;
            const other = byId[otherId] || { id: otherId, label: otherId };
            const dir = e.source === node.id ? `──[${e.relation}]──▶` : `◀──[${e.relation}]──`;
            return `
              <div style="display:flex; align-items:center; justify-content:space-between; gap:6px; padding:4px 0; border-bottom:1px solid var(--px-border); font-size:11.5px;">
                <span class="mono" style="color:var(--text-secondary);">${escapeHtml(dir)}</span>
                <button type="button" class="cite-node-chip" data-jump-node="${escapeHtml(other.id)}">${escapeHtml(other.label)}</button>
              </div>`;
          })
          .join("")
      : `<div class="panel-subtitle">No related sections.</div>`;

    detailBox.innerHTML = `
      <div>
        <div class="source-card-head" style="margin-bottom:8px;">
          <span class="badge ${st.badge}">${escapeHtml(st.tag)}</span>
          ${isSample(node) ? `<span class="badge sample">🧪 SAMPLE DATA</span>`
            : (node.tier ? `<span class="badge teal">${escapeHtml(trustLabel(node.tier))}</span>` : "")}
          ${node.as_of ? `<span class="badge">UPDATED ${escapeHtml(node.as_of)}</span>` : ""}
        </div>
        <h3 class="pixel-title" style="font-size:12px; color:var(--accent-teal-soft); margin-bottom:6px;">
          ${escapeHtml(node.label)} ${node.title && node.title !== node.label ? `· ${escapeHtml(node.title)}` : ""}
        </h3>
        ${node.source_id ? `<div style="font-size:11.5px; color:var(--text-secondary); margin-bottom:8px;">From: ${escapeHtml(friendlySource(node.source_id))}${node.section ? ` · § ${escapeHtml(node.section)}` : ""}</div>` : ""}
        ${isSample(node) ? `<p class="sample-footnote" style="margin:0 0 8px;">This is a hand-made <strong>sample file</strong> for the class demo, not the real document. The link below goes to the real publisher's page.</p>` : ""}
        <div class="source-snippet" style="max-height:145px; background:var(--bg-inset); padding:10px; border:1px solid var(--px-border); border-radius:6px; margin-bottom:12px;">${escapeHtml(node.text || "No excerpt available.")}</div>

        <div class="pixel-title" style="font-size:9.5px; color:var(--text-secondary); margin-bottom:6px;">
          RELATED SECTIONS (${connectedEdges.length}):
        </div>
        <div style="max-height:110px; overflow-y:auto; margin-bottom:10px;">
          ${edgesHtml}
        </div>
      </div>

      <div style="display:flex; justify-content:flex-end; align-items:center; padding-top:8px;">
        ${node.url ? `<a href="${escapeHtml(node.url)}" target="_blank" rel="noopener" class="pixel-btn teal" style="padding:5px 10px; min-height:28px; font-size:11px; text-decoration:none;">Open the original page ↗</a>` : ""}
      </div>
    `;

    detailBox.querySelectorAll("[data-jump-node]").forEach((btn) => {
      btn.addEventListener("click", () => {
        seekToNodeId(btn.dataset.jumpNode);
      });
    });
  }

  function seekToNodeId(targetId) {
    if (!activeNodes.some((n) => n.id === targetId)) return;
    pacman.eatenPellets.clear();
    dispatchPacmanTour([targetId]);
  }

  /**
   * Called automatically when a new chat answer arrives so Pac-Man visibly traverses
   * the newly retrieved citation nodes in real time!
   */
  function updateLiveGraph(subgraph, highlightNodeId) {
    if (!subgraph || !(subgraph.nodes || []).length) return;
    currentGraph = subgraph;
    activeNodes = assignNormalizedPositions(subgraph);
    pacman.visitedEdges.clear();
    pacman.eatenPellets.clear();

    const root = activeNodes.find((n) => n.kind === "answer") || activeNodes[0];
    pacman.currNodeId = root.id;

    // Build an exciting tour: visit all cited statutes, then their official source, then end on [1]
    const citations = activeNodes.filter((n) => n.kind === "citation").map((n) => n.id);
    const sources = activeNodes.filter((n) => n.kind === "source").slice(0, 1).map((n) => n.id);
    const finalTarget = highlightNodeId && activeNodes.some((n) => n.id === highlightNodeId)
      ? highlightNodeId
      : (citations[0] || root.id);

    const tour = [...citations, ...sources, finalTarget];
    dispatchPacmanTour(tour);
  }

  function openCitationGraphModal(subgraph, activeNodeId) {
    const modal = document.getElementById("graph-node-modal");
    if (!modal) return;
    if (subgraph && (subgraph.nodes || []).length) {
      currentGraph = subgraph;
      activeNodes = assignNormalizedPositions(subgraph);
    }
    const target = activeNodeId && activeNodes.some((n) => n.id === activeNodeId)
      ? activeNodeId
      : (activeNodes.find((n) => n.kind === "citation") || activeNodes[0]).id;

    modal.style.display = "flex";
    renderSelectedNode();
    seekToNodeId(target);
  }

  function attachCanvasClick(canvas) {
    if (!canvas) return;
    canvas.addEventListener("click", (e) => {
      if (!activeNodes.length) return;
      const rect = canvas.getBoundingClientRect();
      const nx = (e.clientX - rect.left) / rect.width;
      const ny = (e.clientY - rect.top) / rect.height;

      let closest = null;
      let minDist = 0.12;
      activeNodes.forEach((n) => {
        const d = Math.hypot(n.nx - nx, n.ny - ny);
        if (d < minDist) {
          minDist = d;
          closest = n;
        }
      });
      if (closest) {
        seekToNodeId(closest.id);
      }
    });
  }

  function animateLoop() {
    stepPacmanPhysics();
    const liveCanvas = document.getElementById("live-graph-canvas");
    if (liveCanvas) {
      drawPacmanGraphOnCanvas(liveCanvas, true);
    }
    const modal = document.getElementById("graph-node-modal");
    const modalCanvas = document.getElementById("cite-graph-canvas");
    if (modal && modal.style.display !== "none" && modalCanvas) {
      drawPacmanGraphOnCanvas(modalCanvas, false);
    }
    requestAnimationFrame(animateLoop);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const closeBtn = document.getElementById("btn-close-graph-modal");
    const expandBtn = document.getElementById("btn-expand-graph");
    const modal = document.getElementById("graph-node-modal");
    const modalCanvas = document.getElementById("cite-graph-canvas");
    const liveCanvas = document.getElementById("live-graph-canvas");

    if (closeBtn && modal) {
      closeBtn.addEventListener("click", () => {
        modal.style.display = "none";
      });
    }
    if (expandBtn) {
      expandBtn.addEventListener("click", () => {
        openCitationGraphModal(currentGraph, selectedId);
      });
    }

    attachCanvasClick(liveCanvas);
    attachCanvasClick(modalCanvas);

    // Start initial Pac-Man tour on the default Miami Condo subgraph
    dispatchPacmanTour(["cite:1", "src:fl_statute_718", "cite:2", "cite:1"]);
    requestAnimationFrame(animateLoop);
  });

  window.openCitationGraphModal = openCitationGraphModal;
  window.updateLiveGraph = updateLiveGraph;
  window.seekToGraphNode = seekToNodeId;
})();
